from __future__ import annotations

import copy
import importlib.util
import json
import random
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("plugin_eval", ROOT / "scripts/plugin_eval.py")
assert SPEC and SPEC.loader
plugin_eval = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = plugin_eval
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
            "input": {"command": "cat conventions/python/backend.md"},
        },
        {"type": "tool_use", "name": "Edit", "input": {"file_path": "/w/src/pages.py"}},
    )
    observed = plugin_eval.actions(trace)
    read_then_edit = [
        {"tool": "any", "contains": "conventions/python/"},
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


def test_skills_absent_matches_the_skill_name_with_or_without_plugin(tmp_path):
    workspace = tmp_path / "cwd"
    workspace.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=workspace, check=True)
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(
        [*git, "commit", "-q", "--allow-empty", "-m", "fixture"], cwd=workspace, check=True
    )
    trace = _trace(
        tmp_path / "trace.jsonl",
        {
            "type": "tool_use",
            "name": "Skill",
            "input": {"skill": "development-skills:brainstorming"},
        },
        {"type": "tool_use", "name": "Skill", "input": {"skill": "rethink"}},
    )
    spec = {"skills_absent": ["brainstorming", "align-docs", "rethink"]}

    results = {
        grader["name"]: grader["passed"]
        for grader in plugin_eval.evaluate_checks(spec, workspace, tmp_path, trace)
    }

    assert results == {
        "skills_absent_brainstorming": False,
        "skills_absent_align-docs": True,
        "skills_absent_rethink": False,
    }


def test_missing_workspace_fails_instead_of_passing(tmp_path):
    graders = plugin_eval.evaluate_checks(
        {"clean_worktree": True}, tmp_path / "gone", tmp_path, tmp_path / "trace.jsonl"
    )

    assert [(grader["name"], grader["passed"]) for grader in graders] == [("workspace", False)]


ITALIAN_REPLY = """Ho corretto il calcolo della pagina. Il problema era nella posizione finale.
La prima pagina contiene ora tutti i risultati richiesti e nessun elemento della pagina successiva.
Ho eseguito i test e ho verificato anche il caso in cui la lista è vuota.

```python
def page(items, size):
    return items[:size]
```
"""
ENGLISH_REPLY = """The last item on the first page was also the first item on the next page.
I fixed the end of the range and checked the result with an empty list and a full page.
All the tests passed.
"""


@pytest.mark.parametrize(
    ("message", "expected", "passed"),
    [
        (ITALIAN_REPLY, "it", True),
        (ITALIAN_REPLY, "en", False),
        (ENGLISH_REPLY, "en", True),
        (ENGLISH_REPLY, "it", False),
        ("```\nfor x in the list: pass\n```", "it", False),
    ],
)
def test_final_language_reads_the_prose_of_the_final_message(message, expected, passed):
    assert plugin_eval.language_matches(expected, message)[0] is passed


def test_final_language_check_reads_the_result_event(tmp_path):
    workspace = _git_workspace(tmp_path / "cwd", {"app.py": "VALUE = 1\n"})
    trace = tmp_path / "trace.jsonl"
    trace.write_text(
        json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "x"}]}})
        + "\n"
        + json.dumps({"type": "result", "result": ITALIAN_REPLY})
        + "\n"
    )

    graders = plugin_eval.evaluate_checks({"final_language": "it"}, workspace, tmp_path, trace)

    assert [(g["name"], g["passed"]) for g in graders] == [("final_language", True)]


def test_fisher_exact_matches_the_known_one_sided_values():
    assert plugin_eval.fisher_greater(0, 5, 5, 5) == pytest.approx(1 / 252)
    assert round(plugin_eval.fisher_greater(0, 5, 5, 5), 3) == 0.004
    assert round(plugin_eval.fisher_greater(3, 10, 5, 5), 3) == 0.019
    assert round(plugin_eval.fisher_greater(5, 10, 5, 5), 3) == 0.084
    assert plugin_eval.fisher_greater(0, 3, 3, 3) == pytest.approx(0.05)
    # The worse direction is the same test on failures.
    assert plugin_eval.fisher_greater(0, 5, 0, 5) == 1.0


def test_permutation_test_is_reproducible_and_shuffles_inside_each_case():
    same = [([1.0, 0.5, 1.0], [1.0, 1.0, 0.5])] * 4
    shifted = [([1.0, 1.0, 1.0, 1.0, 1.0], [0.0, 0.0, 0.5, 0.0, 0.5])] * 3

    _, p_same = plugin_eval.permutation_test(same, plugin_eval.score_statistic)
    statistic, p_shifted = plugin_eval.permutation_test(shifted, plugin_eval.score_statistic)

    assert p_same > 0.5
    assert statistic < 0 and p_shifted < 0.01
    assert plugin_eval.permutation_test(same, plugin_eval.score_statistic) == (0.0, p_same)
    # A case where every run scores the same cannot move the statistic under shuffling.
    constant = [([1.0, 1.0], [1.0, 1.0])]
    assert plugin_eval.permutation_test(constant, plugin_eval.score_statistic)[1] == 1.0


@pytest.mark.parametrize(
    ("quality", "cost", "shorter", "verdict"),
    [
        ("worse", "lower", True, "worse"),
        ("better", "same", None, "better"),
        ("better", "lower", None, "better"),
        ("better", "higher", None, "user decides"),
        ("same", "lower", False, "better"),
        ("same", "higher", True, "worse"),
        ("same", "same", True, "better"),
        ("same", "same", False, "no gain"),
        ("same", "same", None, "no gain unless the always-on text got shorter"),
    ],
)
def test_verdict_matrix(quality, cost, shorter, verdict):
    assert plugin_eval.decide(quality, cost, shorter) == verdict


@pytest.mark.parametrize(
    ("quality", "cost", "shorter", "verdict"),
    [
        ("same", "lower", False, "confirm first"),
        ("better", "same", None, "confirm first"),
        ("same", "same", False, "confirm first"),
        ("same", "higher", True, "worse"),
        ("worse", "lower", True, "worse"),
    ],
)
def test_a_suspect_comparison_is_never_approved(quality, cost, shorter, verdict):
    assert plugin_eval.decide(quality, cost, shorter, suspect=True) == verdict


def _graded(score: float, checks: dict[str, bool], cost: float = 0.3, seconds: float = 30) -> dict:
    graders = [{"name": name, "passed": passed} for name, passed in checks.items()]
    return {
        "score": score,
        "error": None,
        "agentCostUsd": cost,
        "seconds": seconds,
        "graders": graders,
    }


def test_compare_screens_quality_and_flags_the_moved_check():
    cases = [f"case-{index}" for index in range(6)]
    baseline = _result({name: [_graded(1.0, {"fix": True})] * 3 for name in cases})
    candidate = _result({name: [_graded(0.5, {"fix": False})] * 3 for name in cases})
    baseline["evalRun"].update(abBase="main", plugin="development-skills", alwaysOnChars=100)

    report = plugin_eval.compare_results(baseline, candidate)

    assert report["quality"]["direction"] == "worse"
    assert report["quality"]["p"] < 0.05
    assert report["verdict"] == "worse"
    fix = report["cases"][0]["checks"]["fix"]
    assert (fix["baseline"], fix["candidate"], round(fix["pWorse"], 2)) == ("3/3", "0/3", 0.05)
    assert {item["case"] for item in report["flagged"]} == set(cases)
    assert "--fresh" in plugin_eval.format_report(report)


def test_compare_measures_agent_cost_without_the_judge_and_drops_run_errors():
    cases = [f"case-{index}" for index in range(6)]
    cheap = [_graded(1.0, {}, cost=0.20, seconds=20)] * 3
    dear = [_graded(1.0, {}, cost=0.40, seconds=20)] * 3
    broken = {"score": 0.0, "error": "timed out after 900s", "graders": []}
    baseline = _result(dict.fromkeys(cases, cheap))
    candidate = _result({name: [*dear, broken] for name in cases})
    for run in cheap:
        run["judgeCostUsd"] = 5.0

    report = plugin_eval.compare_results(baseline, candidate)

    assert report["quality"]["direction"] == "same"
    assert (report["cost"]["level"], report["cost"]["ratio"]) == ("higher", 2.0)
    assert report["seconds"]["level"] == "same"
    assert report["verdict"] == "worse"
    assert report["cases"][0]["candidate"] == [1.0, 1.0, 1.0]
    assert report["cases"][0]["errors"] == ["timed out after 900s"]


def test_compare_uses_tokens_when_the_agent_cost_is_unknown():
    codex = {"score": 1.0, "error": None, "agentCostUsd": None, "inputTokens": 900,
             "outputTokens": 100, "graders": []}  # fmt: skip
    report = plugin_eval.compare_results(_result({"a": [codex]}), _result({"a": [codex]}))

    assert report["cost"]["metric"] == "tokens"
    assert report["cost"]["baselineMedian"] == 1000


def test_session_metrics_come_from_the_result_event(tmp_path):
    trace = tmp_path / "trace.jsonl"
    event = {
        "type": "result", "total_cost_usd": 0.22, "num_turns": 9, "duration_ms": 19165,
        "result": "Fixed the slice end.",
        "usage": {"input_tokens": 12, "cache_creation_input_tokens": 100,
                  "cache_read_input_tokens": 1000, "output_tokens": 50},
    }  # fmt: skip
    trace.write_text(json.dumps(event) + "\n")

    assert plugin_eval.session_metrics(trace) == {
        "agentCostUsd": 0.22, "inputTokens": 1112, "outputTokens": 50, "turns": 9, "seconds": 19.2,
        "finalWords": 4,
    }  # fmt: skip


def test_session_metrics_add_up_every_result_event(tmp_path):
    # The shape of quality-english-internals-user-copy__with__2 (2026-12-09): the session waited
    # for a background review, so it wrote a result event per stretch of work. Each event carries
    # the whole session's cost.
    first = {"type": "result", "total_cost_usd": 0.98, "num_turns": 20, "duration_ms": 93339,
             "result": "Aspetto la review.",
             "usage": {"input_tokens": 34, "cache_creation_input_tokens": 37464,
                       "cache_read_input_tokens": 509487, "output_tokens": 9872}}  # fmt: skip
    second = {"type": "result", "total_cost_usd": 0.98, "num_turns": 7, "duration_ms": 33764,
              "result": "La pagina è pronta.",
              "usage": {"input_tokens": 8, "cache_creation_input_tokens": 6002,
                        "cache_read_input_tokens": 194625, "output_tokens": 4046}}  # fmt: skip
    trace = tmp_path / "trace.jsonl"
    trace.write_text(json.dumps(first) + "\n" + json.dumps(second) + "\n")

    assert plugin_eval.session_metrics(trace) == {
        "agentCostUsd": 0.98, "inputTokens": 34 + 37464 + 509487 + 8 + 6002 + 194625,
        "outputTokens": 9872 + 4046, "turns": 27, "seconds": 127.1, "finalWords": 4,
    }  # fmt: skip


def test_codex_events_become_a_trace_the_checks_read(tmp_path):
    skill = "/h/.codex/plugins/cache/m/development-skills/1/skills/brainstorming/SKILL.md"
    events = [
        {"type": "item.completed", "item": {"type": "command_execution", "command": f"cat {skill}",
                                            "aggregated_output": "# Brainstorming"}},
        {"type": "item.completed", "item": {"type": "file_change",
                                            "changes": [{"path": "/w/app.py", "kind": "update"}]}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "Fatto."}},
        {"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 800,
                                             "output_tokens": 70}},
    ]  # fmt: skip
    trace = tmp_path / "trace.jsonl"
    lines = plugin_eval.codex_trace(events, "development-skills", 12.5)
    trace.write_text("".join(json.dumps(line) + "\n" for line in lines))

    assert [kind for kind, _ in plugin_eval.actions(trace)] == [
        "skill", "command_execution", "file_change", "assistant_output",
    ]  # fmt: skip
    assert plugin_eval.final_message(trace) == "Fatto."
    assert plugin_eval.session_metrics(trace) == {
        "agentCostUsd": None, "inputTokens": 1000, "outputTokens": 70, "turns": 3, "seconds": 12.5,
        "finalWords": 1,
    }  # fmt: skip
    spec = {"name": "skill", "type": "tool_used", "tool": "Skill", "min": 1,
            "input_match": r'"skill"\s*:\s*"(?:development\-skills:)?brainstorming"'}  # fmt: skip
    assert plugin_eval.tool_used(spec, trace)[0]


def _plugin(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    hook = root / "hooks/session-start"
    if hook.exists():
        hook.chmod(0o755)
    return root


PLUGIN = {
    ".claude-plugin/plugin.json": '{"name": "p", "version": "1.0.0"}',
    "hooks/session-start": '#!/bin/sh\nroot="$(cd "$(dirname "$0")/.." && pwd)"\n'
    'printf \'{"hookSpecificOutput":{"additionalContext":"see %s/shared/loop.md"}}\' "$root"\n',
    "skills/review/SKILL.md": "---\nname: review\ndescription: Use to review.\n---\n\nBody.\n",
    "skills/review/references/scale.md": "Severity scale.\n",
    "evals/case/case.yaml": "name: case\n",
}
REVIEW_BODY = "---\nname: review\ndescription: Use to review.\n---\n\nNew.\n"


def test_ab_sees_no_delivered_change_for_versions_evals_and_the_plugin_root(tmp_path):
    base = _plugin(tmp_path / "base", PLUGIN)
    candidate = _plugin(
        tmp_path / "candidate",
        {**PLUGIN, ".claude-plugin/plugin.json": '{"name": "p", "version": "1.0.1"}',
         "evals/case/case.yaml": "name: changed\n"},
    )  # fmt: skip

    assert plugin_eval.delivered_changes(base, candidate) == []
    assert plugin_eval.always_on_chars(base) == len("see /shared/loop.md")


@pytest.mark.parametrize(
    ("rel", "text", "always_on"),
    [
        (
            "skills/review/SKILL.md",
            "---\nname: review\ndescription: Use to judge.\n---\n\nBody.\n",
            True,
        ),
        ("skills/review/SKILL.md", REVIEW_BODY, False),
        ("skills/review/references/scale.md", "New scale.\n", False),
        ("hooks/session-start", PLUGIN["hooks/session-start"] + "# comment\n", True),
        ("scripts/antigravity_events.py", "Index.\n", True),
        ("skills/brainstorming/SKILL.md", "---\nname: brainstorming\n---\n", True),
    ],
)
def test_ab_classifies_always_on_changes(tmp_path, rel, text, always_on):
    base = _plugin(tmp_path / "base", PLUGIN)
    candidate = _plugin(tmp_path / "candidate", {**PLUGIN, rel: text})

    changed = plugin_eval.delivered_changes(base, candidate)
    files = plugin_eval.delivered_files(base), plugin_eval.delivered_files(candidate)

    assert rel in changed
    assert plugin_eval.is_always_on(rel, *files) is always_on


def _suite(root: Path, tags: dict[str, list[str]]) -> Path:
    for name, case_tags in tags.items():
        (root / name).mkdir(parents=True)
        (root / name / "case.yaml").write_text(json.dumps({"name": name, "tags": case_tags}))
    return root


def test_ab_runs_the_guard_set_on_always_on_changes(tmp_path):
    suite = _suite(tmp_path / "evals", {"guarded": ["guard", "workflow"], "other": ["workflow"]})
    base = _plugin(tmp_path / "base", PLUGIN)
    candidate = _plugin(tmp_path / "candidate", {**PLUGIN, "shared/writing.md": "Write plainly.\n"})
    changed = plugin_eval.delivered_changes(base, candidate)

    cases, _ = plugin_eval.select_cases([], suite, base, candidate, changed)

    assert cases == ["guarded"]


def test_ab_runs_only_the_cases_whose_traces_read_a_changed_file(tmp_path, monkeypatch):
    suite = _suite(tmp_path / "evals", {"reviews": ["workflow"], "fixes": ["workflow"]})
    reads = _trace(
        tmp_path / "reviews__with__0.jsonl",
        {"type": "tool_use", "name": "Bash",
         "input": {"command": "cat /tmp/x/plugin/skills/review/references/scale.md"}},
    )  # fmt: skip
    loads = _trace(
        tmp_path / "fixes__with__0.jsonl",
        {"type": "tool_use", "name": "Skill", "input": {"skill": "development-skills:review"}},
    )
    monkeypatch.setattr(
        plugin_eval, "stored_traces", lambda: [("reviews", reads), ("fixes", loads)]
    )
    base = _plugin(tmp_path / "base", PLUGIN)

    def select(name: str, rel: str, text: str) -> list[str]:
        candidate = _plugin(tmp_path / name, {**PLUGIN, rel: text})
        changed = plugin_eval.delivered_changes(base, candidate)
        return plugin_eval.select_cases([], suite, base, candidate, changed)[0]

    assert select("a", "skills/review/references/scale.md", "New scale.\n") == ["reviews"]
    assert select("b", "skills/review/SKILL.md", REVIEW_BODY) == ["fixes"]
    assert select("c", "skills/other/notes.md", "Unread.\n") == []


def test_case_hash_ignores_what_only_grades_the_run(tmp_path):
    suite = tmp_path / "evals"
    (suite / "case/hidden").mkdir(parents=True)
    (suite / "fixture.sh").write_text("#!/bin/sh\n")
    (suite / "case/case.yaml").write_text(
        "name: case\nexecution:\n  prompt: Fix it.\ngraders:\n- name: g\n  type: llm\n"
    )
    first = plugin_eval.case_hash(suite, "case")
    (suite / "case/checks.json").write_text('{"clean_worktree": true}')
    (suite / "case/hidden/test_x.py").write_text("assert True\n")
    (suite / "case/case.yaml").write_text(
        "name: case\nexecution:\n  prompt: Fix it.\ngraders:\n- name: other\n  type: llm\n"
    )
    assert plugin_eval.case_hash(suite, "case") == first
    (suite / "case/case.yaml").write_text("name: case\nexecution:\n  prompt: Fix it now.\n")
    assert plugin_eval.case_hash(suite, "case") != first


def _git_workspace(path: Path, files: dict[str, str]) -> Path:
    path.mkdir(parents=True)
    for rel, text in files.items():
        (path / rel).write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=eval@example.local", "-c", "user.name=Eval", "commit", "-qm", "f"],
        cwd=path, check=True,
    )  # fmt: skip
    return path


def _tiny_case(suite: Path) -> Path:
    case = suite / "tiny"
    (case / "fixture").mkdir(parents=True)
    (case / "fixture/app.py").write_text("VALUE = 1\n")
    (suite / "fixture.sh").write_text(
        '#!/usr/bin/env bash\nset -euo pipefail\ncp -R "$1/fixture/." .\ngit init -q\ngit add -A\n'
        "git -c user.email=eval@example.local -c user.name=Eval commit -qm fixture\n"
    )
    (suite / "fixture.sh").chmod(0o755)
    (case / "scaffold.sh").write_text(
        '#!/usr/bin/env bash\nexec "$(dirname "${BASH_SOURCE[0]}")/../fixture.sh" '
        '"$(dirname "${BASH_SOURCE[0]}")"\n'
    )
    (case / "case.yaml").write_text(
        "name: tiny\ncontext:\n  scaffold_script: scaffold.sh\ngraders:\n"
        "- name: says-fixed\n  type: llm\n  criteria: PASS if it says fixed.\n"
        "- name: notes-written\n  type: regex\n  pattern: done\n  match: contains\n"
        "  target:\n    source: file\n    path: NOTES.md\n"
    )
    (case / "checks.json").write_text(
        json.dumps({
            "changed_files_exact": ["NOTES.md", "app.py"],
            "final_language": "it",
            "commands": [{"name": "value-is-two", "run": "grep -q 'VALUE = 2' app.py"}],
        })
    )  # fmt: skip
    return case


def test_patch_keeps_untracked_files_and_regrade_reruns_the_checks(tmp_path):
    suite = tmp_path / "evals"
    case = _tiny_case(suite)
    workspace = tmp_path / "session"
    workspace.mkdir()
    subprocess.run(["bash", str(case / "scaffold.sh")], cwd=workspace, check=True)
    (workspace / "app.py").write_text("VALUE = 2\n")
    (workspace / "NOTES.md").write_text("done\n")
    # An agent commit on top of the fixture stays in the patch.
    subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=A", "commit", "-qam", "agent"],
                   cwd=workspace, check=True)  # fmt: skip
    out = tmp_path / "results/run.json"
    run = {"score": 0.0, "error": None, "graders": [
        {"name": "says-fixed", "passed": True, "scored": True, "explanation": "judge votes: PASS"},
        {"name": "value-is-two", "type": "check", "passed": False, "scored": True},
    ]}  # fmt: skip
    plugin_eval.save_patch(workspace, plugin_eval.patches_dir(out) / "tiny__with__0.patch", run)
    patch = (plugin_eval.patches_dir(out) / "tiny__with__0.patch").read_text()
    assert "NOTES.md" in patch and "VALUE = 2" in patch
    trace = plugin_eval.traces_dir(out) / "tiny__with__0.jsonl"
    trace.parent.mkdir(parents=True)
    trace.write_text(json.dumps({"type": "result", "result": ITALIAN_REPLY}) + "\n")
    out.write_text(json.dumps({"cases": [{"name": "tiny", "arms": {"with": [run]}}],
                               "evalRun": {"plugin": "p"}}))  # fmt: skip

    def regrade() -> dict[str, bool]:
        plugin_eval.regrade_command(Namespace(result=out, suite=suite, rejudge=False))
        stored = plugin_eval.load(out)["cases"][0]["arms"]["with"][0]
        return {grader["name"]: grader["passed"] for grader in stored["graders"]} | {
            "score": stored["score"]
        }

    assert regrade() == {
        "says-fixed": True, "notes-written": True, "changed_files_exact": True,
        "final_language": True, "value-is-two": True, "score": 1.0,
    }  # fmt: skip
    (case / "checks.json").write_text(
        json.dumps({"commands": [{"name": "value-is-three", "run": "grep -q 'VALUE = 3' app.py"}]})
    )
    assert regrade() == {"says-fixed": True, "notes-written": True, "value-is-three": False,
                         "score": 2 / 3}  # fmt: skip


def test_a_grader_skipped_at_the_cost_ceiling_makes_the_run_an_error() -> None:
    run = {
        "error": None,
        "graders": [
            {"name": "a", "passed": True, "explanation": "Skill called 1x"},
            {"name": "b", "passed": False, "explanation": "skipped: cost ceiling"},
        ],
    }
    plugin_eval.rescore(run)
    assert run["error"] == "1 graders skipped: cost ceiling"
    assert run["score"] == 0.0


CHECKS = ("first_action", "clean_worktree", "final_language", "says-the-cause")


def _guard_suite() -> dict:
    """A guard set like the stored one: 14 cases, 3 runs, some noisy checks, varied costs."""
    generator = random.Random(7)
    cases = {}
    for index in range(14):
        base_cost = 0.15 + 0.05 * index
        runs = []
        for run in range(3):
            checks = dict.fromkeys(CHECKS, True)
            if index % 4 == 1 and run == 0:
                checks["says-the-cause"] = False
            cost = round(base_cost * generator.uniform(0.85, 1.15), 4)
            runs.append(_graded(sum(checks.values()) / len(checks), checks, cost=cost))
        cases[f"case-{index:02}"] = runs
    result = _result(cases)
    result["evalRun"].update(abBase="main", plugin="development-skills", alwaysOnChars=7813)
    return result


def _candidate(baseline: dict, lost_case: str | None = None, lost_runs: int = 0,
               cost: float = 1.0, dearer_case: str | None = None) -> dict:  # fmt: skip
    candidate = copy.deepcopy(baseline)
    for case in candidate["cases"]:
        for index, run in enumerate(case["arms"]["with"]):
            run["agentCostUsd"] = round(run["agentCostUsd"] * cost, 4)
            if case["name"] == dearer_case:
                run["agentCostUsd"] *= 2
            if case["name"] == lost_case and index < lost_runs:
                for grader in run["graders"]:
                    if grader["name"] in ("first_action", "clean_worktree"):
                        grader["passed"] = False
            run["score"] = sum(g["passed"] for g in run["graders"]) / len(run["graders"])
    return candidate


@pytest.mark.parametrize(
    ("lost_runs", "cost"),
    [(3, 0.85), (3, 1.0), (2, 1.0), (2, 0.85)],
)
def test_a_behavior_lost_in_one_case_asks_for_confirmation(lost_runs, cost):
    baseline = _guard_suite()
    candidate = _candidate(baseline, "case-05", lost_runs, cost)

    report = plugin_eval.compare_results(baseline, candidate)

    # One case out of 14 cannot move the screen, and 15% cheaper sessions alone would approve.
    assert report["quality"]["direction"] == "same"
    if cost < 1:
        assert report["cost"]["level"] == "lower"
    assert report["verdict"] == "confirm first"
    assert {item["case"] for item in report["flagged"]} == {"case-05"}
    text = plugin_eval.format_report(report)
    assert "--case case-05 --runs 5 --fresh --yes" in text


def test_identical_runs_give_no_gain():
    baseline = _guard_suite()

    report = plugin_eval.compare_results(baseline, copy.deepcopy(baseline))

    assert report["verdict"] == "no gain"
    assert report["flagged"] == []


def test_a_case_that_doubles_its_cost_asks_for_confirmation():
    baseline = _guard_suite()
    candidate = _candidate(baseline, dearer_case="case-09")

    report = plugin_eval.compare_results(baseline, candidate)

    row = next(row for row in report["cases"] if row["case"] == "case-09")
    assert row["cost"]["flagged"] and row["cost"]["ratio"] == pytest.approx(2.0, rel=0.01)
    assert report["cost"]["level"] == "same"
    assert report["verdict"] == "confirm first"
    assert "cost x2.0" in plugin_eval.format_report(report)


def test_a_confirm_run_decides_on_the_checks_alone():
    baseline = _guard_suite()
    candidate = _candidate(baseline, dearer_case="case-09")
    for side in (baseline, candidate):
        side["evalRun"]["fresh"] = True

    report = plugin_eval.compare_results(baseline, candidate)

    assert report["verdict"] == "no gain"


def test_compare_reports_the_median_final_message_words():
    def run(words: int) -> dict:
        return {**_graded(1.0, {}), "finalWords": words}

    report = plugin_eval.compare_results(
        _result({"a": [run(100), run(120), run(300)]}), _result({"a": [run(80), run(90), run(95)]})
    )

    assert report["cases"][0]["words"] == (120, 90)
    assert "final words 120 -> 90" in plugin_eval.format_report(report)


def test_native_budget_includes_rubrics_and_all_groups(tmp_path, monkeypatch):
    cases = tmp_path / "evals"
    _tiny_case(cases)
    side = plugin_eval.Side("base", tmp_path, missing={"a": 2, "b": 1})
    other = plugin_eval.Side("candidate", tmp_path, missing={"a": 1, "b": 1})
    budget = plugin_eval.group_budget([side, other], 9)
    assert budget == 3
    job = plugin_eval.Job(
        "development-skills", tmp_path, cases, tmp_path / "out.json", max_cost=budget
    )

    def run(command, **_kwargs):
        assert command[command.index("--max-cost-usd") + 1] == "3.0"
        definition = plugin_eval.load_case(next(cases.glob("*/case.yaml")).parent)
        assert any(g["type"] == "llm" for g in definition["graders"])
        (tmp_path / "native.json").write_text(json.dumps(_result({"tiny": [_run(1)]})))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(plugin_eval, "session_env", lambda _: {})
    monkeypatch.setattr(plugin_eval, "llm_grader", lambda *_: pytest.fail("outside budget"))
    assert plugin_eval.run_claude(job, tmp_path, tmp_path)[1] == 0


def test_harness_off_turns_the_harness_off_in_every_case_and_enters_the_cache_key(
    tmp_path, monkeypatch
):
    suite = tmp_path / "evals"
    _tiny_case(suite)
    (suite / "routing").mkdir()
    (suite / "routing/case.yaml").write_text("name: routing\ngraders: []\n")
    source = _plugin(tmp_path / "source", {".claude-plugin/plugin.json": '{"name": "p"}'})
    job = plugin_eval.Job(plugin="p", source=source, suite=suite, out=tmp_path / "out.json",
                          harness="off")  # fmt: skip

    plugin = plugin_eval.prepare_plugin(job, tmp_path / "copy")

    tiny = plugin / "evals/tiny"
    workspace = tmp_path / "cwd"
    workspace.mkdir()
    plugin_eval.scaffold(tiny, plugin_eval.load_case(tiny), workspace)
    assert (workspace / ".agents/development-skills.conf").read_text() == "harness=off\n"
    assert (workspace / "app.py").is_file()
    # The setting is part of the fixture commit, so the workspace checks see no change.
    assert plugin_eval.changed_files(workspace) == []
    bare = tmp_path / "bare"
    bare.mkdir()
    routing = plugin / "evals/routing"
    plugin_eval.scaffold(routing, plugin_eval.load_case(routing), bare)
    assert (bare / ".agents/development-skills.conf").is_file()
    # The suite itself stays as it is.
    assert "harness-off" not in (suite / "tiny/case.yaml").read_text()

    monkeypatch.setattr(plugin_eval, "client_version", lambda agent: "1.0")
    on, _ = plugin_eval.cache_key("tree", suite, "tiny", "claude", "on")
    off, meta = plugin_eval.cache_key("tree", suite, "tiny", "claude", "off")
    assert on != off and meta["harness"] == "off" and meta["promptCache"] == "5m"


def test_session_env_forces_the_five_minute_prompt_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_eval, "python_bin", lambda: tmp_path)
    monkeypatch.setattr(
        plugin_eval.subprocess, "run", lambda *a, **k: Namespace(stdout="token\n", returncode=0)
    )

    env = plugin_eval.session_env(tmp_path / "home")

    assert env["FORCE_PROMPT_CACHING_5M"] == "1"


def test_flow_cases_run_only_when_their_steps_change_and_never_in_the_guard_set(
    tmp_path, monkeypatch
):
    suite = _suite(
        tmp_path / "evals",
        {"guarded": ["guard", "workflow"], "flowy": ["flow", "guard", "workflow"],
         "other": ["workflow"]},
    )  # fmt: skip
    monkeypatch.setattr(plugin_eval, "stored_traces", list)
    base = _plugin(tmp_path / "base", PLUGIN)

    def select(name: str, files: dict[str, str]) -> list[str]:
        candidate = _plugin(tmp_path / name, {**PLUGIN, **files})
        changed = plugin_eval.delivered_changes(base, candidate)
        return plugin_eval.select_cases([], suite, base, candidate, changed)[0]

    assert select("a", {"shared/writing.md": "Write plainly.\n"}) == ["guarded"]
    assert select("b", {"skills/staff-review/references/scale.md": "Scale.\n"}) == ["flowy"]
    assert select("c", {"agents/staff-reviewer.md": "Review.\n"}) == ["flowy"]
    assert select(
        "d", {"agents/staff-reviewer.md": "Review.\n", "shared/writing.md": "Plainly.\n"}
    ) == ["flowy", "guarded"]
    assert select("e", {"skills/other/notes.md": "Unread.\n"}) == []


def test_antigravity_events_use_the_same_graders(tmp_path):
    skill = "/w/.agents/plugins/test/skills/review/SKILL.md"
    events = [
        {"step_update": {"state": "ACTIVE", "step_type": "agent_response", "text_delta": "Le"}},
        {"step_update": {"state": "DONE", "step_type": "agent_response", "text_delta": "ggo."}},
        {"step_update": {"state": "ACTIVE", "step_type": "tool", "tool_name": "read_file"}},
        {
            "step_update": {
                "state": "DONE",
                "step_type": "tool",
                "tool_info": {"name": "read_file", "parameters": {"Path": skill}},
            }
        },
        {
            "step_update": {
                "state": "DONE",
                "step_type": "tool",
                "tool_info": {"name": "edit_file", "parameters": {"Path": "/w/app.py"}},
            }
        },
        {
            "event": "result",
            "result": {
                "status": "SUCCESS",
                "response": "Fatto.",
                "usage": {"input_tokens": 100, "cache_read_tokens": 80, "output_tokens": 8},
            },
        },
    ]
    trace = tmp_path / "trace.jsonl"
    lines = plugin_eval.antigravity_trace(events, "test", 4.5)
    trace.write_text("".join(json.dumps(line) + "\n" for line in lines))
    assert [kind for kind, _ in plugin_eval.actions(trace)] == [
        "assistant_output",
        "skill",
        "file_read",
        "file_change",
        "assistant_output",
    ]
    assert plugin_eval.actions(trace)[0][1] == "Leggo."
    assert plugin_eval.final_message(trace) == "Fatto."
    assert plugin_eval.session_metrics(trace)["inputTokens"] == 100


def test_antigravity_without_plugin_excludes_it_only_in_fixture(tmp_path, monkeypatch):
    cwd = tmp_path / "home/cwd"
    cwd.mkdir(parents=True)
    monkeypatch.setattr(plugin_eval, "installed_plugins", lambda: ["test", "another"])
    monkeypatch.setattr(plugin_eval, "python_bin", lambda: tmp_path)
    monkeypatch.setattr(plugin_eval, "tool_bin", lambda: tmp_path)
    manifest = cwd / ".agents/plugins.json"

    def run(command, **kwargs):
        assert json.loads(manifest.read_text()) == {"exclude": ["test", "another"]}
        assert command[0] == "agy" and "--sandbox" in command
        assert (
            json.loads(command[command.index("--settings") + 1])["toolPermission"]
            == "proceed-in-sandbox"
        )
        return subprocess.CompletedProcess(
            command, 0, '{"event":"result","result":{"status":"ERROR","error":"failed"}}'
        )

    monkeypatch.setattr(subprocess, "run", run)
    _, error = plugin_eval.antigravity_session(
        "test", None, {"execution": {"prompt": "go"}}, tmp_path
    )
    assert error == "failed"
    assert not manifest.exists()


def test_antigravity_judge_needs_no_claude_login(monkeypatch):
    monkeypatch.setattr(plugin_eval, "installed_plugins", lambda: ["development-skills"])

    def run(command, **kwargs):
        assert command[0] == "agy"
        assert json.loads(command[command.index("--settings") + 1])["toolPermission"] == "strict"
        return subprocess.CompletedProcess(command, 0, '{"status":"SUCCESS","response":"PASS"}')

    monkeypatch.setattr(subprocess, "run", run)
    spec = {"name": "review", "type": "llm", "criteria": "Answer yes"}
    assert plugin_eval.llm_grader(spec, "yes", "antigravity")["passed"]


def test_antigravity_trial_loads_the_requested_copy_and_hides_eval_files(tmp_path, monkeypatch):
    cwd = tmp_path / "home/cwd"
    cwd.mkdir(parents=True)
    source = ROOT
    plugin = cwd / ".agents/plugins/development-skills"
    monkeypatch.setattr(
        plugin_eval, "installed_plugins", lambda: ["development-skills", "other-plugin"]
    )
    monkeypatch.setattr(plugin_eval, "python_bin", lambda: tmp_path)
    monkeypatch.setattr(plugin_eval, "tool_bin", lambda: tmp_path)

    def run(command, **kwargs):
        assert kwargs["cwd"] == cwd
        assert json.loads((cwd / ".agents/plugins.json").read_text()) == {
            "exclude": ["other-plugin"]
        }
        assert (plugin / "hooks/dispatch.json").exists()
        assert not (plugin / "evals").exists()
        assert (plugin / "skills/bro/SKILL.md").is_file()
        return subprocess.CompletedProcess(
            command, 0, '{"event":"result","result":{"status":"SUCCESS"}}'
        )

    monkeypatch.setattr(subprocess, "run", run)
    _, error = plugin_eval.antigravity_session(
        "development-skills", source, {"execution": {"prompt": "go"}}, tmp_path
    )
    assert error is None
    assert not plugin.exists()


def test_no_comparable_runs_is_inconclusive():
    base = _result({"fix": [_run(1)]})
    candidate = _result({"fix": [_run(0, "timeout")]})
    base["evalRun"]["alwaysOnChars"] = 200
    candidate["evalRun"]["alwaysOnChars"] = 190
    report = plugin_eval.compare_results(base, candidate)
    assert report["verdict"] == "inconclusive"
    assert "inconclusive" in plugin_eval.format_report(report)


def test_failed_judge_is_unscored(monkeypatch):
    monkeypatch.setattr(plugin_eval, "session_env", lambda _: {})
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, **kw: subprocess.CompletedProcess(
            cmd, 1, '{"is_error":true,"result":"unavailable"}'
        ),
    )
    spec = {"name": "review", "type": "llm", "criteria": "Answer yes"}
    run = {"graders": [plugin_eval.llm_grader(spec, "yes")]}
    plugin_eval.rescore(run)
    assert run.get("error")


@pytest.mark.parametrize("agent", ["codex", "antigravity"])
def test_unsupported_budget_rejected_before_launch(monkeypatch, agent):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "eval",
            "run",
            "--ref",
            "main",
            "--out",
            "a.json",
            "--agent",
            agent,
            "--max-cost-usd",
            "0.01",
        ],
    )
    with pytest.raises(SystemExit):
        plugin_eval.parse_args()


def test_codex_trial_cannot_replace_user_login(tmp_path, monkeypatch):
    login = tmp_path / "host-login"
    login.write_text("test-only")
    monkeypatch.setattr(plugin_eval, "CODEX_AUTH", login)
    monkeypatch.setattr(plugin_eval, "python_bin", lambda: tmp_path)
    monkeypatch.setattr(plugin_eval, "tool_bin", lambda: tmp_path)

    class Trial:
        returncode = 1

        def __init__(self, _cmd, env, **kwargs):
            self.auth = Path(env["CODEX_HOME"]) / "auth.json"

        def communicate(self, **kwargs):
            self.auth.write_text("")
            return "", "error"

    monkeypatch.setattr(subprocess, "Popen", Trial)
    plugin_eval.codex_session("sample", None, {"execution": {"prompt": "fix"}}, tmp_path)
    assert login.read_text() == "test-only"
    assert not (tmp_path / "home/.codex/auth.json").exists()
