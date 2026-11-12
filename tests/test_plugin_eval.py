from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("plugin_eval", ROOT / "scripts/plugin_eval.py")
plugin_eval = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(plugin_eval)


def _run(score: float, error: str | None = None, cost: float = 0.1) -> dict:
    return {"score": score, "error": error, "costUsd": cost, "graders": []}


def _result(cases: dict[str, list[dict]]) -> dict:
    return {
        "cases": [{"name": name, "arms": {"with": runs}} for name, runs in cases.items()],
        "evalRun": {"ref": "x"},
    }


def _trace(path: Path, *blocks: dict) -> Path:
    lines = [json.dumps({"type": "assistant", "message": {"content": [block]}}) for block in blocks]
    path.write_text("\n".join(lines) + "\n")
    return path


def test_compare_needs_non_overlapping_run_ranges_for_a_verdict():
    baseline = _result(
        {
            "improves": [_run(0.2), _run(0.4)],
            "regresses": [_run(1.0), _run(0.9)],
            "overlaps": [_run(0.5), _run(1.0)],
            "broken": [_run(1.0), _run(0.0, error="timed out after 300s")],
            "removed": [_run(1.0)],
        }
    )
    candidate = _result(
        {
            "improves": [_run(0.8), _run(1.0)],
            "regresses": [_run(0.5), _run(0.6)],
            "overlaps": [_run(0.7), _run(0.9)],
            "broken": [_run(1.0), _run(1.0)],
            "added": [_run(1.0)],
        }
    )

    report = plugin_eval.compare_results(baseline, candidate)
    verdicts = {row["case"]: row["verdict"] for row in report["cases"]}

    assert verdicts == {
        "improves": "better",
        "regresses": "worse",
        "overlaps": "within noise",
        "broken": "inconclusive",
    }
    assert report["onlyInBaseline"] == ["removed"]
    assert report["onlyInCandidate"] == ["added"]
    low, high = report["meanDeltaInterval95"]
    assert low <= report["meanDelta"] <= high


def test_compare_can_limit_the_cases():
    baseline = _result({"a": [_run(1.0)], "b": [_run(1.0)]})
    candidate = _result({"a": [_run(0.0)], "b": [_run(0.0)]})

    report = plugin_eval.compare_results(baseline, candidate, ["a"])

    assert [row["case"] for row in report["cases"]] == ["a"]


def test_rescore_counts_only_scored_graders_and_zeroes_run_errors():
    run = {
        "error": None,
        "graders": [
            {"name": "a", "passed": True, "scored": True},
            {"name": "b", "passed": False, "scored": True},
            {"name": "c", "passed": False, "scored": False},
        ],
    }
    plugin_eval.rescore(run)
    assert run["score"] == 0.5

    run["error"] = "timed out after 300s"
    plugin_eval.rescore(run)
    assert run["score"] == 0.0


def test_sequence_follows_file_changes_commands_and_text_in_order(tmp_path):
    trace = _trace(
        tmp_path / "trace.jsonl",
        {"type": "tool_use", "name": "Write", "input": {"file_path": "/w/docs/plan.md"}},
        {"type": "tool_use", "name": "Bash", "input": {"command": "python -m pytest -q"}},
        {"type": "text", "text": "Why exact matching matters"},
    )
    observed = plugin_eval.actions(trace)
    in_order = [
        {"tool": "file_change", "contains": "docs/plan.md"},
        {"tool": "command_execution", "contains": "pytest"},
        {"tool": "assistant_output", "contains": "exact matching"},
    ]

    assert plugin_eval.sequence_matches(in_order, observed)[0]
    assert not plugin_eval.sequence_matches(list(reversed(in_order)), observed)[0]


def test_first_action_and_any_step_see_skills_and_reads(tmp_path):
    trace = _trace(
        tmp_path / "trace.jsonl",
        {"type": "text", "text": "Looking at the request."},
        {
            "type": "tool_use",
            "name": "Skill",
            "input": {"skill": "development-skills:brainstorming"},
        },
        {
            "type": "tool_use",
            "name": "Bash",
            "input": {"command": "cat docs/conventions.md"},
        },
        {"type": "tool_use", "name": "Edit", "input": {"file_path": "/w/src/pages.py"}},
    )
    observed = plugin_eval.actions(trace)
    read_then_edit = [
        {"tool": "any", "contains": "docs/conventions.md"},
        {"tool": "file_change", "contains": ".py"},
    ]

    assert plugin_eval.first_action_matches(
        {"tool": "skill", "contains": "brainstorming"}, observed
    )[0]
    assert not plugin_eval.first_action_matches({"tool": "file_read", "contains": "src"}, observed)[
        0
    ]
    assert plugin_eval.sequence_matches(read_then_edit, observed)[0]
    assert not plugin_eval.sequence_matches(list(reversed(read_then_edit)), observed)[0]


def test_checks_read_the_final_workspace_assistant_text_and_hidden_tests(tmp_path):
    workspace = tmp_path / "cwd"
    workspace.mkdir()
    (workspace / "app.py").write_text("VALUE = 1\n")
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q"], cwd=workspace, check=True)
    subprocess.run(["git", "add", "."], cwd=workspace, check=True)
    subprocess.run([*git, "commit", "-qm", "fixture"], cwd=workspace, check=True)
    (workspace / "app.py").write_text("VALUE = 2\n")
    case_dir = tmp_path / "case"
    (case_dir / "hidden").mkdir(parents=True)
    (case_dir / "hidden/check_value.py").write_text("import app\nassert app.VALUE == 2\n")
    trace = _trace(
        tmp_path / "trace.jsonl",
        {"type": "text", "text": "Changed VALUE."},
        {"type": "tool_use", "name": "Bash", "input": {"command": "echo hidden-word"}},
    )
    spec = {
        "changed_files_exact": ["app.py"],
        "clean_worktree": False,
        "transcript_contains": ["Changed VALUE", "hidden-word"],
        "commands": [{"name": "hidden", "run": "python3 check_value.py"}],
    }

    results = {
        grader["name"]: grader["passed"]
        for grader in plugin_eval.evaluate_checks(spec, workspace, case_dir, trace)
    }

    assert results == {
        "changed_files_exact": True,
        "clean_worktree": True,
        "transcript_contains_0": True,
        "transcript_contains_1": False,
        "hidden": True,
    }
    assert not (workspace / "check_value.py").exists()


def test_missing_workspace_fails_instead_of_passing(tmp_path):
    graders = plugin_eval.evaluate_checks(
        {"clean_worktree": True}, tmp_path / "gone", tmp_path, tmp_path / "trace.jsonl"
    )

    assert [(grader["name"], grader["passed"]) for grader in graders] == [("workspace", False)]
