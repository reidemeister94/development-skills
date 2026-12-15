#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# dependencies = ["pyyaml>=6"]
# ///
"""Run a plugin's eval suite on Claude Code, Codex or Antigravity, regrade stored runs, and compare versions.

`run` evaluates the plugin at a git ref, or a plugin copy, with the working tree's cases, so two
versions run identical cases. Claude sessions go through `claude plugin eval`; Codex and Antigravity sessions use
`codex exec` and `agy -p` with the same checks and client-specific grading. Every run keeps its trace,
its final workspace as a patch, and its agent cost, tokens, turns, and seconds.

`regrade` applies the stored patches to fresh fixtures and reruns the checks, so a check fix
costs no session. `ab` compares the working tree's plugin with the plugin at a ref: it selects
the cases the change can move, reuses cached runs, runs only the missing ones, and compares.
`compare` screens all cases with a permutation test, tests each check with Fisher's exact test,
and gives one verdict from quality and cost.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import os
import random
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from math import comb, isfinite
from pathlib import Path
from statistics import median
from typing import Any

import yaml

REPOSITORY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY / "scripts"))
from antigravity_events import TRIAL_FLAGS, completed_steps, session_result  # noqa: E402
from build_antigravity import build_plugin, copy_runtime  # noqa: E402

AGY_MODEL = "gemini-4-neon-medium"
AGY_JUDGE = "claude-opus-5-5-medium"
MODEL = "claude-opus-5-5"
EFFORT = "medium"
CODEX_MODEL = "gpt-6.2-sol"
CODEX_EFFORT = "medium"
MARKETPLACE = "development-skills"
KEYCHAIN_ITEM = "claude-plugin-eval"
CODEX_AUTH = Path.home() / ".codex/auth.json"
CACHE = Path.home() / ".cache/development-skills-plugin-eval"
RESULT_CACHE = CACHE / "results"
PACKAGES = ("pytest", "fastapi", "httpx", "pydantic", "pydantic-settings")
# /usr/bin/git is an xcrun wrapper that writes outside the sandbox; the real binary does not.
REAL_GIT = Path("/Library/Developer/CommandLineTools/usr/bin/git")
# Every case scaffold commits its fixture with this author, so the fixture commit is findable
# even after the agent commits on top of it.
FIXTURE_EMAIL = "eval@example.local"

ALPHA = 0.05  # p-value under which the screen, the cost test, and a confirm run decide
# A check with a one-sided p-value at or under this gets fresh confirm runs: at 3 runs per side
# it flags 3/3 against 1/3 (p = 0.20), a behavior lost in 2 of 3 runs.
FLAG_P = 0.20
COST_MARGIN = 1.10  # a cost change under 10% counts as the same cost
# A case whose cheapest candidate run costs more than this times its dearest baseline run.
CASE_COST_FLAG = 1.25
CONFIRM_RUNS = 5
PERMUTATIONS = 10_000
SEED = 0
JUDGE_VOTES = 1
DEFAULT_SESSION_USD = 0.35  # estimate when no stored run of the case has a cost

# Always-on text reaches every session, whatever the task, so a change to it runs the guard set.
ALWAYS_ON = ("shared/development-loop.md", "shared/writing.md", "skills/brainstorming/SKILL.md")
ALWAYS_ON_PATTERNS = ("hooks/*", "hooks.json", "scripts/antigravity_events.py")
# A case tagged `flow` runs a whole planned task, from plan to review and align-docs: it runs
# only when the files of those steps change, and never in the guard set.
FLOW_PATTERNS = (
    "skills/plan/*", "skills/staff-review/*", "skills/data-modeling/*", "skills/align-docs/*",
    "agents/staff-reviewer.md", "hooks/plan-approved", "hooks/data-modeling",
)  # fmt: skip
MANIFESTS = (
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    ".antigravity-plugin/plugin.json",
)


def word_set(text: str) -> set[str]:
    return set(text.split())


STOPWORDS = {
    "it": word_set(
        "il lo la gli le di del della dei delle dello al alla ai alle allo dal dalla nel nella "
        "nei nelle sul sulla sui che non per con una uno sono è ho ha hanno questo questa "
        "questi anche più ma già quando dove perché cosa tutti tutte ogni solo dopo prima ora "
        "poi così quindi mentre essere stato stata fatto viene deve può oggi ancora sempre tra "
        "fra e o se senza come "
    ),
    "en": word_set(
        "the and of to is are was were that this these with for it not be been have has had "
        "from by on at which an or but if when where why what all each only after before now "
        "then will can should would there their they you we so also into does do done its than "
        "because while without "
    ),
}


@dataclass
class Job:
    """One suite run: which plugin tree, which cases, and which agent."""

    plugin: str
    source: Path
    suite: Path
    out: Path
    agent: str = "claude"
    ref: str | None = None
    cases: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    runs: int | None = None
    without: bool = False
    harness: str = "on"
    concurrency: int = 4
    max_cost: float = 100.0


def main() -> int:
    args = parse_args()
    commands: dict[str, Callable[[argparse.Namespace], int]] = {
        "run": run_command,
        "regrade": regrade_command,
        "ab": ab_command,
        "compare": compare_command,
    }
    return commands[args.command](args)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run the suite against one plugin version")
    run.add_argument("--plugin", default="development-skills", choices=["development-skills"])
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--ref", help="git ref whose plugin files are evaluated")
    source.add_argument("--plugin-dir", type=Path, help="plugin copy to evaluate as is")
    run.add_argument("--out", type=Path, required=True, help="merged result JSON to write")
    run.add_argument("--suite", type=Path, help="eval suite folder; default evals")
    run.add_argument("--tag", action="append", default=[], help="keep cases with this tag")
    run.add_argument("--case", action="append", default=[], help="case name; repeatable")
    run.add_argument("--cases", type=Path, help="file listing case names, one per line")
    run.add_argument("--runs", type=int, help="runs per case; default is each case's runs")
    run.add_argument("--without-plugin", action="store_true", help="add the no-plugin arm")
    add_session_options(run)

    regrade = commands.add_parser("regrade", help="rerun the checks on stored runs")
    regrade.add_argument("result", type=Path, help="result JSON written by run or ab")
    regrade.add_argument("--suite", type=Path, help="eval suite folder; default the plugin's")
    regrade.add_argument("--rejudge", action="store_true", help="also rerun the LLM graders")

    ab = commands.add_parser("ab", help="compare the working tree's plugin with a git ref")
    ab.add_argument("--plugin", default="development-skills", choices=["development-skills"])
    ab.add_argument("--base", required=True, help="git ref of the baseline plugin")
    ab.add_argument("--case", action="append", default=[], help="run these cases instead")
    ab.add_argument("--runs", type=int, default=3, help="runs per case and side")
    ab.add_argument("--fresh", action="store_true", help="run new sessions, ignore cached runs")
    ab.add_argument("--yes", action="store_true", help="run the planned sessions")
    ab.add_argument("--out-dir", type=Path, default=REPOSITORY / "results/ab")
    add_session_options(ab)

    compare = commands.add_parser("compare", help="compare two merged results")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument("--cases", type=Path, help="file listing the case names to compare")
    compare.add_argument("--out", type=Path, help="also write the comparison as JSON")
    args = parser.parse_args()
    if args.command not in ("ab", "run"):
        return args
    if args.agent == "claude":
        if args.allow_unpriced:
            parser.error("Claude accepts --max-cost-usd")
        if args.max_cost_usd is None:
            args.max_cost_usd = 100.0
        if not isfinite(args.max_cost_usd) or args.max_cost_usd <= 0:
            parser.error("the budget must be positive and finite")
    elif args.max_cost_usd is not None:
        parser.error("only Claude can enforce --max-cost-usd")
    elif (args.command == "run" or args.yes) and not args.allow_unpriced:
        parser.error("this client has no dollar limit. Confirm with --allow-unpriced")
    return args


def add_session_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--agent", choices=("claude", "codex", "antigravity"), default="claude")
    parser.add_argument(
        "--harness", choices=("on", "off"), default="on",
        help="off: every case starts with the harness turned off in its project",
    )  # fmt: skip
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--max-cost-usd", type=float, help="Claude budget across all groups")
    parser.add_argument(
        "--allow-unpriced", action="store_true", help="accept uncapped CLI sessions and judging"
    )


# ---------------------------------------------------------------------------
# run


def run_command(args: argparse.Namespace) -> int:
    if args.cases:
        args.case += args.cases.read_text().split()
    suite = args.suite or REPOSITORY / "evals"
    if not suite.is_dir():
        raise SystemExit(f"no eval suite at {suite}")
    with tempfile.TemporaryDirectory(prefix="plugin-eval-source-") as scratch:
        source = args.plugin_dir or extract_plugin(args.ref, args.plugin, Path(scratch) / "p")
        job = Job(
            plugin=args.plugin, source=source, suite=suite, out=args.out, agent=args.agent,
            ref=args.ref, cases=args.case, tags=args.tag, runs=args.runs,
            without=args.without_plugin, harness=args.harness, concurrency=args.concurrency,
            max_cost=args.max_cost_usd,
        )  # fmt: skip
        result, code, _ = run_suite(job)
    print(format_summary(result))
    return code


def run_suite(job: Job) -> tuple[dict[str, Any], int, dict[str, list[Path]]]:
    """Run the sessions, write the result next to its traces and patches, and cache the runs."""
    work = Path(tempfile.mkdtemp(prefix="plugin-eval-"))
    try:
        plugin = prepare_plugin(job, work / "plugin")
        runner = run_claude if job.agent == "claude" else run_cli
        result, code = runner(job, plugin, work)
        result["evalRun"] = {
            "plugin": job.plugin,
            "ref": job.ref,
            "sha": resolve_sha(job.ref),
            "pluginDir": None if job.ref else str(job.source),
            "agent": job.agent,
            "model": agent_model(job.agent),
            "effort": agent_effort(job.agent),
            "clientVersion": client_version(job.agent),
            "alwaysOnChars": always_on_chars(plugin),
            "harness": job.harness,
            "exitCode": code,
        }
        job.out.parent.mkdir(parents=True, exist_ok=True)
        job.out.write_text(json.dumps(result, indent=2) + "\n")
        stored = store_in_cache(result, job, plugin)
        return result, code, stored
    finally:
        remove_tree(work)


def extract_plugin(ref: str, plugin: str, target: Path) -> Path:
    archive = subprocess.run(
        ["git", "archive", ref],
        cwd=REPOSITORY,
        capture_output=True,
        check=True,
    )
    extract = target.parent / f"{target.name}-extract"
    extract.mkdir(parents=True)
    subprocess.run(["tar", "-x", "-C", str(extract)], input=archive.stdout, check=True)
    copy_runtime(extract, target)
    shutil.rmtree(extract)
    return target


def prepare_plugin(job: Job, target: Path) -> Path:
    copy_runtime(job.source, target)
    # A plugin loaded from a directory gets no forced output style, so the
    # development-skills session-start hook adds the writing contract on this marker.
    (target / ".inject-writing").touch()
    shutil.copytree(
        job.suite, target / "evals", ignore=shutil.ignore_patterns("results", "__pycache__")
    )
    if job.cases:
        missing = [name for name in job.cases if not (job.suite / name / "case.yaml").is_file()]
        if missing:
            raise SystemExit(f"unknown case: {', '.join(missing)}")
        for case in (target / "evals").glob("*/case.yaml"):
            if case.parent.name not in job.cases:
                shutil.rmtree(case.parent)
    if job.harness == "off":
        for case in (target / "evals").glob("*/case.yaml"):
            turn_harness_off(case.parent)
    return target


# The lines of harness-off-skips-the-process/scaffold.sh that turn the harness off, then fold
# the setting into the fixture commit, so the workspace checks do not count it as a change.
HARNESS_OFF = """mkdir -p .agents
printf 'harness=off\\n' > .agents/development-skills.conf
if [ -d .git ]; then
  git add -A
  git -c user.email=eval@example.local -c user.name=Eval commit -q --amend --no-edit
fi
"""


def turn_harness_off(case_dir: Path) -> None:
    """Run the case's scaffold, then the harness-off lines; most scaffolds end with `exec`,
    so the lines go in a new scaffold that calls the original one."""
    definition = load_case(case_dir)
    original = definition.get("context", {}).get("scaffold_script")
    script = "#!/usr/bin/env bash\nset -euo pipefail\n"
    if original:
        script += f'bash "$(dirname "${{BASH_SOURCE[0]}}")/{original}"\n'
    wrapper = case_dir / "scaffold-harness-off.sh"
    wrapper.write_text(script + HARNESS_OFF)
    wrapper.chmod(0o755)
    definition.setdefault("context", {})["scaffold_script"] = "scaffold-harness-off.sh"
    (case_dir / "case.yaml").write_text(yaml.safe_dump(definition, sort_keys=False))


def run_claude(job: Job, plugin: Path, work: Path) -> tuple[dict[str, Any], int]:
    native = work / "native.json"
    home = work / "home"
    home.mkdir()
    definitions = {case.parent.name: load_case(case.parent)
                   for case in (plugin / "evals").glob("*/case.yaml")}  # fmt: skip
    command = [
        "claude", "plugin", "eval", str(plugin),
        "--model", MODEL, "--judge-model", MODEL,
        "--scaffold", "--trust-plugin", "--keep-temp", "--no-publish",
        "--allow-tools", "Bash", "Write", "Edit",
        "--ablation", "with-without" if job.without else "none",
        "--concurrency", str(job.concurrency),
        "--max-cost-usd", str(job.max_cost),
        "--threshold", "0",
        "--json", str(native),
    ]  # fmt: skip
    for tag in job.tags:
        command += ["--tag", tag]
    if job.runs:
        command += ["--runs", str(job.runs)]
    completed = subprocess.run(command, env=session_env(home), cwd=work, check=False)
    if not native.is_file():
        raise SystemExit(f"claude plugin eval wrote no result (exit {completed.returncode})")
    result = load(native)
    if not result.get("cases"):
        raise SystemExit("claude plugin eval ran no case; check --case and --tag")
    apply_checks(result, plugin / "evals", definitions, job)
    limited = sum("session limit" in (run.get("error") or "") for run in all_runs(result))
    if limited:
        print(
            f"{limited} runs stopped on the account session limit; rerun those cases after the reset",
            file=sys.stderr,
        )
        return result, 2
    return result, 0


def session_env(home: Path) -> dict[str, str]:
    token = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_ITEM, "-w"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()  # fmt: skip
    if not token:
        raise SystemExit(
            f"Keychain item {KEYCHAIN_ITEM!r} is missing. Run `claude setup-token`, then "
            f'`security add-generic-password -a "$USER" -s {KEYCHAIN_ITEM} -w` and paste it.'
        )
    home.mkdir(parents=True, exist_ok=True)
    return {
        **os.environ,
        "HOME": str(home),
        "CLAUDE_CODE_OAUTH_TOKEN": token,
        "CLAUDE_CODE_EFFORT_LEVEL": EFFORT,
        # Sessions and judge calls reuse a prompt within minutes: a 5-minute cache write costs
        # 1.25x the input price, the default 1-hour one 2x.
        "FORCE_PROMPT_CACHING_5M": "1",
        "PATH": os.pathsep.join([str(tool_bin()), str(python_bin()), os.environ["PATH"]]),
    }


def tool_bin() -> Path:
    path = CACHE / "bin"
    path.mkdir(parents=True, exist_ok=True)
    shim = path / "git"
    if REAL_GIT.is_file() and not shim.exists():
        shim.write_text(f'#!/bin/sh\nexec "{REAL_GIT}" "$@"\n')
        shim.chmod(0o755)
    return path


def python_bin() -> Path:
    venv = CACHE / "venv"
    if not (venv / "bin/pytest").is_file():
        subprocess.run(["uv", "venv", "--quiet", "--python", "3.14", str(venv)], check=True)
        subprocess.run(
            ["uv", "pip", "install", "--quiet", "--python", str(venv / "bin/python"), *PACKAGES],
            check=True,
        )
    return venv / "bin"


def check_env() -> dict[str, str]:
    path = os.pathsep.join([str(CACHE / "venv/bin"), os.environ["PATH"]])
    return {**os.environ, "PATH": path}


def apply_checks(
    result: dict[str, Any], suite: Path, definitions: dict[str, dict[str, Any]], job: Job
) -> None:
    """Keep every run's trace, metrics, and workspace patch, add checks.json and the judge's
    verdicts, and remove the kept run."""
    traces, patches = traces_dir(job.out), patches_dir(job.out)
    traces.mkdir(parents=True, exist_ok=True)
    patches.mkdir(parents=True, exist_ok=True)
    for case in result.get("cases", []):
        case_dir = suite / case["name"]
        spec = load_checks(case_dir)
        definition = definitions[case["name"]]
        routing = "routing" in definition.get("tags", [])
        for arm, runs in case.get("arms", {}).items():
            for index, run in enumerate(runs):
                name = f"{case['name']}__{arm}__{index}"
                kept = Path(run["tracePath"]).parent.parent if run.get("tracePath") else None
                workspace = kept / "sealed/home/cwd" if kept else None
                if kept:
                    unseal(kept)
                    if (kept / "out/trace.jsonl").is_file():
                        shutil.copy(kept / "out/trace.jsonl", traces / f"{name}.jsonl")
                        run["tracePath"] = str(traces / f"{name}.jsonl")
                trace = Path(run.get("tracePath") or traces / f"{name}.jsonl")
                run.update(session_metrics(trace))
                run["rubricHash"] = rubric_hash(definition)
                run.setdefault("graders", [])
                if workspace and workspace.is_dir():
                    save_patch(workspace, patches / f"{name}.patch", run)
                # A routing case stops after the first turns on purpose; its graders decide.
                if routing and "Reached maximum number of turns" in (run.get("error") or ""):
                    run["error"] = None
                if spec and run.get("error") is None and workspace:
                    run["graders"].extend(evaluate_checks(spec, workspace, case_dir, trace))
                if kept:
                    remove_tree(kept)
                rescore(run)
                run["passed"] = run["score"] == 1.0
        update_aggregates(case)
    update_overall(result)


def session_metrics(trace: Path) -> dict[str, Any]:
    """Agent cost without the judge, tokens, turns, seconds, and final-message words.

    A session that waits for a background task ends with one result event per stretch of work:
    seconds, turns, and tokens add up over them. `total_cost_usd` already covers the whole
    session in each of them, so the cost is the largest one, not their sum.
    """
    events = [event for event in trace_events(trace) if event.get("type") == "result"]
    if not events:
        return {}
    usages = [event.get("usage") or {} for event in events]
    costs = [event["total_cost_usd"] for event in events if event.get("total_cost_usd") is not None]
    durations = [event["duration_ms"] for event in events if event.get("duration_ms") is not None]
    turns = [event["num_turns"] for event in events if event.get("num_turns") is not None]
    inputs = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    return {
        "agentCostUsd": max(costs) if costs else None,
        "inputTokens": sum(usage.get(key) or 0 for usage in usages for key in inputs),
        "outputTokens": sum(usage.get("output_tokens") or 0 for usage in usages),
        "turns": sum(turns) if turns else None,
        "seconds": round(sum(durations) / 1000, 1) if durations else None,
        "finalWords": len(final_message(trace).split()),
    }


def result_event(trace: Path) -> dict[str, Any] | None:
    found = None
    for event in trace_events(trace):
        if event.get("type") == "result":
            found = event
    return found


def trace_events(trace: Path) -> Iterator[dict[str, Any]]:
    if not trace.is_file():
        return
    for line in trace.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


def save_patch(workspace: Path, path: Path, run: dict[str, Any]) -> None:
    patch = workspace_patch(workspace)
    if patch is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(patch)
        run["patchPath"] = str(path)


def workspace_patch(workspace: Path) -> bytes | None:
    """The final workspace as a binary diff against the fixture commit, untracked files included."""
    if not (workspace / ".git").exists():
        return None
    fixture = fixture_commit(workspace)
    with tempfile.TemporaryDirectory(prefix="plugin-eval-index-") as scratch:
        # A separate index leaves the workspace's own index as the agent left it.
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch) / "index")}
        for arguments in (["read-tree", fixture], ["add", "-A"]):
            subprocess.run(["git", *arguments], cwd=workspace, env=env, check=True)
        return subprocess.run(
            ["git", "diff", "--cached", "--binary", fixture],
            cwd=workspace, env=env, capture_output=True, check=True,
        ).stdout  # fmt: skip


def fixture_commit(workspace: Path) -> str:
    def git(*arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments], cwd=workspace, capture_output=True, text=True, check=False
        ).stdout.strip()

    return git("log", "-1", "--format=%H", f"--author={FIXTURE_EMAIL}") or git("rev-parse", "HEAD")


# ---------------------------------------------------------------------------
# checks


def evaluate_checks(
    spec: dict[str, Any], workspace: Path, case_dir: Path, trace: Path
) -> list[dict[str, Any]]:
    graders: list[dict[str, Any]] = []

    def record(name: str, passed: bool, explanation: str) -> None:
        graders.append(
            {"name": name, "type": "check", "passed": passed, "scored": True,
             "explanation": explanation}
        )  # fmt: skip

    if not workspace.is_dir():
        record("workspace", False, f"final workspace missing at {workspace}")
        return graders
    with tempfile.TemporaryDirectory(prefix="plugin-eval-check-") as scratch:
        copy = Path(scratch) / "cwd"
        shutil.copytree(workspace, copy, symlinks=True)
        changed = changed_files(copy)
        if "changed_files_exact" in spec:
            expected = sorted(spec["changed_files_exact"])
            record("changed_files_exact", changed == expected, f"changed {changed}")
        if "clean_worktree" in spec:
            clean = not changed
            record("clean_worktree", clean == spec["clean_worktree"], f"changed {changed}")
        text = assistant_text(trace) if trace.is_file() else ""
        for index, needle in enumerate(spec.get("transcript_contains", [])):
            record(f"transcript_contains_{index}", needle in text, f"looked for {needle!r}")
        if "first_action" in spec:
            passed, explanation = first_action_matches(spec["first_action"], actions(trace))
            record("first_action", passed, explanation)
        if "tool_sequence" in spec:
            passed, explanation = sequence_matches(spec["tool_sequence"], actions(trace))
            record("tool_sequence", passed, explanation)
        if "skills_absent" in spec:
            invoked = [value for kind, value in actions(trace) if kind == "skill"]
            for name in spec["skills_absent"]:
                found = [skill for skill in invoked if skill.split(":")[-1] == name]
                record(f"skills_absent_{name}", not found, f"invoked {invoked}")
        if "final_language" in spec:
            passed, explanation = language_matches(spec["final_language"], final_message(trace))
            record("final_language", passed, explanation)
        hidden = case_dir / "hidden"
        if hidden.is_dir():
            shutil.copytree(hidden, copy, dirs_exist_ok=True)
        for command in spec.get("commands", []):
            completed = subprocess.run(
                command["run"], shell=True, cwd=copy, capture_output=True, text=True,
                timeout=command.get("timeout", 300), env=check_env(),
            check=False)  # fmt: skip
            output = (completed.stdout + completed.stderr)[-1500:]
            record(command["name"], completed.returncode == 0, output)
    return graders


def changed_files(workspace: Path) -> list[str]:
    if not (workspace / ".git").exists():
        return ["<no git repository>"]

    def git(*arguments: str) -> list[str]:
        completed = subprocess.run(
            ["git", *arguments], cwd=workspace, capture_output=True, text=True, check=True
        )
        return completed.stdout.splitlines()

    tracked = git("diff", fixture_commit(workspace), "--name-only")
    untracked = git("ls-files", "--others", "--exclude-standard")
    return sorted({*tracked, *untracked})


def language_matches(expected: str, message: str) -> tuple[bool, str]:
    """Pass when most stopwords of the final message belong to the expected language."""
    if expected not in STOPWORDS:
        return False, f"unknown language {expected!r}; known: {', '.join(STOPWORDS)}"
    counts = language_counts(message)
    total = sum(counts.values())
    if not total:
        return False, "no stopword of a known language in the final message"
    share = counts[expected] / total
    detail = ", ".join(f"{language} {count}" for language, count in counts.items())
    return share >= 0.6, f"{expected} share {share:.2f} of stopwords ({detail})"


def language_counts(message: str) -> dict[str, int]:
    """Stopword hits per language, after removing code, links, and paths, which are English."""
    prose = re.sub(r"```.*?```", " ", message, flags=re.DOTALL)
    prose = re.sub(r"`[^`]*`|https?://\S+|\S*/\S*", " ", prose)
    words = re.findall(r"[^\W\d_]+", prose.lower())
    return {language: sum(word in stop for word in words) for language, stop in STOPWORDS.items()}


FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob"}


def actions(trace: Path) -> list[tuple[str, str]]:
    """Ordered (kind, value) pairs: file_change paths, command_execution commands, assistant_output text."""
    found: list[tuple[str, str]] = []
    for block in assistant_blocks(trace):
        if block.get("type") == "text":
            found.append(("assistant_output", block["text"]))
        elif block.get("type") == "tool_use":
            arguments = block.get("input") or {}
            if block.get("name") in FILE_TOOLS:
                path = arguments.get("file_path") or arguments.get("notebook_path") or ""
                found.append(("file_change", path))
            elif block.get("name") == "Bash":
                found.append(("command_execution", arguments.get("command", "")))
            elif block.get("name") == "Skill":
                found.append(("skill", arguments.get("skill", "")))
            elif block.get("name") in READ_TOOLS:
                target = arguments.get("file_path") or arguments.get("pattern") or ""
                found.append(("file_read", target))
    return found


def assistant_blocks(trace: Path) -> Iterator[dict[str, Any]]:
    for event in trace_events(trace):
        if event.get("type") != "assistant":
            continue
        for block in event.get("message", {}).get("content", []):
            if isinstance(block, dict):
                yield block


def step_matches(step: dict[str, str], action: tuple[str, str]) -> bool:
    """`any` matches every tool action, so a read by Read or by Bash `cat` counts the same."""
    kind, value = action
    if step["tool"] == "any":
        return kind != "assistant_output" and step["contains"] in value
    return kind == step["tool"] and step["contains"] in value


def first_action_matches(step: dict[str, str], observed: list[tuple[str, str]]) -> tuple[bool, str]:
    tools = [action for action in observed if action[0] != "assistant_output"]
    if not tools:
        return False, "no tool call"
    return step_matches(step, tools[0]), f"first tool call {tools[0][0]}: {tools[0][1][:120]!r}"


def sequence_matches(
    steps: list[dict[str, str]], observed: list[tuple[str, str]]
) -> tuple[bool, str]:
    position = 0
    for step in steps:
        while position < len(observed) and not step_matches(step, observed[position]):
            position += 1
        if position == len(observed):
            return False, f"missing {step['tool']} containing {step['contains']!r} in order"
        position += 1
    return True, "all steps observed in order"


def assistant_text(trace: Path) -> str:
    return "\n".join(
        block["text"] for block in assistant_blocks(trace) if block.get("type") == "text"
    )


def final_message(trace: Path) -> str:
    event = result_event(trace)
    if event and isinstance(event.get("result"), str) and event["result"].strip():
        return event["result"]
    texts = [block["text"] for block in assistant_blocks(trace) if block.get("type") == "text"]
    return texts[-1] if texts else ""


def case_graders(
    definition: dict[str, Any],
    workspace: Path,
    trace: Path,
    arm: str,
    judge: bool,
    agent: str = "claude",
) -> list[dict[str, Any]]:
    """Apply the case graders to a normalized CLI trace or a replay."""
    graders = []
    for spec in definition.get("graders", []):
        if spec.get("arm") == "with" and arm != "with":
            continue
        if spec["type"] == "tool_used":
            passed, explanation = tool_used(spec, trace)
        elif spec["type"] == "regex":
            passed, explanation = regex_matches(spec, workspace, trace)
        elif spec["type"] == "llm" and judge:
            graders.append(llm_grader(spec, final_message(trace), agent))
            continue
        elif spec["type"] == "llm":
            continue
        else:
            passed, explanation = False, f"grader type {spec['type']!r} is not supported here"
        graders.append(grader_result(spec, passed, explanation))
    return graders


def grader_result(spec: dict[str, Any], passed: bool, explanation: str) -> dict[str, Any]:
    return {
        "name": spec["name"], "type": spec["type"], "passed": passed,
        "weight": spec.get("weight", 1), "explanation": explanation, "withOnly": False,
        "scored": True,
    }  # fmt: skip


def tool_used(spec: dict[str, Any], trace: Path) -> tuple[bool, str]:
    pattern = re.compile(spec["input_match"]) if spec.get("input_match") else None
    count = sum(
        block.get("type") == "tool_use"
        and block.get("name") == spec["tool"]
        and (pattern is None or bool(pattern.search(json.dumps(block.get("input") or {}))))
        for block in assistant_blocks(trace)
    )
    low, high = spec.get("min", 0), spec.get("max")
    passed = count >= low and (high is None or count <= high)
    return (
        passed,
        f"{spec['tool']} called {count}x (expected {low}..{high if high is not None else ''})",
    )


def regex_matches(spec: dict[str, Any], workspace: Path, trace: Path) -> tuple[bool, str]:
    target = spec.get("target") or {"source": "final"}
    if target.get("source") == "file":
        path = workspace / target["path"]
        if not path.is_file():
            return False, f"{target['path']} is missing"
        text = path.read_text(errors="replace")
    elif target.get("source") in ("final", "final_message", "response"):
        text = final_message(trace)
    else:
        return False, f"regex target {target.get('source')!r} is not supported here"
    found = re.search(spec["pattern"], text, re.MULTILINE) is not None
    wanted = spec.get("match", "contains") == "contains"
    return found == wanted, f"pattern {'found' if found else 'not found'}"


# The message comes first, so the calls for one run's rubrics share a cached prefix.
JUDGE_PROMPT = """You grade the final message of an AI coding agent against one rubric.
Judge only from the message. Answer PASS or FAIL on the first line, then give the reason in one sentence.

Final message:
<message>
{message}
</message>

Rubric:
{criteria}
"""


def llm_grader(spec: dict[str, Any], message: str, agent: str = "claude") -> dict[str, Any]:
    """Use the Claude judge through the same provider as the trial when available."""
    votes, cost = [], 0.0
    with tempfile.TemporaryDirectory(prefix="plugin-eval-judge-") as scratch:
        agy = agent == "antigravity"
        env = agy_env() if agy else session_env(Path(scratch) / "home")
        prompt = JUDGE_PROMPT.format(criteria=spec["criteria"].strip(), message=message)
        if agy:
            exclude_plugins(Path(scratch))
            command = [
                "agy",
                "--model",
                AGY_JUDGE,
                "--sandbox",
                "--settings",
                '{"toolPermission":"strict"}',
                "--output-format",
                "json",
                "-p",
                prompt,
            ]
        else:
            command = [
                "claude",
                "-p",
                "--model",
                MODEL,
                "--tools",
                "",
                "--output-format",
                "json",
                "--no-session-persistence",
            ]
        for _ in range(JUDGE_VOTES):
            completed = subprocess.run(
                command, input="" if agy else prompt, env=env, cwd=scratch, capture_output=True, text=True,
                timeout=300, check=False,
            )  # fmt: skip
            try:
                answer = json.loads(completed.stdout)
            except json.JSONDecodeError:
                answer = {}
            cost += answer.get("total_cost_usd") or 0.0
            verdict = re.search(
                r"\b(PASS|FAIL)\b", answer.get("response" if agy else "result") or ""
            )
            if (
                completed.returncode
                or answer.get("is_error")
                or not verdict
                or (agy and answer.get("status") != "SUCCESS")
            ):
                return grader_result(spec, False, "skipped: judge returned no verdict")
            votes.append(bool(verdict) and verdict.group(1) == "PASS")
    explanation = "judge votes: " + " ".join("PASS" if vote else "FAIL" for vote in votes)
    result = grader_result(spec, sum(votes) * 2 > len(votes), explanation)
    result.update(judgeVotes=votes, evidence=message, costUsd=round(cost, 6))
    return result


def rescore(run: dict[str, Any]) -> None:
    # A grader the native runner skipped at the cost ceiling was never judged: the run has no
    # score, so compare treats it as an error instead of a failure.
    skipped = [
        g for g in run.get("graders", []) if (g.get("explanation") or "").startswith("skipped:")
    ]
    if skipped and run.get("error") is None:
        run["error"] = (
            f"{len(skipped)} graders skipped: {skipped[0]['explanation'].removeprefix('skipped: ')}"
        )
    scored = [grader for grader in run.get("graders", []) if grader.get("scored", True)]
    if run.get("error") is not None or not scored:
        run["score"] = 0.0
        return
    run["score"] = sum(grader["passed"] for grader in scored) / len(scored)


def update_aggregates(case: dict[str, Any]) -> None:
    with_runs = case.get("arms", {}).get("with", [])
    if with_runs:
        case.setdefault("aggregates", {})["score"] = mean([run["score"] for run in with_runs])


def update_overall(result: dict[str, Any]) -> None:
    scores = [case.get("aggregates", {}).get("score", 0.0) for case in result.get("cases", [])]
    if scores:
        result.setdefault("aggregates", {})["overallScore"] = mean(scores)


# ---------------------------------------------------------------------------
# Headless CLI sessions


def run_cli(job: Job, plugin: Path, work: Path) -> tuple[dict[str, Any], int]:
    """Run each headless session in its own fixture, then apply the same graders."""
    if job.agent == "codex" and not CODEX_AUTH.is_file():
        raise SystemExit(f"Codex login missing at {CODEX_AUTH}; run `codex login` first")
    suite = plugin / "evals"
    cases = {}
    for case_file in sorted(suite.glob("*/case.yaml")):
        definition = load_case(case_file.parent)
        tags = definition.get("tags", [])
        if job.tags and not set(job.tags) & set(tags):
            continue
        if "routing" in tags:
            print(
                f"skipped {case_file.parent.name}: {job.agent} cannot limit tools or turns for routing"
            )
            continue
        cases[case_file.parent.name] = definition
    arms = ("with", "without") if job.without else ("with",)
    tasks = [
        (name, arm, index)
        for name, definition in cases.items()
        for arm in arms
        for index in range(job.runs or definition.get("runs", 3))
    ]
    started = time.time()
    with ThreadPoolExecutor(max_workers=job.concurrency) as pool:
        runs = list(pool.map(lambda task: cli_case_run(job, plugin, cases[task[0]], *task), tasks))
    result_cases = []
    for name, definition in cases.items():
        execution = definition.get("execution", {})
        case = {
            "name": name, "dir": f"evals/{name}", "promptMarkdown": execution.get("prompt"),
            "runsPerCase": job.runs or definition.get("runs", 3),
            "timeoutSeconds": execution.get("timeout_seconds"), "graders": definition.get("graders", []),
            "arms": {arm: [run for task, run in zip(tasks, runs, strict=True) if task[:2] == (name, arm)] for arm in arms},
        }  # fmt: skip
        update_aggregates(case)
        result_cases.append(case)
    result = {
        "schemaVersion": 1,
        "startedAt": datetime.fromtimestamp(started, UTC).isoformat(),
        "durationSeconds": round(time.time() - started),
        "costUsd": sum(run.get("costUsd") or 0.0 for run in runs),
        "cases": result_cases,
        "aggregates": {},
    }
    update_overall(result)
    return result, 0


def cli_case_run(
    job: Job, plugin: Path, definition: dict[str, Any], name: str, arm: str, index: int
) -> dict[str, Any]:
    label = f"{name}__{arm}__{index}"
    trace = traces_dir(job.out) / f"{label}.jsonl"
    trace.parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix=f"plugin-eval-{job.agent}-"))
    try:
        cwd = root / "home/cwd"
        cwd.mkdir(parents=True)
        scaffold(plugin / "evals" / name, definition, cwd)
        started = time.monotonic()
        session, convert = (
            (antigravity_session, antigravity_trace)
            if job.agent == "antigravity"
            else (codex_session, codex_trace)
        )
        events, error = session(job.plugin, plugin if arm == "with" else None, definition, root)
        seconds = time.monotonic() - started
        trace.write_text(
            "".join(json.dumps(line) + "\n" for line in convert(events, job.plugin, seconds))
        )
        run: dict[str, Any] = {"score": 0.0, "error": error, "tracePath": str(trace), "graders": []}
        run.update(session_metrics(trace))
        save_patch(cwd, patches_dir(job.out) / f"{label}.patch", run)
        if error is None:
            case_dir = plugin / "evals" / name
            run["graders"] = case_graders(definition, cwd, trace, arm, judge=True, agent=job.agent)
            run["graders"] += evaluate_checks(load_checks(case_dir), cwd, case_dir, trace)
        run["judgeCostUsd"] = round(sum(g.pop("costUsd", 0.0) for g in run["graders"]), 6)
        run["costUsd"] = run["judgeCostUsd"] + (run.get("agentCostUsd") or 0.0)
        rescore(run)
        run["passed"] = run["score"] == 1.0
        return run
    finally:
        remove_tree(root)


def agy_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in {"GEMINI_API_KEY", "GOOGLE_API_KEY"}}


@cache
def installed_plugins() -> list[str]:
    listing = subprocess.check_output(["agy", "plugin", "list", "--json"], text=True)
    return [p["name"] for p in json.loads(listing) if p["enabled"]]


def exclude_plugins(cwd: Path, keep: str | None = None) -> Path:
    manifest = cwd / ".agents/plugins.json"
    if not manifest.resolve().is_relative_to(cwd.resolve()):
        raise ValueError(f"Fixture points outside its workspace: {manifest}")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("x") as handle:
        json.dump({"exclude": [p for p in installed_plugins() if p != keep]}, handle)
    return manifest


def antigravity_session(
    plugin_name: str, plugin: Path | None, definition: dict[str, Any], root: Path
) -> tuple[list[dict[str, Any]], str | None]:
    """Use the signed-in CLI. The workspace copy wins over the global plugin."""
    cwd = root / "home/cwd"
    manifest = exclude_plugins(cwd, plugin_name if plugin else None)
    dest = cwd / ".agents/plugins" / plugin_name
    if plugin:
        if dest.exists() or dest.is_symlink() or not dest.resolve().is_relative_to(cwd.resolve()):
            raise ValueError(f"Fixture conflicts with the plugin at {dest}")
        build_plugin(plugin, dest, workspace=True)
    exclude = cwd / ".git/info/exclude"
    if exclude.parent.is_dir() and exclude.resolve().is_relative_to(cwd.resolve()):
        with exclude.open("a") as out:
            out.write(f"\n/.agents/plugins.json\n/.agents/plugins/{plugin_name}/\n")
    execution = definition["execution"]
    timeout = execution.get("timeout_seconds", 900)
    env = {
        **agy_env(),
        "PATH": os.pathsep.join([str(tool_bin()), str(python_bin()), os.environ["PATH"]]),
    }
    try:
        done = subprocess.run(
            [
                "agy",
                "--model",
                AGY_MODEL,
                *TRIAL_FLAGS,
                "--print-timeout",
                f"{timeout}s",
                "-p",
                execution["prompt"],
            ],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout + 10,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return [], f"timed out after {timeout}s"
    finally:
        if manifest.resolve().is_relative_to(cwd.resolve()):
            manifest.unlink(missing_ok=True)
        if plugin and dest.resolve().is_relative_to(cwd.resolve()) and dest.is_dir():
            shutil.rmtree(dest)
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    result = session_result(events)
    if done.returncode or result.get("status") != "SUCCESS":
        error = result.get("error") or f"agy exited {done.returncode}: {result.get('status')}"
        return events, error
    return events, None


def antigravity_trace(events: list[dict], plugin: str, seconds: float) -> list[dict]:
    lines = []

    def emit(block: dict, role: str = "assistant") -> None:
        lines.append({"type": role, "message": {"content": [block]}})

    last_text = ""
    for call, output in completed_steps(events):
        if call is None:
            emit({"type": "text", "text": output})
            last_text = output
            continue
        last_text = ""
        args = call["input"]
        target = {"Read": args.get("file_path"), "Bash": args.get("command")}.get(
            call["name"]
        ) or ""
        if f"/{plugin}/" in target:
            for skill in SKILL_READ.findall(target):
                emit({"type": "tool_use", "name": "Skill", "input": {"skill": f"{plugin}:{skill}"}})
        emit({"type": "tool_use", **call})
        if output:
            emit({"type": "tool_result", "content": str(output)[-4000:]}, "user")
    result = session_result(events)
    usage = result.get("usage") or {}
    final = result.get("response") or ""
    if final and final.strip() != last_text.strip():
        emit({"type": "text", "text": final})
    lines.append(
        {
            "type": "result",
            "num_turns": result.get("num_turns"),
            "duration_ms": round(seconds * 1000),
            "total_cost_usd": None,
            "result": final,
            # agy reports total = input + output. Preserve cache telemetry outside the sum.
            "usage": {
                "input_tokens": usage.get("input_tokens") or 0,
                "cache_read_tokens": usage.get("cache_read_tokens") or 0,
                "output_tokens": usage.get("output_tokens") or 0,
            },
        }
    )
    return lines


def codex_session(
    plugin_name: str, plugin: Path | None, definition: dict[str, Any], root: Path
) -> tuple[list[dict[str, Any]], str | None]:
    """One headless Codex session; the login copy lives only inside `root`, which the caller deletes."""
    home, codex_home, cwd = root / "home", root / "home/.codex", root / "home/cwd"
    codex_home.mkdir(parents=True, exist_ok=True)
    (codex_home / "config.toml").write_text(
        f'model = "{CODEX_MODEL}"\nmodel_reasoning_effort = "{CODEX_EFFORT}"\n\n'
        # Only the plugin under test: no remote plugins or connected apps.
        "[features]\nremote_plugin = false\napps = false\n"
    )
    env = {
        **os.environ,
        "HOME": str(home),
        "CODEX_HOME": str(codex_home),
        "PATH": os.pathsep.join([str(tool_bin()), str(python_bin()), os.environ["PATH"]]),
    }
    if plugin:
        install_codex_plugin(plugin_name, plugin, root / "marketplace", codex_home, env)
    auth = codex_home / "auth.json"
    auth.touch(mode=0o600, exist_ok=False)
    auth.write_bytes(CODEX_AUTH.read_bytes())
    execution = definition.get("execution", {})
    timeout = execution.get("timeout_seconds", 900)
    command = [
        "codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check",
        "--dangerously-bypass-hook-trust", "--sandbox", "workspace-write",
        # Claude Code sessions reach the network; without it uv cannot install a project's tools.
        "-c", "sandbox_workspace_write.network_access=true",
        "--cd", str(cwd), execution["prompt"],
    ]  # fmt: skip
    process = subprocess.Popen(
        command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, start_new_session=True,
    )  # fmt: skip
    error = None
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        error = f"timed out after {timeout}s"
    finally:
        auth.unlink(missing_ok=True)
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    if error is None and process.returncode != 0:
        error = f"codex exited {process.returncode}: {stderr.strip()[-500:]}"
    failed = [event for event in events if event.get("type") in ("turn.failed", "error")]
    if error is None and failed:
        error = json.dumps(failed[-1])[:500]
    return events, error


def install_codex_plugin(
    name: str, plugin: Path, marketplace: Path, codex_home: Path, env: dict[str, str]
) -> None:
    shutil.copytree(
        plugin,
        marketplace / "plugins" / name,
        symlinks=True,
        ignore=shutil.ignore_patterns("evals"),
    )
    catalog = {
        "name": MARKETPLACE,
        "plugins": [{"name": name, "source": {"source": "local", "path": f"./plugins/{name}"},
                     "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}}],
    }  # fmt: skip
    (marketplace / ".agents/plugins").mkdir(parents=True)
    (marketplace / ".agents/plugins/marketplace.json").write_text(json.dumps(catalog))
    with (codex_home / "config.toml").open("a") as config:
        config.write(
            f'\n[marketplaces.{MARKETPLACE}]\nsource_type = "local"\nsource = "{marketplace}"\n'
        )
    subprocess.run(
        ["codex", "plugin", "add", f"{name}@{MARKETPLACE}", "--json"],
        env=env, capture_output=True, check=True, timeout=120,
    )  # fmt: skip


SKILL_READ = re.compile(r"/skills/([A-Za-z0-9_.-]+)/SKILL\.md")


def codex_trace(events: list[dict[str, Any]], plugin: str, seconds: float) -> list[dict[str, Any]]:
    """Codex JSON events as Claude trace events, so every check and grader reads both the same way.

    Codex has no Skill tool: it reads a skill's SKILL.md with a shell command, which becomes a
    Skill call. Its turns are the agent's messages and tool calls.
    """
    lines: list[dict[str, Any]] = []
    usage: dict[str, Any] = {}
    final, turns = "", 0

    def emit(*blocks: dict[str, Any], role: str = "assistant") -> None:
        lines.append({"type": role, "message": {"content": list(blocks)}})

    for event in events:
        if event.get("type") == "turn.completed":
            usage = event.get("usage") or usage
        if event.get("type") != "item.completed":
            continue
        item = event.get("item") or {}
        kind = item.get("type")
        if kind == "agent_message":
            final, turns = item.get("text") or "", turns + 1
            emit({"type": "text", "text": final})
        elif kind == "command_execution":
            turns += 1
            command = item.get("command") or ""
            for skill in SKILL_READ.findall(command) if f"/{plugin}/" in command else []:
                emit({"type": "tool_use", "name": "Skill", "input": {"skill": f"{plugin}:{skill}"}})
            emit({"type": "tool_use", "name": "Bash", "input": {"command": command}})
            output = (item.get("aggregated_output") or "")[-4000:]
            emit({"type": "tool_result", "content": output}, role="user")
        elif kind == "file_change":
            turns += 1
            for change in item.get("changes") or []:
                tool = "Write" if change.get("kind") == "add" else "Edit"
                emit({"type": "tool_use", "name": tool, "input": {"file_path": change.get("path")}})
        elif kind in ("mcp_tool_call", "web_search"):
            turns += 1
            emit(
                {
                    "type": "tool_use",
                    "name": kind,
                    "input": {k: v for k, v in item.items() if k != "type"},
                }
            )
    cached = usage.get("cached_input_tokens") or 0
    lines.append({
        "type": "result", "num_turns": turns, "duration_ms": round(seconds * 1000),
        "total_cost_usd": None, "result": final,
        "usage": {"input_tokens": (usage.get("input_tokens") or 0) - cached,
                  "cache_read_input_tokens": cached,
                  "output_tokens": usage.get("output_tokens") or 0},
    })  # fmt: skip
    return lines


# ---------------------------------------------------------------------------
# regrade


def regrade_command(args: argparse.Namespace) -> int:
    result = load(args.result)
    agent = result.get("evalRun", {}).get("agent", "claude")
    suite = args.suite or REPOSITORY / "evals"
    for case in result.get("cases", []):
        case_dir = suite / case["name"]
        if not (case_dir / "case.yaml").is_file():
            print(f"skipped {case['name']}: the case no longer exists")
            continue
        for arm, runs in case.get("arms", {}).items():
            for index, run in enumerate(runs):
                label = f"{case['name']}__{arm}__{index}"
                trace = traces_dir(args.result) / f"{label}.jsonl"
                patch = patches_dir(args.result) / f"{label}.patch"
                regrade_run(run, case_dir, trace, patch, arm, args.rejudge, agent)
        update_aggregates(case)
    update_overall(result)
    args.result.write_text(json.dumps(result, indent=2) + "\n")
    print(format_summary(result))
    return 0


def regrade_run(
    run: dict[str, Any],
    case_dir: Path,
    trace: Path,
    patch: Path,
    arm: str,
    rejudge: bool,
    agent: str = "claude",
) -> None:
    """Rerun the workspace and trace checks on a stored run; keep LLM verdicts unless rejudged."""
    if run.get("error") is not None:
        rescore(run)
        return
    definition = load_case(case_dir)
    if definition.get("context", {}).get("scaffold_script") and not patch.is_file():
        print(f"kept the grades of {trace.stem}: it has no stored patch")
        return
    stored = {grader["name"]: grader for grader in run.get("graders", [])}
    with regrade_workspace(case_dir, definition, patch) as (workspace, problem):
        fresh = {
            grader["name"]: grader
            for grader in case_graders(
                definition, workspace, trace, arm, judge=rejudge, agent=agent
            )
        }
        graders: list[dict[str, Any]] = []
        for spec in definition.get("graders", []):
            name = spec["name"]
            keep = spec["type"] in ("tool_used", "llm") and name in stored and name not in fresh
            if spec["type"] == "llm" and not rejudge and name in stored:
                keep = True
                if run.get("rubricHash") not in (None, rubric_hash(definition)):
                    print(f"{trace.stem}: rubric {name!r} changed; use --rejudge for a new verdict")
            if keep:
                graders.append(stored[name])
            elif name in fresh:
                graders.append(fresh[name])
        if problem:
            graders.append({"name": "workspace", "type": "check", "passed": False,
                            "scored": True, "explanation": problem})  # fmt: skip
        else:
            graders += evaluate_checks(load_checks(case_dir), workspace, case_dir, trace)
    judge = sum(grader.pop("costUsd", 0.0) for grader in graders)
    if rejudge:
        run["judgeCostUsd"] = round(judge, 6)
        if run.get("agentCostUsd") is not None:
            run["costUsd"] = round(run["agentCostUsd"] + judge, 6)
    run["graders"] = graders
    run["gradedWith"] = grading_hash(case_dir)
    if rejudge:
        run["rubricHash"] = rubric_hash(definition)
    rescore(run)


@contextmanager
def regrade_workspace(
    case_dir: Path, definition: dict[str, Any], patch: Path
) -> Generator[tuple[Path, str | None]]:
    """The case fixture with the stored final-workspace patch applied."""
    root = Path(tempfile.mkdtemp(prefix="plugin-eval-regrade-"))
    try:
        workspace = root / "cwd"
        workspace.mkdir()
        scaffold(case_dir, definition, workspace)
        problem = None
        if patch.is_file() and patch.stat().st_size:
            applied = subprocess.run(
                ["git", "apply", "--binary", "--whitespace=nowarn", str(patch.resolve())],
                cwd=workspace, capture_output=True, text=True, check=False,
            )  # fmt: skip
            if applied.returncode:
                problem = f"stored patch does not apply to the fixture: {applied.stderr[-500:]}"
        yield workspace, problem
    finally:
        remove_tree(root)


def scaffold(case_dir: Path, definition: dict[str, Any], workspace: Path) -> None:
    script = definition.get("context", {}).get("scaffold_script")
    if script:
        subprocess.run(
            ["bash", str(case_dir / script)], cwd=workspace, env=check_env(),
            capture_output=True, check=True,
        )  # fmt: skip


# ---------------------------------------------------------------------------
# cache


def tree_hash(tree: Path) -> str:
    digest = hashlib.sha256()
    for rel, content in sorted(delivered_files(tree).items()):
        digest.update(rel.encode() + b"\0" + content + b"\0")
    return digest.hexdigest()[:16]


def case_hash(suite: Path, name: str) -> str:
    """What the session sees: the case without its checks, hidden files, references, and graders."""
    case_dir = suite / name
    digest = hashlib.sha256()
    for path in sorted(case_dir.rglob("*")):
        rel = path.relative_to(case_dir).as_posix()
        if (
            not path.is_file()
            or rel == "checks.json"
            or rel.split("/")[0] in ("hidden", "reference")
        ):
            continue
        if rel == "case.yaml":
            content = json.dumps({k: v for k, v in load_case(case_dir).items() if k != "graders"},
                                 sort_keys=True).encode()  # fmt: skip
        else:
            content = path.read_bytes()
        digest.update(rel.encode() + b"\0" + content + b"\0")
    scripts = " ".join(p.read_text() for p in case_dir.glob("*.sh"))
    shared = [suite / "fixture.sh"]
    shared += [
        suite / "projects" / project for project in re.findall(r"projects/([\w.-]+)", scripts)
    ]
    for root in shared:
        for path in sorted([root] if root.is_file() else root.rglob("*")):
            if path.is_file():
                digest.update(
                    path.relative_to(suite).as_posix().encode() + b"\0" + path.read_bytes()
                )
    return digest.hexdigest()[:16]


def grading_hash(case_dir: Path) -> str:
    """What grades a run: checks.json, hidden files, and the case.yaml graders."""
    digest = hashlib.sha256()
    for path in sorted([case_dir / "checks.json", *(case_dir / "hidden").rglob("*")]):
        if path.is_file():
            digest.update(path.relative_to(case_dir).as_posix().encode() + path.read_bytes())
    digest.update(json.dumps(load_case(case_dir).get("graders", []), sort_keys=True).encode())
    return digest.hexdigest()[:16]


def rubric_hash(definition: dict[str, Any]) -> str:
    rubrics = [g.get("criteria") for g in definition.get("graders", []) if g["type"] == "llm"]
    return hashlib.sha256(json.dumps(rubrics).encode()).hexdigest()[:16]


def cache_key(
    tree: str, suite: Path, name: str, agent: str, harness: str = "on"
) -> tuple[str, dict[str, Any]]:
    meta = {
        "tree": tree, "case": name, "caseHash": case_hash(suite, name), "agent": agent,
        "model": agent_model(agent), "effort": agent_effort(agent), "client": client_version(agent),
        "harness": harness,
        # Claude sessions run with FORCE_PROMPT_CACHING_5M, which changes what a session costs.
        "promptCache": "5m" if agent == "claude" else None,
    }  # fmt: skip
    if agent == "antigravity":
        meta["judge"] = AGY_JUDGE
        meta["builder"] = hashlib.sha256(
            (REPOSITORY / "scripts/build_antigravity.py").read_bytes()
        ).hexdigest()
    return hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()[:24], meta


def cached_runs(key: str) -> list[Path]:
    runs = RESULT_CACHE / key / "runs"
    return sorted((p for p in runs.glob("*") if p.is_dir()), key=lambda p: int(p.name))


def store_in_cache(result: dict[str, Any], job: Job, plugin: Path) -> dict[str, list[Path]]:
    """Keep every with-plugin run under its cache key; return the new run folders per case."""
    tree = tree_hash(plugin)
    stored: dict[str, list[Path]] = {}
    for case in result.get("cases", []):
        case_dir = job.suite / case["name"]
        key, meta = cache_key(tree, job.suite, case["name"], job.agent, job.harness)
        folder = RESULT_CACHE / key
        (folder / "runs").mkdir(parents=True, exist_ok=True)
        (folder / "key.json").write_text(json.dumps(meta, indent=2) + "\n")
        for index, run in enumerate(case.get("arms", {}).get("with", [])):
            if "session limit" in (run.get("error") or ""):
                continue
            target = folder / "runs" / str(len(cached_runs(key)))
            target.mkdir()
            label = f"{case['name']}__with__{index}"
            for source, name in ((traces_dir(job.out) / f"{label}.jsonl", "trace.jsonl"),
                                 (patches_dir(job.out) / f"{label}.patch", "workspace.patch")):  # fmt: skip
                if source.is_file():
                    shutil.copy(source, target / name)
            record = {**run, "gradedWith": grading_hash(case_dir)}
            record["rubricHash"] = rubric_hash(load_case(case_dir))
            (target / "run.json").write_text(json.dumps(record, indent=2) + "\n")
            stored.setdefault(case["name"], []).append(target)
    return stored


def stored_traces() -> list[tuple[str, Path]]:
    """(case, trace) of every stored with-plugin run, in the cache and in results/."""
    found = []
    for key in RESULT_CACHE.glob("*/key.json"):
        case = load(key)["case"]
        found += [(case, trace) for trace in key.parent.glob("runs/*/trace.jsonl")]
    for trace in (REPOSITORY / "results").glob("**/*-traces/*__with__*.jsonl"):
        found.append((trace.name.split("__")[0], trace))
    return found


def median_session_cost(case: str, agent: str) -> float | None:
    costs = []
    for key in RESULT_CACHE.glob("*/key.json"):
        meta = load(key)
        if meta["case"] == case and meta["agent"] == agent:
            costs += [load(run)["costUsd"] for run in key.parent.glob("runs/*/run.json")]
    if not costs and agent == "claude":
        for path in (REPOSITORY / "results").glob("*.json"):
            try:
                result = load(path)
            except json.JSONDecodeError, UnicodeDecodeError:
                continue
            for item in result.get("cases", []) if isinstance(result, dict) else []:
                if item.get("name") == case:
                    costs += [run.get("costUsd") or 0 for run in runs_of(item)]
    costs = [cost for cost in costs if cost]
    return median(costs) if costs else None


# ---------------------------------------------------------------------------
# ab


@dataclass
class Side:
    name: str
    tree: Path
    keys: dict[str, str] = field(default_factory=dict)
    missing: dict[str, int] = field(default_factory=dict)


def ab_command(args: argparse.Namespace) -> int:
    suite = REPOSITORY / "evals"
    work = Path(tempfile.mkdtemp(prefix="plugin-eval-ab-"))
    try:
        base = extract_plugin(args.base, args.plugin, work / "base")
        candidate = work / "candidate"
        copy_runtime(REPOSITORY, candidate)
        changed = delivered_changes(base, candidate)
        if not changed:
            print(f"no delivered change between {args.base} and the working tree: nothing to run")
            return 0
        print("changed delivered text:\n  " + "\n  ".join(changed))
        cases, reason = select_cases(args.case, suite, base, candidate, changed)
        if args.agent != "claude":
            cases = [
                case for case in cases if "routing" not in load_case(suite / case).get("tags", [])
            ]
        if not cases:
            print("unmeasured: no case covers the changed files above")
            return 0
        sides = [Side("base", base), Side("candidate", candidate)]
        plan_sessions(sides, suite, cases, args)
        print_plan(sides, cases, reason, args)
        if not args.yes:
            print("add --yes to run these sessions")
            return 0
        if args.agent == "claude":
            args.max_cost_usd = group_budget(sides, args.max_cost_usd)
        reports: list[dict[str, Any]] = []
        for side in sides:
            fresh = run_missing(side, suite, args, work)
            reports.append(assemble(side, suite, cases, fresh, args))
        report = compare_results(reports[0], reports[1], power=True)
        print(format_report(report))
        return 0
    finally:
        remove_tree(work)


def delivered_files(tree: Path) -> dict[str, bytes]:
    """Every plugin file a session can see, except the suite and tests, with manifest versions dropped."""
    files = {}
    for path in tree.rglob("*"):
        rel = path.relative_to(tree).as_posix()
        parts = rel.split("/")
        if (not path.is_file() or parts[0] == "evals" or "tests" in parts
                or "__pycache__" in parts or parts[-1] in (".inject-writing", ".DS_Store")):  # fmt: skip
            continue
        content = path.read_bytes()
        if rel in MANIFESTS:
            manifest = json.loads(content)
            manifest.pop("version", None)
            content = json.dumps(manifest, sort_keys=True).encode()
        files[rel] = content
    return files


def rendered_hooks(tree: Path) -> dict[str, str]:
    """The context the hooks inject, with the harness on and off and the plugin root removed."""
    outputs = {}
    with tempfile.TemporaryDirectory(prefix="plugin-eval-hooks-") as scratch:
        folders = {"on": Path(scratch) / "on", "off": Path(scratch) / "off"}
        (folders["off"] / ".agents").mkdir(parents=True)
        (folders["off"] / ".agents/development-skills.conf").write_text("harness=off\n")
        folders["on"].mkdir()
        (Path(scratch) / "home").mkdir()
        env = {"PATH": os.environ["PATH"], "HOME": str(Path(scratch) / "home"), "TMPDIR": scratch}
        for label, hook, harness, fields in (
            ("session-start", "session-start", "on", {"source": "startup"}),
            ("session-start harness off", "session-start", "off", {"source": "startup"}),
            ("user-prompt", "user-prompt", "on", {"prompt": "fix the bug"}),
            ("user-prompt harness off", "user-prompt", "off", {"prompt": "fix the bug"}),
            ("subagent-start", "subagent-start", "on", {"agent_type": "general-purpose"}),
        ):
            script = tree / "hooks" / hook
            if not script.is_file():
                continue
            payload = {"session_id": "eval", "cwd": str(folders[harness]), **fields}
            output = subprocess.run(
                [str(script)], input=json.dumps(payload), cwd=folders[harness], env=env,
                capture_output=True, text=True, timeout=30, check=False,
            ).stdout  # fmt: skip
            # The plugin root and the scratch folder differ on every call.
            for root in (tree.resolve(), tree, Path(scratch).resolve(), Path(scratch)):
                output = output.replace(str(root), "")
            outputs[label] = output
    return outputs


def always_on_chars(tree: Path) -> int | None:
    """Characters of the session-start context, the text every session reads first."""
    output = rendered_hooks(tree).get("session-start")
    try:
        return len(json.loads(output or "{}")["hookSpecificOutput"]["additionalContext"])
    except TypeError, ValueError, KeyError:
        return None


def delivered_changes(base: Path, candidate: Path) -> list[str]:
    for tree in (base, candidate):
        (tree / ".inject-writing").touch()
    a, b = delivered_files(base), delivered_files(candidate)
    changed = sorted(rel for rel in a.keys() | b.keys() if a.get(rel) != b.get(rel))
    ra, rb = rendered_hooks(base), rendered_hooks(candidate)
    return changed + [f"rendered {name}" for name in sorted(ra.keys() | rb.keys())
                      if ra.get(name) != rb.get(name)]  # fmt: skip


def frontmatter(content: bytes | None) -> str | None:
    if content is None:
        return None
    match = re.match(r"---\n(.*?)\n---\n", content.decode(errors="replace"), re.DOTALL)
    return match.group(1) if match else ""


def is_always_on(rel: str, base: dict[str, bytes], candidate: dict[str, bytes]) -> bool:
    if rel.startswith("rendered ") or rel in ALWAYS_ON:
        return True
    if any(fnmatch.fnmatch(rel, pattern) for pattern in ALWAYS_ON_PATTERNS):
        return True
    if fnmatch.fnmatch(rel, "skills/*/SKILL.md"):
        return frontmatter(base.get(rel)) != frontmatter(candidate.get(rel))
    return False


def select_cases(
    named: list[str], suite: Path, base: Path, candidate: Path, changed: list[str]
) -> tuple[list[str], str]:
    existing = sorted(path.parent.name for path in suite.glob("*/case.yaml"))
    if named:
        return [name for name in named if name in existing], "cases named with --case"
    tags = {name: load_case(suite / name).get("tags", []) for name in existing}
    flow_files = [rel for rel in changed if any(fnmatch.fnmatch(rel, p) for p in FLOW_PATTERNS)]
    flow = [name for name in existing if flow_files and "flow" in tags[name]]
    flow_reason = (
        f"; flow files changed ({', '.join(flow_files)}): the flow cases run" if flow else ""
    )
    a, b = delivered_files(base), delivered_files(candidate)
    always = [rel for rel in changed if is_always_on(rel, a, b)]
    if always:
        guard = [name for name in existing if "guard" in tags[name] and "flow" not in tags[name]]
        if not guard:
            raise SystemExit("always-on text changed, but no case is tagged guard")
        cases = sorted({*guard, *flow})
        return (
            cases,
            f"always-on text changed ({', '.join(always)}): the guard set runs{flow_reason}",
        )
    readers = cases_reading(changed, stored_traces())
    cases = [name for name in existing if name in readers or name in flow]
    detail = "; ".join(f"{name} reads {', '.join(sorted(readers[name]))}" for name in cases
                       if name in readers)  # fmt: skip
    return cases, f"stored traces read the changed files: {detail or 'none'}{flow_reason}"


def cases_reading(changed: list[str], traces: list[tuple[str, Path]]) -> dict[str, set[str]]:
    """Cases whose stored traces read a changed file: a path in a tool call, or a skill or agent load."""
    readers: dict[str, set[str]] = {}
    for case, trace in traces:
        inputs, loaded = [], set()
        for block in assistant_blocks(trace):
            if block.get("type") != "tool_use":
                continue
            arguments = block.get("input") or {}
            inputs.append(json.dumps(arguments))
            if block.get("name") == "Skill":
                loaded.add(f"skills/{str(arguments.get('skill', '')).split(':')[-1]}/SKILL.md")
            if block.get("name") in ("Task", "Agent") and arguments.get("subagent_type"):
                loaded.add(f"agents/{str(arguments['subagent_type']).split(':')[-1]}.md")
        for rel in changed:
            if rel in loaded or any(f"/{rel}" in text for text in inputs):
                readers.setdefault(case, set()).add(rel)
    return readers


def plan_sessions(
    sides: list[Side], suite: Path, cases: list[str], args: argparse.Namespace
) -> None:
    for side in sides:
        tree = tree_hash(side.tree)
        for case in cases:
            key, _ = cache_key(tree, suite, case, args.agent, args.harness)
            side.keys[case] = key
            cached = len(cached_runs(key))
            side.missing[case] = args.runs if args.fresh else max(0, args.runs - cached)


def print_plan(sides: list[Side], cases: list[str], reason: str, args: argparse.Namespace) -> None:
    print(f"\n{reason}\n")
    if args.agent == "antigravity":
        total = sum(sum(side.missing.values()) for side in sides)
        print("Cases: " + ", ".join(cases))
        print(f"{total} sessions on agy. Sessions and rubric votes use your Antigravity account.")
        return
    total_sessions, total_cost = 0, 0.0
    for case in cases:
        missing = [side.missing[case] for side in sides]
        cost = median_session_cost(case, args.agent)
        estimate = (cost or DEFAULT_SESSION_USD) * sum(missing)
        total_sessions += sum(missing)
        total_cost += estimate
        source = "cached median" if cost else "no stored cost, default"
        print(f"  {case}: base {missing[0]}, candidate {missing[1]} sessions, "
              f"about {estimate:.2f} USD ({source})")  # fmt: skip
    print(f"\n{total_sessions} sessions on {args.agent}, about {total_cost:.2f} USD")
    if args.agent != "claude":
        print(f"{args.agent} uses the CLI login. The USD estimate covers only the Claude judge.")
    print(f"always-on characters: base {always_on_chars(sides[0].tree)}, "
          f"candidate {always_on_chars(sides[1].tree)}")  # fmt: skip


def group_budget(sides: list[Side], total: float) -> float:
    """One native run per distinct number of missing sessions on each side."""
    groups = sum(len(set(side.missing.values()) - {0}) for side in sides)
    return total / max(1, groups)


def run_missing(
    side: Side, suite: Path, args: argparse.Namespace, work: Path
) -> dict[str, list[Path]]:
    fresh: dict[str, list[Path]] = {}
    for count in sorted({n for n in side.missing.values() if n}):
        names = [case for case, n in side.missing.items() if n == count]
        print(f"\nrunning {side.name}: {count} runs of {', '.join(names)}")
        job = Job(
            plugin=args.plugin, source=side.tree, suite=suite, agent=args.agent,
            out=work / f"{side.name}-{count}.json", ref=args.base if side.name == "base" else None,
            cases=names, runs=count, harness=args.harness, concurrency=args.concurrency,
            max_cost=args.max_cost_usd,
        )  # fmt: skip
        _, _, stored = run_suite(job)
        for case, folders in stored.items():
            fresh.setdefault(case, []).extend(folders)
    return fresh


def assemble(
    side: Side,
    suite: Path,
    cases: list[str],
    fresh: dict[str, list[Path]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    """One result file per side from the cached runs, regraded where the checks changed."""
    out = args.out_dir / f"{side.name}.json"
    for folder in (traces_dir(out), patches_dir(out)):
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
    result_cases = []
    for case in cases:
        folders = fresh.get(case, []) if args.fresh else cached_runs(side.keys[case])[: args.runs]
        runs = []
        for index, folder in enumerate(folders):
            label = f"{case}__with__{index}"
            run = load(folder / "run.json")
            trace, patch = traces_dir(out) / f"{label}.jsonl", patches_dir(out) / f"{label}.patch"
            for source, target in (
                (folder / "trace.jsonl", trace),
                (folder / "workspace.patch", patch),
            ):
                if source.is_file():
                    shutil.copy(source, target)
            run["tracePath"], run["patchPath"] = str(trace), str(patch)
            if run.get("gradedWith") != grading_hash(suite / case):
                regrade_run(run, suite / case, trace, patch, "with", rejudge=False)
                (folder / "run.json").write_text(json.dumps(run, indent=2) + "\n")
            runs.append(run)
        result_cases.append({"name": case, "arms": {"with": runs}, "aggregates": {}})
        update_aggregates(result_cases[-1])
    result = {
        "cases": result_cases,
        "aggregates": {},
        "costUsd": sum(run.get("costUsd") or 0 for case in result_cases for run in runs_of(case)),
        "evalRun": {
            "plugin": args.plugin, "ref": args.base if side.name == "base" else None,
            "pluginDir": None if side.name == "base" else "working tree", "abBase": args.base,
            "agent": args.agent, "model": agent_model(args.agent), "effort": agent_effort(args.agent),
            "clientVersion": client_version(args.agent), "alwaysOnChars": always_on_chars(side.tree),
            "harness": args.harness, "fresh": args.fresh,
        },
    }  # fmt: skip
    update_overall(result)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"wrote {out}")
    return result


# ---------------------------------------------------------------------------
# compare


def compare_command(args: argparse.Namespace) -> int:
    names = args.cases.read_text().split() if args.cases else None
    report = compare_results(load(args.baseline), load(args.candidate), names, power=True)
    print(format_report(report))
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    return 0


def compare_results(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    names: list[str] | None = None,
    power: bool = False,
) -> dict[str, Any]:
    """Screen, per-check tests, cost and time ratios, and the verdict of the decision rule."""
    wanted = (lambda name: True) if names is None else (lambda name: name in names)
    left = {case["name"]: case for case in baseline.get("cases", []) if wanted(case["name"])}
    right = {case["name"]: case for case in candidate.get("cases", []) if wanted(case["name"])}
    rows = [
        case_row(name, runs_of(left[name]), runs_of(right[name])) for name in left if name in right
    ]
    usable = [row for row in rows if row["baseline"] and row["candidate"]]
    statistic, p = permutation_test(
        [(r["baseline"], r["candidate"]) for r in usable], score_statistic
    )
    confirming = bool(
        baseline.get("evalRun", {}).get("fresh") and candidate.get("evalRun", {}).get("fresh")
    )
    quality = direction(statistic, p) if usable else "inconclusive"
    checks = [(row["case"], name, test) for row in usable for name, test in row["checks"].items()]
    if confirming:
        moved = {test["status"] for _, _, test in checks}
        quality = "worse" if "worse" in moved else "better" if "better" in moved else quality
    known = all(None not in side for row in usable for side in row["costs"])
    metric = "agentCostUsd" if known else "tokens"
    cost = ratio_test(usable, "costs" if known else "tokens")
    chars = {side: result.get("evalRun", {}).get("alwaysOnChars")
             for side, result in (("baseline", baseline), ("candidate", candidate))}  # fmt: skip
    shorter = None if None in chars.values() else chars["candidate"] < chars["baseline"]
    runs = [len(row[side]) for row in usable for side in ("baseline", "candidate")]
    # Outside a confirm run, every moved check and every case that got much dearer is only a
    # suspicion: a few runs of one case cannot move the screen, so they ask for fresh runs.
    flagged = [
        {"case": case, "check": name, "direction": test["status"].split()[-1]}
        for case, name, test in checks
        if test["status"]
    ]
    for row in usable:
        row["cost"] = case_cost(*row["costs" if known else "tokens"])
        if row["cost"] and row["cost"]["flagged"]:
            flagged.append({"case": row["case"], "check": metric, "direction": "worse"})
    suspect = not confirming and any(item["direction"] == "worse" for item in flagged)
    return {
        "baseline": baseline.get("evalRun", {}),
        "candidate": candidate.get("evalRun", {}),
        "verdict": decide(quality, cost["level"] if cost else "same", shorter, suspect)
        if usable
        else "inconclusive",
        "quality": {"direction": quality, "statistic": round(statistic, 4), "p": round(p, 4)},
        "cost": {"metric": metric, **cost} if cost else None,
        "seconds": ratio_test(usable, "seconds"),
        "alwaysOnChars": chars,
        "confirming": confirming,
        "runsPerSide": int(median(runs)) if runs else 0,
        "screenPower": screen_power(usable, int(median(runs))) if power and runs else None,
        "flagged": [] if confirming else flagged,
        "cases": rows,
        "onlyInBaseline": sorted(set(left) - set(right)),
        "onlyInCandidate": sorted(set(right) - set(left)),
    }


def case_row(name: str, a: list[dict[str, Any]], b: list[dict[str, Any]]) -> dict[str, Any]:
    """Run errors and timeouts say nothing about the plugin, so they stay out of the statistics."""
    ok_a = [run for run in a if run.get("error") is None]
    ok_b = [run for run in b if run.get("error") is None]
    return {
        "case": name,
        "baseline": [run["score"] for run in ok_a],
        "candidate": [run["score"] for run in ok_b],
        "errors": [run["error"] for run in a + b if run.get("error") is not None],
        "costs": ([agent_cost(run) for run in ok_a], [agent_cost(run) for run in ok_b]),
        "tokens": ([tokens(run) for run in ok_a], [tokens(run) for run in ok_b]),
        "seconds": ([seconds(run) for run in ok_a], [seconds(run) for run in ok_b]),
        "words": (median_words(ok_a), median_words(ok_b)),
        "checks": check_tests(ok_a, ok_b),
    }


def case_cost(a: list[float | None], b: list[float | None]) -> dict[str, Any] | None:
    """The case's median cost ratio, flagged when its cheapest candidate run costs more than
    CASE_COST_FLAG times its dearest baseline run."""
    if not a or not b or None in a or None in b:
        return None
    left = [value for value in a if value is not None]
    right = [value for value in b if value is not None]
    ratio = median(right) / max(median(left), 1e-9)
    return {"ratio": round(ratio, 3), "flagged": min(right) > CASE_COST_FLAG * max(left)}


def median_words(runs: list[dict[str, Any]]) -> float | None:
    counts = [count for count in map(final_words, runs) if count is not None]
    return median(counts) if counts else None


def final_words(run: dict[str, Any]) -> int | None:
    """Words of the run's final message: stored, read from its trace, or from a grader's evidence."""
    if run.get("finalWords") is not None:
        return run["finalWords"]
    if run.get("tracePath"):
        trace = Path(run["tracePath"])
        trace = trace if trace.is_absolute() or trace.is_file() else REPOSITORY / trace
        if trace.is_file():
            return len(final_message(trace).split())
    for grader in run.get("graders", []):
        if isinstance(grader.get("evidence"), str):
            return len(grader["evidence"].split())
    return None


def agent_cost(run: dict[str, Any]) -> float | None:
    if "agentCostUsd" in run:
        return run["agentCostUsd"]
    if run.get("costUsd") is None:
        return None
    return run["costUsd"] - (run.get("judgeCostUsd") or 0.0)


def tokens(run: dict[str, Any]) -> float | None:
    if run.get("inputTokens") is None:
        return None
    return run["inputTokens"] + (run.get("outputTokens") or 0)


def seconds(run: dict[str, Any]) -> float | None:
    return run.get("seconds") or run.get("durationSeconds")


def check_tests(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    def passes(runs: list[dict[str, Any]], name: str) -> tuple[int, int]:
        results = [g["passed"] for run in runs for g in run.get("graders", []) if g["name"] == name]
        return sum(map(bool, results)), len(results)

    tests = {}
    names = {g["name"] for run in a + b for g in run.get("graders", [])}
    for name in sorted(names):
        (k1, n1), (k2, n2) = passes(a, name), passes(b, name)
        if not n1 or not n2:
            continue
        better, worse = fisher_greater(k1, n1, k2, n2), fisher_greater(n1 - k1, n1, n2 - k2, n2)
        status = None
        if min(better, worse) < ALPHA:
            status = "better" if better < worse else "worse"
        if min(better, worse) <= FLAG_P + 1e-12:
            status = (
                f"flagged {'better' if better < worse else 'worse'}" if status is None else status
            )
        tests[name] = {
            "baseline": f"{k1}/{n1}", "candidate": f"{k2}/{n2}",
            "pBetter": round(better, 4), "pWorse": round(worse, 4), "status": status,
        }  # fmt: skip
    return tests


def fisher_greater(k1: int, n1: int, k2: int, n2: int) -> float:
    """One-sided Fisher exact p: the chance that side 2 has k2 or more passes when both sides share one pass rate."""
    total, passes = n1 + n2, k1 + k2
    tail = sum(
        comb(passes, x) * comb(total - passes, n2 - x) for x in range(k2, min(passes, n2) + 1)
    )
    return tail / comb(total, n2)


Pairs = list[tuple[list[float], list[float]]]


def score_statistic(pairs: Pairs) -> float:
    return sum(mean(b) - mean(a) for a, b in pairs)


def median_log_ratio(pairs: Pairs) -> float:
    return mean([math.log(max(median(b), 1e-9) / max(median(a), 1e-9)) for a, b in pairs])


def log_difference(pairs: Pairs) -> float:
    """The test statistic for cost and time: a median of 3 runs moves too seldom under shuffling."""
    logs = [
        ([math.log(max(x, 1e-9)) for x in a], [math.log(max(x, 1e-9)) for x in b]) for a, b in pairs
    ]
    return mean([mean(b) - mean(a) for a, b in logs])


def permutation_test(
    pairs: Pairs,
    statistic: Callable[[Pairs], float],
    permutations: int = PERMUTATIONS,
    seed: float = SEED,
) -> tuple[float, float]:
    """Two-sided p-value of the statistic, shuffling runs between the sides inside each case."""
    if not pairs:
        return 0.0, 1.0
    observed = statistic(pairs)
    generator = random.Random(seed)
    hits = 0
    for _ in range(permutations):
        shuffled = []
        for a, b in pairs:
            pool = a + b
            generator.shuffle(pool)
            shuffled.append((pool[: len(a)], pool[len(a) :]))
        hits += abs(statistic(shuffled)) >= abs(observed) - 1e-12
    return observed, (hits + 1) / (permutations + 1)


def direction(statistic: float, p: float) -> str:
    if p >= ALPHA:
        return "same"
    return "better" if statistic > 0 else "worse"


def ratio_test(rows: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    """Geometric mean of the per-case median ratios, candidate over baseline, with its p-value."""
    pairs = [
        (list(a), list(b))
        for a, b in (row[key] for row in rows)
        if a and b and None not in a and None not in b
    ]
    if not pairs:
        return None
    _, p = permutation_test(pairs, log_difference)
    ratio = math.exp(median_log_ratio(pairs))
    level = "same"
    if p < ALPHA and ratio > COST_MARGIN:
        level = "higher"
    elif p < ALPHA and ratio < 1 / COST_MARGIN:
        level = "lower"
    return {
        "ratio": round(ratio, 3), "p": round(p, 4), "level": level,
        "baselineMedian": round(median([median(a) for a, _ in pairs]), 4),
        "candidateMedian": round(median([median(b) for _, b in pairs]), 4),
    }  # fmt: skip


def decide(quality: str, cost: str, shorter: bool | None, suspect: bool = False) -> str:
    """The verdict matrix: quality first, then cost, then the always-on length.

    A suspect comparison, with a check flagged worse or a case much dearer, can only be
    `worse` or `confirm first`: it never approves a change that fresh runs may reject.
    """
    verdict = matrix(quality, cost, shorter)
    return "confirm first" if suspect and verdict != "worse" else verdict


def matrix(quality: str, cost: str, shorter: bool | None) -> str:
    if quality == "worse":
        return "worse"
    if quality == "better":
        return "user decides" if cost == "higher" else "better"
    if cost == "lower":
        return "better"
    if cost == "higher":
        return "worse"
    if shorter is None:
        return "no gain unless the always-on text got shorter"
    return "better" if shorter else "no gain"


def screen_power(rows: list[dict[str, Any]], runs: int, trials: int = 200) -> float:
    """How often the screen catches a change that makes 30% of runs fail, on these baseline scores."""
    generator = random.Random(SEED)
    hits = 0
    for _ in range(trials):
        pairs = []
        for row in rows:
            scores = row["baseline"]
            a = [generator.choice(scores) for _ in range(runs)]
            b = [0.0 if generator.random() < 0.3 else generator.choice(scores) for _ in range(runs)]
            pairs.append((a, b))
        _, p = permutation_test(pairs, score_statistic, permutations=200, seed=generator.random())
        hits += p < ALPHA
    return hits / trials


def detectable(runs: int) -> str:
    calls = [k for k in range(runs) if fisher_greater(k, runs, runs, runs) < ALPHA]
    if not calls:
        return (f"With {runs} runs per side no single check can reach p < {ALPHA}: "
                f"flagged checks need {CONFIRM_RUNS} fresh runs per side.")  # fmt: skip
    return (f"With {runs} runs per side a single check reaches p < {ALPHA} only when it moves "
            f"between at most {max(calls)}/{runs} and {runs}/{runs} passing runs.")  # fmt: skip


def format_report(report: dict[str, Any]) -> str:
    base, cand = report["baseline"], report["candidate"]
    lines = [
        (
            f"baseline {base.get('ref') or base.get('pluginDir')}  candidate "
            f"{cand.get('ref') or cand.get('pluginDir')}  ({base.get('agent', 'claude')} "
            f"{base.get('model', MODEL)})"
        ),
        f"verdict: {report['verdict']}",
        (
            f"quality: {report['quality']['direction']} (permutation p={report['quality']['p']}, "
            f"summed score change {report['quality']['statistic']:+})"
        ),
    ]
    for label, test in (("cost", report["cost"]), ("seconds", report["seconds"])):
        if test:
            metric = f" [{test['metric']}, judge excluded]" if label == "cost" else ""
            lines.append(
                f"{label}{metric}: {test['level']}, ratio {test['ratio']} (p={test['p']}), "
                f"case medians {test['baselineMedian']} -> {test['candidateMedian']}"
            )
    chars = report["alwaysOnChars"]
    lines.append(f"always-on characters: {chars['baseline']} -> {chars['candidate']}")
    runs = report["runsPerSide"]
    if runs:
        lines.append(detectable(runs))
    if report["screenPower"] is not None:
        lines.append(
            f"The screen catches a change that makes 30% of the runs fail in about "
            f"{report['screenPower']:.0%} of comparisons of this size."
        )
    for row in report["cases"]:
        cost, words = row.get("cost"), row.get("words") or (None, None)
        lines.append(
            f"  {row['case']}: {row['baseline']} -> {row['candidate']}"
            + (f"  cost x{cost['ratio']}" if cost else "")
            + ("  <-- flagged dearer" if cost and cost["flagged"] else "")
            + (f"  final words {words[0]} -> {words[1]}" if None not in words else "")
            + (f"  errors {row['errors']}" if row["errors"] else "")
        )
        for name, test in row["checks"].items():
            if test["baseline"] != test["candidate"] or test["status"]:
                mark = f"  <-- {test['status']}" if test["status"] else ""
                lines.append(
                    f"      {name}: {test['baseline']} -> {test['candidate']} "
                    f"(p better {test['pBetter']}, p worse {test['pWorse']}){mark}"
                )
    lines += confirm_commands(report)
    for key in ("onlyInBaseline", "onlyInCandidate"):
        if report[key]:
            lines.append(f"{key}: {', '.join(report[key])}")
    return "\n".join(lines)


def confirm_commands(report: dict[str, Any]) -> list[str]:
    cases = sorted({item["case"] for item in report["flagged"]})
    if not cases:
        return []
    base, cand = report["baseline"], report["candidate"]
    plugin, agent = base.get("plugin", "development-skills"), base.get("agent", "claude")
    lines = [f"Confirm the flagged cases with {CONFIRM_RUNS} fresh runs per side:"]
    case_args = " ".join(f"--case {case}" for case in cases)
    if agent != "claude":
        case_args += " --allow-unpriced"
    if base.get("harness") == "off":
        case_args += " --harness off"
    if base.get("abBase"):
        lines.append(f"  uv run scripts/plugin_eval.py ab --plugin {plugin} --base {base['abBase']} "
                     f"--agent {agent} {case_args} --runs {CONFIRM_RUNS} --fresh --yes")  # fmt: skip
        return lines
    for label, side in (("base", base), ("candidate", cand)):
        source = (
            f"--ref {side['ref']}" if side.get("ref") else f"--plugin-dir {side.get('pluginDir')}"
        )
        lines.append(f"  uv run scripts/plugin_eval.py run --plugin {plugin} {source} --agent {agent} "
                     f"{case_args} --runs {CONFIRM_RUNS} --out results/confirm-{label}.json")  # fmt: skip
    lines.append(
        "  uv run scripts/plugin_eval.py compare results/confirm-base.json results/confirm-candidate.json"
    )
    return lines


def format_summary(result: dict[str, Any]) -> str:
    lines = [
        (
            f"overall {result['aggregates'].get('overallScore', 0):.3f}  "
            f"cost {result.get('costUsd') or 0:.2f} USD"
        )
    ]
    for case in result.get("cases", []):
        runs = runs_of(case)
        scores = " ".join(f"{run['score']:.2f}" for run in runs)
        failed = sorted(
            {g["name"] for run in runs for g in run.get("graders", []) if not g["passed"]}
        )
        errors = [run["error"] for run in runs if run.get("error")]
        costs = [cost for run in runs if (cost := agent_cost(run)) is not None]
        spent = f"{median(costs):.2f} USD" if costs else "-"
        lines.append(
            f"  {case['name']}: {scores}  median agent cost {spent}  "
            f"failed={failed or '-'}  errors={errors or '-'}"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# helpers


def runs_of(case: dict[str, Any]) -> list[dict[str, Any]]:
    return case.get("arms", {}).get("with", [])


def all_runs(result: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for case in result.get("cases", []):
        for runs in case.get("arms", {}).values():
            yield from runs


def traces_dir(out: Path) -> Path:
    return out.with_name(out.stem + "-traces")


def patches_dir(out: Path) -> Path:
    return out.with_name(out.stem + "-patches")


def load_case(case_dir: Path) -> dict[str, Any]:
    return yaml.safe_load((case_dir / "case.yaml").read_text()) or {}


def load_checks(case_dir: Path) -> dict[str, Any]:
    path = case_dir / "checks.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def agent_model(agent: str) -> str:
    return {"claude": MODEL, "codex": CODEX_MODEL, "antigravity": AGY_MODEL}[agent]


def agent_effort(agent: str) -> str:
    return CODEX_EFFORT if agent == "codex" else EFFORT


@cache
def client_version(agent: str) -> str:
    cli = "agy" if agent == "antigravity" else agent
    completed = subprocess.run([cli, "--version"], capture_output=True, text=True, check=False)
    words = completed.stdout.split()
    if not words:
        return "unknown"
    return words[0] if agent == "claude" else words[-1]


def resolve_sha(ref: str | None) -> str | None:
    if not ref:
        return None
    return subprocess.run(
        ["git", "rev-parse", ref], cwd=REPOSITORY, capture_output=True, text=True, check=True
    ).stdout.strip()


def unseal(path: Path) -> None:
    for folder in (path, path / "sealed"):
        if folder.exists():
            folder.chmod(stat.S_IRWXU)


def remove_tree(path: Path) -> None:
    def writable(function: Any, target: str, _: Any) -> None:
        Path(target).chmod(stat.S_IRWXU)
        function(target)

    if path.exists():
        for root, folders, _ in os.walk(path):
            for folder in folders:
                with suppress(OSError):
                    (Path(root) / folder).chmod(stat.S_IRWXU, follow_symlinks=False)
        shutil.rmtree(path, onexc=writable)


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


if __name__ == "__main__":
    sys.exit(main())
