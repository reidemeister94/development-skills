"""Check that every native eval case follows the suite layout and routes to a real skill."""

from __future__ import annotations

import json
import re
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
