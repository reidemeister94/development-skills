"""Check that every native eval case follows the suite layout and routes to a real skill."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "evals"
PLUGIN = "development-skills"
SKILL_MATCH = re.compile(r'^"skill"\\s\*:\\s\*"\(\?:(?P<plugin>.+?):\)\?(?P<skill>.+)"$')
CHECK_KEYS = {
    "first_action",
    "changed_files_exact",
    "clean_worktree",
    "transcript_contains",
    "tool_sequence",
    "skills_absent",
    "final_language",
    "commands",
}


def _unescape(pattern: str) -> str:
    return re.sub(r"\\(.)", r"\1", pattern)


def _required_skills(case: dict) -> set[str]:
    """Skills a `tool_used` grader requires, as plugin:skill."""
    names = set()
    for grader in case["graders"]:
        match = SKILL_MATCH.match(grader.get("input_match", ""))
        if grader["type"] != "tool_used" or grader["tool"] != "Skill" or not match:
            continue
        if grader.get("max") != 0:
            names.add(f"{_unescape(match['plugin'])}:{_unescape(match['skill'])}")
    return names


def _cases() -> dict[str, dict]:
    cases = {}
    for path in sorted(SUITE.glob("*/case.yaml")):
        case = yaml.safe_load(path.read_text())
        checks = path.parent / "checks.json"
        case["checks"] = json.loads(checks.read_text()) if checks.is_file() else {}
        cases[path.parent.name] = case
    return cases


def _manual_only(skill: Path) -> bool:
    return bool(re.search(r"^disable-model-invocation:\s*true", skill.read_text(), re.MULTILINE))


CASES = _cases()


def test_the_suite_has_cases():
    assert CASES
    assert (SUITE / "fixture.sh").is_file()


def test_routing_cases_target_model_invocable_skills():
    skills = {
        f"{PLUGIN}:{path.parent.name}"
        for path in (ROOT / "skills").glob("*/SKILL.md")
        if not _manual_only(path)
    }
    for name, case in CASES.items():
        if "routing" in case["tags"]:
            assert _required_skills(case), name
            assert _required_skills(case) <= skills, name


@pytest.mark.parametrize("name", sorted(CASES))
def test_case_follows_the_suite_layout(name):
    case = CASES[name]
    folder = SUITE / name
    assert case["name"] == name
    assert case["graders"], name
    assert len({grader["name"] for grader in case["graders"]}) == len(case["graders"]), name
    assert ("routing" in case["tags"]) != ("workflow" in case["tags"]), name
    assert set(case["checks"]) <= CHECK_KEYS, name
    if "workflow" in case["tags"]:
        assert case["context"]["scaffold_script"] == "scaffold.sh", name
        assert (folder / "scaffold.sh").stat().st_mode & 0o111, name
    else:
        assert case["execution"]["allowed_tools"] == ["Skill"], name
    if (folder / "hidden").is_dir():
        assert case["checks"].get("commands"), name


GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
CHECKED_CASES = sorted(path.parent for path in SUITE.glob("*/reference"))
REFERENCE_PATCHES = sorted(SUITE.glob("*/reference/*.patch"))


@pytest.mark.parametrize("case", CHECKED_CASES, ids=lambda path: path.name)
def test_reference_solutions_cover_every_command(case):
    commands = {command["name"] for command in _checks(case)["commands"]}
    patches = {path.stem for path in (case / "reference").glob("*.patch")}
    assert "good" in patches, f"{case.name} has no reference/good.patch"
    for name in patches - {"good"}:
        assert name.startswith(("good__", "bad-")), f"{case.name}: {name}.patch"
        if name.startswith("bad-"):
            assert _named_check(name) in commands, f"{case.name}: {name}.patch names no command"
    missing = commands - {_named_check(name) for name in patches if name.startswith("bad-")}
    assert not missing, f"{case.name} has no bad patch for {sorted(missing)}"


@pytest.mark.parametrize("case", CHECKED_CASES, ids=lambda path: path.name)
def test_the_untouched_fixture_fails_a_check(case, tmp_path):
    outcomes = _run_checks(case, None, tmp_path)
    good = (case / "reference/good.patch").read_text()
    paths = re.findall(r"^diff --git a/(\S+)", good, re.MULTILINE)
    if all(path.startswith(("docs/plans/", "docs/chronicles/")) for path in paths):
        # When the right outcome is to ask first, a plan is optional and no change is right too.
        return
    assert not all(passed for passed, _ in outcomes.values()), f"{case.name}: every check passes"


@pytest.mark.parametrize(
    "patch", REFERENCE_PATCHES, ids=lambda path: f"{path.parent.parent.name}/{path.stem}"
)
def test_a_reference_patch_fails_exactly_its_named_check(patch, tmp_path):
    """good*.patch passes every command; bad-<check>[__<variant>].patch fails only <check>."""
    case = patch.parent.parent
    outcomes = _run_checks(case, patch, tmp_path)
    failed = {name for name, (passed, _) in outcomes.items() if not passed}
    expected = set() if patch.stem.startswith("good") else {_named_check(patch.stem)}
    details = "\n".join(f"--- {name}\n{outcomes[name][1]}" for name in sorted(failed ^ expected))
    assert failed == expected, f"failed {sorted(failed)}, expected {sorted(expected)}\n{details}"


def _checks(case: Path) -> dict:
    return json.loads((case / "checks.json").read_text())


def _named_check(patch_name: str) -> str:
    return patch_name.removeprefix("bad-").split("__")[0]


def _run_checks(case: Path, patch: Path | None, work: Path) -> dict[str, tuple[bool, str]]:
    """Scaffold the case as the eval does, apply the patch, add hidden/, and run checks.json commands."""
    subprocess.run(
        ["bash", str(case / "scaffold.sh")],
        check=True,
        cwd=work,
        env=GIT_ENV,
        capture_output=True,
        text=True,
    )
    if patch:
        subprocess.run(
            ["git", "apply", str(patch)],
            check=True,
            cwd=work,
            env=GIT_ENV,
            capture_output=True,
            text=True,
        )
    if (case / "hidden").is_dir():
        shutil.copytree(case / "hidden", work, dirs_exist_ok=True)
    path = os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]])
    env = {**GIT_ENV, "PATH": path}
    outcomes = {}
    for command in _checks(case)["commands"]:
        completed = subprocess.run(
            command["run"],
            shell=True,
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            timeout=command.get("timeout", 300),
            check=False,
        )
        output = (completed.stdout + completed.stderr)[-1500:]
        outcomes[command["name"]] = (completed.returncode == 0, output)
    return outcomes
