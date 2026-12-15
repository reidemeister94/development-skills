"""Antigravity packaging and the hook adapter, with payloads recorded from agy 1.5.28."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "hooks/antigravity"
# Antigravity runs the adapter with the system python3, 3.9 on macOS, while the tests run
# on 3.14: run the adapter with the system one when it exists, so old syntax is tested.
SYSTEM_PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
AGY = shutil.which("agy")

# Fields agy reads from plugin.json; it drops any other field without a warning.
MANIFEST_FIELDS = {
    "name",
    "displayName",
    "version",
    "description",
    "author",
    "logo",
    "suggestedPrompts",
    "homepage",
    "repository",
    "disabled",
}
# Keys agy accepts in hook output; one unknown key makes it drop the whole answer.
OUTPUT_KEYS = {
    "injectSteps",
    "terminationBehavior",
    "decision",
    "reason",
    "permissionOverrides",
    "overwrite",
    "overwriteResult",
}


def test_antigravity_manifest_in_sync():
    plugin = ROOT
    manifest = json.loads((plugin / ".antigravity-plugin/plugin.json").read_text())
    claude = json.loads((plugin / ".claude-plugin/plugin.json").read_text())

    assert set(manifest) <= MANIFEST_FIELDS
    assert manifest["name"] == "development-skills" == claude["name"]
    assert manifest["version"] == claude["version"]
    assert manifest["description"]


@pytest.fixture
def env(tmp_path):
    state = tmp_path / "tmp"
    state.mkdir()
    return {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "TMPDIR": str(state)}


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "repo"
    folder.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
    (folder / "main.py").write_text("print('hi')\n")
    subprocess.run(["git", "add", "."], cwd=folder, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
        cwd=folder,
        check=True,
    )
    return folder


def run(event: str, payload: dict, env: dict) -> str:
    done = subprocess.run(
        [SYSTEM_PYTHON, str(ADAPTER), event],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def parsed(output: str) -> dict:
    data = json.loads(output)
    assert set(data) <= OUTPUT_KEYS
    return data


def system_text(output: str) -> str:
    return "\n".join(
        step["systemMessage"]["systemMessage"] for step in parsed(output).get("injectSteps", [])
    )


def base(repo: Path, conversation: str = "c1", root: str = "c1", **extra) -> dict:
    return {
        "conversationId": conversation,
        "rootConversationId": root,
        "cwd": str(repo),
        "workspacePaths": [str(repo)],
        **extra,
    }


def transcript(folder: Path, *steps: dict) -> str:
    path = folder / "transcript_full.jsonl"
    path.write_text("".join(json.dumps(step) + "\n" for step in steps))
    return str(path)


def test_session_start_injects_loop_and_writing(repo, env):
    text = system_text(run("SessionStart", base(repo, hookEventName="SessionStart"), env))

    assert "<DEVELOPMENT-LOOP>" in text
    assert "<WRITING-CONTRACT>" in text


def test_harness_off_reaches_the_model_as_a_notice(repo, env):
    (repo / ".agents").mkdir()
    (repo / ".agents/development-skills.conf").write_text("harness=off\n")

    text = system_text(run("SessionStart", base(repo), env))

    assert "Tell the user: Development harness off" in text


def test_subagent_gets_principles_once_and_no_loop(repo, env):
    child = base(repo, conversation="c2", root="c1")

    first = system_text(run("SessionStart", child, env))
    again = run("PreInvocation", {**child, "invocationNum": 0}, env)

    assert "## Principles" in first
    assert "<DEVELOPMENT-LOOP>" not in first
    assert again.strip() == "{}"


def test_schema_write_without_data_modeling_is_denied(repo, env):
    call = {
        "name": "write_file",
        "args": {"Path": str(repo / "migrations/001.sql"), "Content": "CREATE TABLE t (id int);"},
    }

    data = parsed(run("PreToolUse", base(repo, toolCall=call), env))

    assert data["decision"] == "deny"
    assert "data-modeling" in data["reason"]


def test_allowed_tool_prints_nothing(repo, env):
    # agy reads {} from PreToolUse as a denial, so an allowed call prints nothing.
    call = {"name": "run_command", "args": {"CommandLine": "ls"}}

    assert run("PreToolUse", base(repo, toolCall=call), env) == ""


def test_prompt_hooks_run_once_per_user_message(repo, env, tmp_path):
    user = {"step_index": 0, "type": "USER_INPUT", "content": "add a page"}
    path = transcript(tmp_path, user)
    payload = base(repo, invocationNum=0, lastUserInput="add a page", transcriptPath=path)

    first = system_text(run("PreInvocation", payload, env))
    # A subagent reply starts a new model turn with invocationNum 0 and no new USER_INPUT.
    second = run("PreInvocation", payload, env)
    transcript(
        tmp_path, user, {"step_index": 1, "type": "PLANNER_RESPONSE"}, {**user, "step_index": 2}
    )
    third = system_text(run("PreInvocation", payload, env))

    assert "brainstorming" in first
    assert second.strip() == "{}"
    assert "brainstorming" in third


def test_stop_asks_for_align_docs_after_brainstorming_and_changes(repo, env, tmp_path):
    skill = "/x/plugins/development-skills/skills/brainstorming/SKILL.md"
    steps = [
        {"step_index": 0, "type": "USER_INPUT", "content": "add a page"},
        {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "tool_calls": [{"name": "read_file", "args": {"Path": skill}}],
        },
    ]
    path = transcript(tmp_path, *steps)
    run(
        "PreInvocation",
        base(repo, invocationNum=0, lastUserInput="add a page", transcriptPath=path),
        env,
    )
    (repo / "page.py").write_text("x = 1\n")
    transcript(
        tmp_path,
        *steps,
        {"step_index": 2, "type": "PLANNER_RESPONSE", "content": "Added the page."},
    )

    data = parsed(run("Stop", base(repo, transcriptPath=path, continuationActive=False), env))
    repeat = parsed(run("Stop", base(repo, transcriptPath=path, continuationActive=True), env))

    child = base(repo, conversation="child", transcriptPath=path)
    assert parsed(run("Stop", child, env)) == {}
    assert data["decision"] == "continue"
    assert "align-docs" in data["reason"]
    assert repeat == {}


def test_stop_after_a_cancel_lets_the_agent_stop(repo, env, tmp_path):
    path = transcript(tmp_path, {"step_index": 0, "type": "USER_INPUT", "content": "add a page"})
    run(
        "PreInvocation",
        base(repo, invocationNum=0, lastUserInput="add a page", transcriptPath=path),
        env,
    )
    (repo / "page.py").write_text("x = 1\n")

    payload = base(repo, transcriptPath=path, terminationReason="USER_CANCELED")

    assert parsed(run("Stop", payload, env)) == {}


def test_broken_input_never_blocks(env):
    for event in ("SessionStart", "PreInvocation", "PostToolUse", "Stop"):
        done = subprocess.run(
            [SYSTEM_PYTHON, str(ADAPTER), event],
            input="not json",
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
            check=False,
        )
        assert done.stdout.strip() == "{}"
    done = subprocess.run(
        [SYSTEM_PYTHON, str(ADAPTER), "PreToolUse"],
        input="not json",
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert done.stdout == ""


def test_post_tool_uses_workspace_formatter_for_a_relative_path(repo, env):
    env["PATH"] = "/usr/bin:/bin"
    (repo / ".prettierrc").write_text("{}")
    (repo / "page.ts").write_text("const x=1")
    formatter = repo / "node_modules/.bin/prettier"
    formatter.parent.mkdir(parents=True)
    formatter.write_text("#!/bin/sh\npwd -P > formatter-ran\n")
    formatter.chmod(0o755)
    call = {"name": "replace_file_content", "args": {"TargetFile": "page.ts"}}
    run("PostToolUse", base(repo, toolCall=call), env)
    assert (repo / "formatter-ran").read_text().strip() == str(repo.resolve())


def test_build_keeps_runtime_and_converts_agent(tmp_path):
    subprocess.run(
        ["uv", "run", "scripts/build_antigravity.py", "--build", tmp_path], cwd=ROOT, check=True
    )
    plugin = tmp_path / "development-skills"
    assert (plugin / "hooks/dispatch.json").is_file()
    assert not (plugin / "hooks/hooks.json").exists()
    assert not (plugin / ".git").exists()
    assert not (plugin / "evals").exists()
    assert not (plugin / "scripts/plugin_eval.py").exists()
    for tool in ("antigravity_events.py", "check_docs.py", "rename_numbered_docs.py"):
        assert (plugin / "scripts" / tool).is_file()
    agent = yaml.safe_load((plugin / "agents/staff-reviewer.md").read_text().split("---", 2)[1])
    assert agent["model"] == "inherit"
    assert set(agent["tools"]) == {"read_file", "run_command", "search_web"}
    assert len(list(plugin.glob("skills/*/SKILL.md"))) == len(list(ROOT.glob("skills/*/SKILL.md")))
    if AGY:
        subprocess.run([AGY, "plugin", "validate", "--strict", plugin], check=True)
