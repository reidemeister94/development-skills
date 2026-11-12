#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# dependencies = ["pyyaml>=6"]
# ///
"""Run the plugin's native eval suite at a git ref, add post-run checks, and compare two runs.

`run` extracts the repository at `--ref` (or copies `--plugin-dir`), replaces its `evals/`
with the working tree's suite so both sides run identical cases, and calls `claude plugin eval`.
Sessions get a temporary HOME, because the native sandbox refuses Bash while `~/.docker` holds
symbolic links, and the long-lived token stored in the Keychain item `claude-plugin-eval`.
After the run, each case's `checks.json` is evaluated on a copy of every final workspace.

`compare` reports, per case, both sides' run scores and a verdict. A case is better or worse only
when the two sides' run score ranges do not overlap; everything else is within noise.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

REPOSITORY = Path(__file__).resolve().parent.parent
MODEL = "claude-opus-5-5"
EFFORT = "medium"
KEYCHAIN_ITEM = "claude-plugin-eval"
CACHE = Path.home() / ".cache/development-skills-plugin-eval"
PLUGIN = "development-skills"
PACKAGES = ("pytest", "fastapi", "httpx", "pydantic", "pydantic-settings")
# /usr/bin/git is an xcrun wrapper that writes outside the sandbox; the real binary does not.
REAL_GIT = Path("/Library/Developer/CommandLineTools/usr/bin/git")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run the suite against one plugin version")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--ref", help="git ref whose plugin files are evaluated")
    source.add_argument("--plugin-dir", type=Path, help="plugin copy to evaluate as is")
    run.add_argument("--out", type=Path, required=True, help="merged result JSON to write")
    run.add_argument("--suite", type=Path, help="eval suite folder; default evals/")
    run.add_argument("--tag", action="append", default=[], help="native --tag filter")
    run.add_argument("--case", action="append", default=[], help="case name; repeatable")
    run.add_argument("--cases", type=Path, help="file listing case names, one per line")
    run.add_argument("--runs", type=int, help="runs per case; default is each case's runs")
    run.add_argument("--without-plugin", action="store_true", help="add the no-plugin arm")
    run.add_argument("--concurrency", type=int, default=4)
    run.add_argument("--max-cost-usd", type=float, default=100.0)

    compare = commands.add_parser("compare", help="compare two merged results")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument(
        "--cases", type=Path, help="file listing the case names to compare, one per line"
    )
    compare.add_argument("--out", type=Path, help="also write the comparison as JSON")

    args = parser.parse_args()
    if args.command == "run":
        if args.cases:
            args.case += args.cases.read_text().split()
        return run_suite(args)
    names = args.cases.read_text().split() if args.cases else None
    report = compare_results(load(args.baseline), load(args.candidate), names)
    print(format_report(report))
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    return 0


def run_suite(args: argparse.Namespace) -> int:
    suite = args.suite or REPOSITORY / "evals"
    if not suite.is_dir():
        raise SystemExit(f"no eval suite at {suite}")
    work = Path(tempfile.mkdtemp(prefix="plugin-eval-"))
    try:
        plugin = prepare_plugin(args, suite, work / "plugin")
        native = work / "native.json"
        env = session_env(work)
        command = [
            "claude", "plugin", "eval", str(plugin),
            "--model", MODEL, "--judge-model", MODEL,
            "--scaffold", "--trust-plugin", "--keep-temp", "--no-publish",
            "--allow-tools", "Bash", "Write", "Edit",
            "--ablation", "with-without" if args.without_plugin else "none",
            "--concurrency", str(args.concurrency),
            "--max-cost-usd", str(args.max_cost_usd),
            "--threshold", "0",
            "--json", str(native),
        ]  # fmt: skip
        for tag in args.tag:
            command += ["--tag", tag]
        if args.runs:
            command += ["--runs", str(args.runs)]
        completed = subprocess.run(command, env=env, cwd=work, check=False)
        if not native.is_file():
            raise SystemExit(f"claude plugin eval wrote no result (exit {completed.returncode})")
        result = load(native)
        if not result.get("cases"):
            raise SystemExit("claude plugin eval ran no case; check --case and --tag")
        traces = args.out.with_suffix("").with_name(args.out.stem + "-traces")
        apply_checks(result, plugin / "evals", traces)
        result["evalRun"] = {
            "plugin": PLUGIN,
            "ref": args.ref,
            "sha": resolve_sha(args.ref),
            "pluginDir": str(args.plugin_dir) if args.plugin_dir else None,
            "model": MODEL,
            "effort": EFFORT,
            "exitCode": completed.returncode,
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n")
        print(format_summary(result))
        limited = sum(
            "session limit" in (run.get("error") or "")
            for case in result["cases"]
            for runs in case.get("arms", {}).values()
            for run in runs
        )
        if limited:
            print(
                f"{limited} runs stopped on the account session limit; rerun those cases after the reset",
                file=sys.stderr,
            )
            return 2
        return 0
    finally:
        remove_tree(work)


def prepare_plugin(args: argparse.Namespace, suite: Path, target: Path) -> Path:
    if args.plugin_dir:
        shutil.copytree(args.plugin_dir, target, symlinks=True)
    else:
        archive = subprocess.run(
            ["git", "archive", args.ref], cwd=REPOSITORY, capture_output=True, check=True
        )
        target.mkdir(parents=True)
        subprocess.run(["tar", "-x", "-C", str(target)], input=archive.stdout, check=True)
    # A plugin loaded from a directory gets no forced output style, so the
    # session-start hook adds the writing contract on this marker.
    (target / ".inject-writing").touch()
    shutil.rmtree(target / "evals", ignore_errors=True)
    shutil.copytree(
        suite, target / "evals", ignore=shutil.ignore_patterns("results", "__pycache__")
    )
    if args.case:
        missing = [name for name in args.case if not (suite / name / "case.yaml").is_file()]
        if missing:
            raise SystemExit(f"unknown case: {', '.join(missing)}")
        for case in (target / "evals").glob("*/case.yaml"):
            if case.parent.name not in args.case:
                shutil.rmtree(case.parent)
    return target


def session_env(work: Path) -> dict[str, str]:
    token = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_ITEM, "-w"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()  # fmt: skip
    if not token:
        raise SystemExit(
            f"Keychain item {KEYCHAIN_ITEM!r} is missing. Run `claude setup-token`, then "
            f'`security add-generic-password -a "$USER" -s {KEYCHAIN_ITEM} -w` and paste it.'
        )
    home = work / "home"
    home.mkdir()
    return {
        **os.environ,
        "HOME": str(home),
        "CLAUDE_CODE_OAUTH_TOKEN": token,
        "CLAUDE_CODE_EFFORT_LEVEL": EFFORT,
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


def apply_checks(result: dict[str, Any], suite: Path, traces: Path) -> None:
    """Add checks.json results to every run, keep its trace, and remove the kept directory."""
    traces.mkdir(parents=True, exist_ok=True)
    for case in result.get("cases", []):
        spec_path = suite / case["name"] / "checks.json"
        spec = json.loads(spec_path.read_text()) if spec_path.is_file() else {}
        definition = yaml.safe_load((suite / case["name"] / "case.yaml").read_text())
        routing = "routing" in definition.get("tags", [])
        for arm, runs in case.get("arms", {}).items():
            for index, run in enumerate(runs):
                kept = Path(run["tracePath"]).parent.parent if run.get("tracePath") else None
                if kept:
                    unseal(kept)
                    trace = kept / "out/trace.jsonl"
                    if trace.is_file():
                        saved = traces / f"{case['name']}__{arm}__{index}.jsonl"
                        shutil.copy(trace, saved)
                        run["tracePath"] = str(saved)
                # A routing case stops after the first turns on purpose; its graders decide.
                if routing and "Reached maximum number of turns" in (run.get("error") or ""):
                    run["error"] = None
                if spec and run.get("error") is None and kept:
                    workspace = kept / "sealed/home/cwd"
                    run["graders"].extend(
                        evaluate_checks(
                            spec, workspace, suite / case["name"], Path(run["tracePath"])
                        )
                    )
                rescore(run)
                if kept:
                    remove_tree(kept)
        with_runs = case.get("arms", {}).get("with", [])
        if with_runs:
            case["aggregates"]["score"] = mean([run["score"] for run in with_runs])
    scores = [case["aggregates"]["score"] for case in result.get("cases", [])]
    if scores:
        result["aggregates"]["overallScore"] = mean(scores)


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
        hidden = case_dir / "hidden"
        if hidden.is_dir():
            shutil.copytree(hidden, copy, dirs_exist_ok=True)
        for command in spec.get("commands", []):
            completed = subprocess.run(
                command["run"], shell=True, cwd=copy, capture_output=True, text=True,
                timeout=command.get("timeout", 300), check=False,
                env={**os.environ, "PATH": f"{CACHE / 'venv/bin'}{os.pathsep}{os.environ['PATH']}"},
            )  # fmt: skip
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

    tracked = git("diff", "HEAD", "--name-only")
    untracked = git("ls-files", "--others", "--exclude-standard")
    return sorted({*tracked, *untracked})


FILE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob"}


def actions(trace: Path) -> list[tuple[str, str]]:
    """Ordered (kind, value) pairs: file_change paths, command_execution commands, assistant_output text."""
    found: list[tuple[str, str]] = []
    if not trace.is_file():
        return found
    for line in trace.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "assistant":
            continue
        for block in event.get("message", {}).get("content", []):
            if not isinstance(block, dict):
                continue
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
    texts: list[str] = []
    for line in trace.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "assistant":
            continue
        for block in event.get("message", {}).get("content", []):
            if isinstance(block, dict) and block.get("type") == "text":
                texts.append(block["text"])
    return "\n".join(texts)


def rescore(run: dict[str, Any]) -> None:
    scored = [grader for grader in run.get("graders", []) if grader.get("scored", True)]
    if run.get("error") is not None or not scored:
        run["score"] = 0.0
        return
    run["score"] = sum(grader["passed"] for grader in scored) / len(scored)


def compare_results(
    baseline: dict[str, Any], candidate: dict[str, Any], names: list[str] | None = None
) -> dict[str, Any]:
    wanted = (lambda name: True) if names is None else (lambda name: name in names)
    left = {case["name"]: case for case in baseline.get("cases", []) if wanted(case["name"])}
    right = {case["name"]: case for case in candidate.get("cases", []) if wanted(case["name"])}
    shared = [name for name in left if name in right]
    rows = []
    for name in shared:
        a, b = runs_of(left[name]), runs_of(right[name])
        a_scores, b_scores = [run["score"] for run in a], [run["score"] for run in b]
        errors = sum(run.get("error") is not None for run in a + b)
        if errors or not a_scores or not b_scores:
            verdict = "inconclusive"
        elif min(b_scores) > max(a_scores):
            verdict = "better"
        elif max(b_scores) < min(a_scores):
            verdict = "worse"
        else:
            verdict = "within noise"
        rows.append(
            {
                "case": name,
                "verdict": verdict,
                "baseline": a_scores,
                "candidate": b_scores,
                "delta": round(mean(b_scores) - mean(a_scores), 4)
                if a_scores and b_scores
                else None,
                "baselineCostUsd": round(sum(run.get("costUsd", 0) for run in a), 4),
                "candidateCostUsd": round(sum(run.get("costUsd", 0) for run in b), 4),
                "graders": grader_rates(a, b),
            }
        )
    deltas = [row["delta"] for row in rows if row["delta"] is not None]
    return {
        "baseline": baseline.get("evalRun", {}),
        "candidate": candidate.get("evalRun", {}),
        "cases": rows,
        "onlyInBaseline": sorted(set(left) - set(right)),
        "onlyInCandidate": sorted(set(right) - set(left)),
        "meanDelta": round(mean(deltas), 4) if deltas else None,
        "meanDeltaInterval95": bootstrap_interval(rows),
        "verdicts": {v: sum(row["verdict"] == v for row in rows) for v in VERDICTS},
        "costUsd": {
            "baseline": round(sum(row["baselineCostUsd"] for row in rows), 2),
            "candidate": round(sum(row["candidateCostUsd"] for row in rows), 2),
        },
    }


VERDICTS = ("better", "worse", "within noise", "inconclusive")


def runs_of(case: dict[str, Any]) -> list[dict[str, Any]]:
    return case.get("arms", {}).get("with", [])


def grader_rates(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> dict[str, list[str]]:
    def rates(runs: list[dict[str, Any]]) -> dict[str, str]:
        counts: dict[str, list[int]] = {}
        for run in runs:
            for grader in run.get("graders", []):
                passed, total = counts.setdefault(grader["name"], [0, 0])
                counts[grader["name"]] = [passed + bool(grader["passed"]), total + 1]
        return {name: f"{p}/{t}" for name, (p, t) in counts.items()}

    left, right = rates(a), rates(b)
    return {name: [left.get(name, "-"), right.get(name, "-")] for name in {*left, *right}}


def bootstrap_interval(rows: list[dict[str, Any]], samples: int = 2000) -> list[float] | None:
    """95% interval of the mean per-case delta, resampling cases and runs within each case."""
    usable = [row for row in rows if row["baseline"] and row["candidate"]]
    if not usable:
        return None
    generator = random.Random(0)
    means = []
    for _ in range(samples):
        picked = [generator.choice(usable) for _ in usable]
        deltas = [
            mean(generator.choices(row["candidate"], k=len(row["candidate"])))
            - mean(generator.choices(row["baseline"], k=len(row["baseline"])))
            for row in picked
        ]
        means.append(mean(deltas))
    means.sort()
    return [round(means[int(0.025 * samples)], 4), round(means[int(0.975 * samples) - 1], 4)]


def format_summary(result: dict[str, Any]) -> str:
    lines = [
        f"overall {result['aggregates'].get('overallScore', 0):.3f}  cost {result.get('costUsd', 0):.2f} USD"
    ]
    for case in result.get("cases", []):
        scores = [f"{run['score']:.2f}" for run in runs_of(case)]
        failed = sorted(
            {g["name"] for run in runs_of(case) for g in run.get("graders", []) if not g["passed"]}
        )
        errors = [run["error"] for run in runs_of(case) if run.get("error")]
        lines.append(
            f"  {case['name']}: {' '.join(scores)}  failed={failed or '-'}  errors={errors or '-'}"
        )
    return "\n".join(lines)


def format_report(report: dict[str, Any]) -> str:
    lines = [
        (
            f"baseline {report['baseline'].get('ref') or report['baseline'].get('pluginDir')}  "
            f"candidate {report['candidate'].get('ref') or report['candidate'].get('pluginDir')}"
        ),
        f"mean delta {report['meanDelta']}  95% interval {report['meanDeltaInterval95']}",
        f"verdicts {report['verdicts']}  cost {report['costUsd']}",
    ]
    for row in report["cases"]:
        marker = "" if row["verdict"] == "within noise" else f"  <-- {row['verdict']}"
        lines.append(f"  {row['case']}: {row['baseline']} -> {row['candidate']}{marker}")
        if row["verdict"] != "within noise":
            for name, (a, b) in sorted(row["graders"].items()):
                if a != b:
                    lines.append(f"      {name}: {a} -> {b}")
    for key in ("onlyInBaseline", "onlyInCandidate"):
        if report[key]:
            lines.append(f"{key}: {', '.join(report[key])}")
    return "\n".join(lines)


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
        os.chmod(target, stat.S_IRWXU)
        function(target)

    if path.exists():
        for root, folders, _ in os.walk(path):
            for folder in folders:
                try:
                    os.chmod(os.path.join(root, folder), stat.S_IRWXU)
                except OSError:
                    pass
        shutil.rmtree(path, onexc=writable)


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


if __name__ == "__main__":
    sys.exit(main())
