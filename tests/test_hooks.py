from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = PLUGIN_ROOT = Path(__file__).resolve().parents[1]
HOOKS_JSON = PLUGIN_ROOT / "hooks/hooks.json"
AUTO_FORMAT = PLUGIN_ROOT / "hooks/auto-format"
PLAN_APPROVED = PLUGIN_ROOT / "hooks/plan-approved"

RUFF = shutil.which("ruff")
requires_ruff = pytest.mark.skipif(RUFF is None, reason="ruff not installed")


def _hook_commands() -> list[str]:
    data = json.loads(HOOKS_JSON.read_text())
    commands: list[str] = []
    for event_hooks in data["hooks"].values():
        for matcher in event_hooks:
            commands.extend(hook["command"] for hook in matcher["hooks"])
    return commands


def _run_hook_command(command: str, env_var: str) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        env_var: str(PLUGIN_ROOT),
    }
    return subprocess.run(
        command,
        shell=True,
        executable="/bin/bash",
        cwd=ROOT,
        env=env,
        input='{"tool_input":{}}\n',
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def test_plugin_hook_commands_resolve_on_codex_and_claude_code():
    commands = _hook_commands()

    assert commands
    for command in commands:
        codex = _run_hook_command(command, "PLUGIN_ROOT")
        assert codex.returncode == 0, (command, codex.returncode, codex.stderr)

        claude = _run_hook_command(command, "CLAUDE_PLUGIN_ROOT")
        assert claude.returncode == 0, (command, claude.returncode, claude.stderr)


def test_exit_plan_mode_hook_reenters_the_full_path(tmp_path):
    hooks = json.loads(HOOKS_JSON.read_text())["hooks"]["PostToolUse"]
    matching = [entry for entry in hooks if entry["matcher"] == "ExitPlanMode"]

    assert len(matching) == 1
    assert matching[0]["hooks"] == [
        {
            "type": "command",
            "command": '"${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}/hooks/plan-approved"',
            "timeout": 5,
        }
    ]

    result = subprocess.run(
        [str(PLAN_APPROVED)],
        cwd=ROOT,
        env=_harness_env(tmp_path),
        input=json.dumps(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "ExitPlanMode",
                "tool_response": {"plan": "approved", "filePath": str(tmp_path / "plan.md")},
            }
        ),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    context = output["hookSpecificOutput"]["additionalContext"]
    assert output["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    assert context


def _session_start(*root_vars: str) -> str:
    # Claude Code exports only CLAUDE_PLUGIN_ROOT; Codex also exports PLUGIN_ROOT.
    env = {"PATH": os.environ.get("PATH", "")} | {name: str(PLUGIN_ROOT) for name in root_vars}
    result = subprocess.run(
        [str(PLUGIN_ROOT / "hooks/session-start")],
        cwd=ROOT,
        env=env,
        input=json.dumps({"hook_event_name": "SessionStart", "source": "startup"}),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


# --- harness setting ----------------------------------------------------------
# A person turns the process steps off for every session in ~/.agents and on or off
# for one repository; the repository wins and the default is on

HARNESS_SETTING = PLUGIN_ROOT / "hooks/harness-setting"


def _loop_parts() -> tuple[list[str], list[str], str]:
    """Split the loop file into process lines, standard lines, and the harness-off note."""
    process, standard, inside = [], [], False
    off_note = ""
    for line in (PLUGIN_ROOT / "shared/development-loop.md").read_text().splitlines():
        if line == "<!-- harness -->":
            inside = True
        elif line == "<!-- /harness -->":
            inside = False
        elif line.startswith("<!-- harness off: "):
            off_note = line.removeprefix("<!-- harness off: ").removesuffix(" -->")
        elif line.strip():
            # The hook makes relative links absolute, so compare the text without links.
            (process if inside else standard).append(re.sub(r"\]\([^)]*\)", "]", line))
    return process, standard, off_note


def _harness_env(home: Path) -> dict[str, str]:
    return {"PATH": os.environ.get("PATH", ""), "HOME": str(home)}


def _conf(folder: Path, value: str) -> None:
    (folder / ".agents").mkdir(parents=True, exist_ok=True)
    (folder / ".agents/development-skills.conf").write_text(value)


def _harness_setting(project: Path, home: Path) -> list[str]:
    result = subprocess.run(
        [str(HARNESS_SETTING), str(project)],
        env=_harness_env(home), capture_output=True, text=True, timeout=10, check=True,
    )  # fmt: skip
    return result.stdout.rstrip("\n").split("\t")


def _session_start_with(source: str, harness: str | None = None) -> str:
    """Session-start context for a project whose own file sets the harness, or none."""
    return _session_start_output(source, harness)["hookSpecificOutput"]["additionalContext"]


def _session_start_output(source: str, harness: str | None = None) -> dict:

    with tempfile.TemporaryDirectory() as scratch:
        project, home = Path(scratch, "project"), Path(scratch, "home")
        project.mkdir()
        home.mkdir()
        if harness:
            _conf(project, f"harness={harness}\n")
        result = subprocess.run(
            [str(PLUGIN_ROOT / "hooks/session-start")],
            env=_harness_env(home) | {"CLAUDE_PLUGIN_ROOT": str(PLUGIN_ROOT)},
            input=json.dumps({"source": source, "cwd": str(project)}),
            capture_output=True, text=True, timeout=10, check=True,
        )  # fmt: skip
        return json.loads(result.stdout)


def test_harness_setting_lets_the_project_win_over_the_user(tmp_path):
    project, home = tmp_path / "project", tmp_path / "home"
    (project / "src").mkdir(parents=True)
    home.mkdir()
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    assert _harness_setting(project, home) == ["on", "default"]

    _conf(home, "harness=off\n")
    assert _harness_setting(project / "src", home)[0] == "off"

    # The project file sits at the git root and decides even from a subfolder.
    _conf(project, "harness=on\n")
    assert _harness_setting(project / "src", home) == [
        "on", str(project / ".agents/development-skills.conf")
    ]  # fmt: skip
    _conf(home, "harness=on\n")
    _conf(project, "harness=off")
    assert _harness_setting(project, home)[0] == "off"

    # A mistake never removes the harness.
    for value in ("harness=of\n", "off\n", "", "harness=off\nharness=on\n"):
        _conf(project, value)
        decided = _harness_setting(project, home)
        assert decided[0] == "on" and "invalid" in decided[1], value


def test_harness_off_removes_only_the_process_steps():
    # Derived from the loop file itself, so rewording the loop never breaks this test.
    process, standard, off_note = _loop_parts()
    assert process and standard and off_note
    on = re.sub(r"\]\([^)]*\)", "]", _session_start_with("startup"))
    off = re.sub(r"\]\([^)]*\)", "]", _session_start_with("startup", harness="off"))
    assert "<!--" not in on and "<!--" not in off
    assert all(line in on for line in process + standard)
    assert off_note not in on
    assert not any(line in off for line in process)
    assert all(line in off for line in standard) and off_note in off
    # Every skill the off sentence names exists.
    for skill in re.findall(r"`([a-z-]+)`", off_note):
        assert (PLUGIN_ROOT / "skills" / skill / "SKILL.md").is_file(), skill
    assert _session_start_with("startup", harness="on") == _session_start_with("startup")
    # The person sees the state too, with the file that decided it: a project file can
    # turn the harness off for a whole team.
    assert "systemMessage" not in _session_start_output("startup", harness="on")
    notice = _session_start_output("startup", harness="off")["systemMessage"]
    assert "harness off" in notice and ".agents/development-skills.conf" in notice


def test_harness_off_silences_the_prompt_and_plan_hooks(tmp_path):
    project, home = tmp_path / "project", tmp_path / "home"
    project.mkdir()
    home.mkdir()

    def run(hook: str) -> str:
        return subprocess.run(
            [str(PLUGIN_ROOT / "hooks" / hook)], env=_harness_env(home),
            input=json.dumps({"cwd": str(project), "prompt": "x"}),
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout  # fmt: skip

    assert "brainstorming" in run("user-prompt")
    assert "plan is approved" in run("plan-approved")
    _conf(home, "harness=off\n")
    assert "brainstorming" not in run("user-prompt") and run("plan-approved") == ""
    _conf(project, "harness=on\n")
    assert "brainstorming" in run("user-prompt")


def test_session_start_injects_only_the_short_loop_with_absolute_links():
    data = json.loads(HOOKS_JSON.read_text())
    assert [hook["command"] for hook in data["hooks"]["SessionStart"][0]["hooks"]] == [
        '"${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}/hooks/session-start"'
    ]
    context = _session_start("CLAUDE_PLUGIN_ROOT")
    assert "<DEVELOPMENT-LOOP>" in context
    assert "## Start with the right skill" in context
    assert f"]({PLUGIN_ROOT}/shared/templates/plan-template.md)" in context
    assert "](../" not in context
    assert "<!--" not in context
    for rendered in (context, _session_start_with("startup", harness="off")):
        assert len(rendered) - rendered.count(str(PLUGIN_ROOT)) * len(str(PLUGIN_ROOT)) <= 5_000


ZSH = shutil.which("zsh")


def _zsh_options(
    env_file: Path | None, shell: str = "/bin/zsh"
) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ.get("PATH", ""), "SHELL": shell}
    if env_file:
        env["CLAUDE_ENV_FILE"] = str(env_file)
    return subprocess.run(
        [str(PLUGIN_ROOT / "hooks/zsh-options")],
        cwd=ROOT,
        env=env,
        input=json.dumps({"hook_event_name": "SessionStart", "source": "resume"}),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def test_zsh_options_hook_runs_on_every_session_source():
    # A resumed session gets a fresh env file too, so the hook has no matcher.
    entries = json.loads(HOOKS_JSON.read_text())["hooks"]["SessionStart"]
    zsh_entries = [m for m in entries if any("zsh-options" in h["command"] for h in m["hooks"])]
    assert len(zsh_entries) == 1
    assert "matcher" not in zsh_entries[0]


def test_zsh_options_hook_does_nothing_without_an_env_file():
    # Codex sets no CLAUDE_ENV_FILE.
    result = _zsh_options(None)
    assert result.returncode == 0
    assert result.stdout == ""


def test_zsh_options_hook_skips_a_shell_that_is_not_zsh(tmp_path):
    # On Windows the Bash tool is Git Bash, and PowerShell drops an env file that
    # holds any line other than a plain assignment.
    env_file = tmp_path / "env.sh"
    assert _zsh_options(env_file, shell="/usr/bin/bash").returncode == 0
    assert not env_file.exists()


@pytest.mark.skipif(ZSH is None, reason="zsh not installed")
def test_zsh_options_make_bash_style_commands_work_in_zsh(tmp_path):
    env_file = tmp_path / "env.sh"
    assert _zsh_options(env_file).returncode == 0
    assert ZSH
    command = "echo --include=*.zzz; echo ==="

    plain = subprocess.run([ZSH, "-f", "-c", command], capture_output=True, text=True, check=False)
    assert plain.returncode != 0
    assert "no matches found" in plain.stderr

    fixed = subprocess.run(
        [ZSH, "-f", "-c", f"source {env_file} && eval {shlex.quote(command)}"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert fixed.returncode == 0, fixed.stderr
    assert fixed.stdout.splitlines() == ["--include=*.zzz", "==="]

    in_bash = subprocess.run(
        ["/bin/bash", "-c", f"source {env_file} && echo ok"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert in_bash.stdout == "ok\n" and in_bash.stderr == ""


def _subagent_start(agent_type: str) -> str:
    result = subprocess.run(
        [str(PLUGIN_ROOT / "hooks/subagent-start")],
        cwd=ROOT,
        env={"PATH": os.environ.get("PATH", "")},
        input=json.dumps({"hook_event_name": "SubagentStart", "agent_type": agent_type}),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_subagent_start_gives_subagents_the_principles_and_the_naming_line():
    # The output style reaches only the main session, so the naming line is added.
    data = json.loads(HOOKS_JSON.read_text())
    assert [hook["command"] for m in data["hooks"]["SubagentStart"] for hook in m["hooks"]] == [
        '"${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}/hooks/subagent-start"'
    ]
    assert all("matcher" not in m for m in data["hooks"]["SubagentStart"])

    output = json.loads(_subagent_start("general-purpose"))["hookSpecificOutput"]
    assert output["hookEventName"] == "SubagentStart"
    context = output["additionalContext"]
    assert context.startswith("<PRINCIPLES>\n## Principles\n")
    _, naming = context.split("</PRINCIPLES>\n\n")
    naming_line = next(
        line
        for line in (PLUGIN_ROOT / "shared/writing.md").read_text().splitlines()
        if line.startswith("Name new code in English")
    )
    assert naming == f"<NAMING>\n{naming_line}\n</NAMING>"
    assert "## Start with the right skill" not in context
    assert "](../" not in context


def test_subagent_start_skips_a_fork_that_already_has_the_loop():
    # A fork inherits the parent conversation, loop included.
    assert _subagent_start("fork") == ""


def test_writing_contract_reaches_claude_once_and_codex_through_the_hook(tmp_path):
    # Claude Code loads the contract as the forced output style, so the hook adds it
    # only for other clients. Codex has no output styles.
    writing = (PLUGIN_ROOT / "shared/writing.md").read_text()
    assert "force-for-plugin: true" in writing
    body = writing.split("---\n", 2)[2].strip()
    assert "<WRITING-CONTRACT>" not in _session_start("CLAUDE_PLUGIN_ROOT")
    codex = _session_start("CLAUDE_PLUGIN_ROOT", "PLUGIN_ROOT")
    assert "<WRITING-CONTRACT>" in codex
    assert "force-for-plugin" not in codex
    assert body.splitlines()[0] in codex
    assert body.splitlines()[-1] in codex
    # Evals load the plugin from a directory, which gets no forced output style,
    # so scripts/plugin_eval.py marks its copy. A copy keeps the real plugin clean.
    copy = tmp_path / "plugin"
    for part in ("hooks", "shared"):
        shutil.copytree(PLUGIN_ROOT / part, copy / part)
    (copy / ".inject-writing").touch()
    result = subprocess.run(
        [str(copy / "hooks/session-start")],
        env={"PATH": os.environ.get("PATH", ""), "CLAUDE_PLUGIN_ROOT": str(copy)},
        input="{}",
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert (
        "<WRITING-CONTRACT>" in json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
    )


def test_user_prompt_hook_reminds_brainstorming_next_to_each_prompt(tmp_path):
    # Mid-session work started brainstorming 8.9 to 29.7 minutes after its prompt,
    # far from the session-start block. The reminder stays one short sentence.
    data = json.loads(HOOKS_JSON.read_text())
    commands = [hook["command"] for m in data["hooks"]["UserPromptSubmit"] for hook in m["hooks"]]
    assert commands[0] == '"${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}/hooks/user-prompt"'
    # The data-modeling hook only records a typed skill load and adds no context.
    assert commands[1:] == ['"${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}/hooks/data-modeling"']
    silent = _run_hook_command(commands[1], "CLAUDE_PLUGIN_ROOT")
    assert silent.returncode == 0 and not silent.stdout.strip()
    # A temporary HOME, so a developer's own harness=off cannot hide the reminder.
    result = subprocess.run(
        [str(PLUGIN_ROOT / "hooks/user-prompt")],
        cwd=ROOT,
        env=_harness_env(tmp_path),
        input='{"prompt":"x"}',
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "UserPromptSubmit"
    assert "brainstorming" in output["additionalContext"]
    assert len(output["additionalContext"]) <= 400
    big = subprocess.run(
        [str(PLUGIN_ROOT / "hooks/user-prompt")],
        input="x" * 200_000,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert big.returncode == 0, big.stderr


def _read(path: str, session: str = "s1") -> dict:
    return {"session_id": session, "tool_name": "Read", "tool_input": {"file_path": path}}


def _bash(command: str) -> dict:
    return {"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": command}}


DATA_MODELING = PLUGIN_ROOT / "hooks/data-modeling"
DDL = "CREATE TABLE IF NOT EXISTS app.stop (stop_id bigint);"


def _data_modeling(payload: dict, tmp_path: Path) -> dict | None:
    result = subprocess.run(
        [str(DATA_MODELING)],
        env={"PATH": os.environ.get("PATH", ""), "TMPDIR": str(tmp_path)},
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["hookSpecificOutput"] if result.stdout.strip() else None


def _write(path: str, content: str = DDL, session: str = "s1", **extra) -> dict:
    tool_input = {"file_path": path, "content": content}
    return {"session_id": session, "tool_name": "Write", "tool_input": tool_input, **extra}


def _skill(name: str = "data-modeling", session: str = "s1", **extra) -> dict:
    return {"session_id": session, "tool_name": "Skill", "tool_input": {"skill": name}, **extra}


def test_data_modeling_hook_is_registered_for_writes_shell_skills_and_prompts():
    hooks = json.loads(HOOKS_JSON.read_text())["hooks"]
    entry = next(e for e in hooks["PreToolUse"] if "data-modeling" in e["hooks"][0]["command"])
    expected = {"Read", "Edit", "Write", "apply_patch", "Bash", "Skill"}
    assert set(entry["matcher"].split("|")) >= expected
    assert any("data-modeling" in e["hooks"][0]["command"] for e in hooks["UserPromptSubmit"])


def test_data_modeling_hook_refuses_every_form_of_table_change(tmp_path):
    existing = tmp_path / "0001__stop.sql"
    existing.write_text(DDL)
    patch = f"*** Begin Patch\n*** Add File: ddl/0003__x.sql\n+{DDL}\n*** End Patch"
    # The update context leaves CREATE TABLE out; the file on disk holds it.
    update = (
        f"*** Begin Patch\n*** Update File: {existing.name}\n@@\n+    minutes int,\n*** End Patch"
    )
    for session, payload in {
        "a": _write("/r/ddl/0002__cause.sql"),
        "b": _write("/r/db/migrations/18_vp.sql", "alter table app.stop add column x int;"),
        "c": _write("/r/alembic/versions/3f2_add_cause.py", "op.add_column('stop', ...)"),
        "d": {
            "tool_name": "Edit",
            "tool_input": {"file_path": str(existing), "new_string": "x int"},
        },
        "e": _bash(f"cat > ddl/0002__cause.sql <<'EOF'\n{DDL}\nEOF"),
        "f": _bash("psql -c 'ALTER TABLE stop ADD COLUMN minutes int'"),
        "g": {"tool_name": "apply_patch", "tool_input": {"command": patch}},
        "h": _write("0002__rel.sql") | {"cwd": "/r/ddl"},
        "i": {"tool_name": "apply_patch", "tool_input": {"command": update}, "cwd": str(tmp_path)},
        "j": _bash(f"apply_patch <<'EOF'\n*** Add File: ddl/9.sql\n+{DDL}\nEOF"),
    }.items():
        output = _data_modeling(payload | {"session_id": session}, tmp_path)
        assert output and output["permissionDecision"] == "deny", session
        assert set(output) == {"hookEventName", "permissionDecision", "permissionDecisionReason"}
        reason = output["permissionDecisionReason"]
        assert str(PLUGIN_ROOT / "skills/data-modeling/SKILL.md") in reason


def test_data_modeling_hook_lets_reads_and_query_files_through(tmp_path):
    queries = tmp_path / "report.sql"
    queries.write_text("select * from app.stop;")
    for payload in (
        _read("/r/ddl/0001__stop.sql"),
        _write("/r/sql/report.sql", "select count(*) from app.stop;"),
        _write("/r/seed/stops.sql", "insert into app.stop values (1);"),
        {"session_id": "s1", "tool_name": "Edit", "tool_input": {"file_path": str(queries)}},
        _write("/r/docs/data-model.md", "create table is described here"),
        _write("/r/app/main.py", DDL),
        _bash("grep -rn 'create table' ddl/"),
        _bash("pg_dump -s mydb > schema.sql"),
        _bash("psql -c 'select count(*) from stop'"),
        _write("/r/tests/test_migrations/test_order.py", "def test(): ..."),
    ):
        assert _data_modeling(payload, tmp_path) is None, payload


def test_data_modeling_hook_unlocks_when_the_skill_is_loaded(tmp_path):
    skill_path = str(PLUGIN_ROOT / "skills/data-modeling/SKILL.md")
    for session, load in {
        "a": _skill(),
        "b": _skill("development-skills:data-modeling"),
        "c": _read(skill_path),
        "d": _bash(f"sed -n 1,80p {skill_path}"),
    }.items():
        assert _data_modeling(load | {"session_id": session}, tmp_path) is None
        assert _data_modeling(_write("/r/ddl/1.sql", session=session), tmp_path) is None, session
    assert _data_modeling(_skill("brainstorming", session="e"), tmp_path) is None
    assert _data_modeling(_write("/r/ddl/1.sql", session="e"), tmp_path)
    # A typed /name or $name loads the skill with no tool call; the prompt hook records it.
    prompts = {"f": "/development-skills:data-modeling rivedi", "g": "usa $data-modeling"}
    for session, prompt in prompts.items():
        typed = {"session_id": session, "hook_event_name": "UserPromptSubmit", "prompt": prompt}
        assert _data_modeling(typed, tmp_path) is None
        assert _data_modeling(_write("/r/ddl/1.sql", session=session), tmp_path) is None, session
    talk = {
        "session_id": "h",
        "hook_event_name": "UserPromptSubmit",
        "prompt": "la skill data-modeling",
    }
    assert _data_modeling(talk, tmp_path) is None
    assert _data_modeling(_write("/r/ddl/1.sql", session="h"), tmp_path)


def test_data_modeling_hook_keeps_subagents_apart_and_resets_after_compaction(tmp_path):
    assert _data_modeling(_skill(), tmp_path) is None
    assert _data_modeling(_write("/r/ddl/1.sql"), tmp_path) is None
    assert _data_modeling(_write("/r/ddl/1.sql", agent_id="agent-7"), tmp_path)
    for source in ("compact", "clear"):
        assert _data_modeling(_skill(), tmp_path) is None
        subprocess.run(
            [str(PLUGIN_ROOT / "hooks/session-start")],
            env={"PATH": os.environ.get("PATH", ""), "TMPDIR": str(tmp_path)},
            input=json.dumps(
                {"session_id": "s1", "hook_event_name": "SessionStart", "source": source}
            ),
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        assert _data_modeling(_write("/r/ddl/1.sql"), tmp_path), source


def test_data_modeling_hook_refuses_twice_then_fails_open(tmp_path):
    write = _write("/r/ddl/1.sql")
    assert _data_modeling(write, tmp_path)
    assert _data_modeling(write, tmp_path)
    assert _data_modeling(write, tmp_path) is None
    # Without a session id the state has no stable key, so the hook never refuses.
    no_session = {k: v for k, v in write.items() if k != "session_id"}
    assert _data_modeling(no_session, tmp_path) is None


# --- auto-format hook -------------------------------------------------------
# The hook runs synchronously after every edit, so it must (a) pick the right
# formatter per language with the right fallback order, (b) find a Python
# formatter regardless of env manager, and (c) never block — exit 0 on any
# input, formatter present or not.


def _edit_payload(path: Path) -> str:
    return json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(path)}})


def _run(payload: str, *, path_dirs: list[str], home: Path, cwd: Path, **extra_env):
    env = {"PATH": ":".join(path_dirs), "HOME": str(home), **extra_env}
    return subprocess.run(
        [str(AUTO_FORMAT)],
        env=env,
        cwd=str(cwd),
        input=payload,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


def _make_fakes(bindir: Path, names: list[str], log: Path) -> None:
    """Fake formatters that record '<name> <args>' so we can assert which ran."""
    bindir.mkdir(parents=True, exist_ok=True)
    for name in names:
        exe = bindir / name
        exe.write_text(f'#!/bin/sh\nprintf "%s %s\\n" "{name}" "$*" >> "{log}"\nexit 0\n')
        exe.chmod(0o755)


# ext, formatters present on PATH, the one that must be invoked (fallback order).
# Each test project configures every formatter present, so the order decides.
CONFIGS = {
    "biome": ("biome.json", "{}"),
    "prettier": (".prettierrc", "{}"),
    "ktfmt": (".ktfmt", ""),
    "ktlint": (".editorconfig", "ktlint_code_style = standard"),
    "google-java-format": (".google-java-format", ""),
    "swift-format": (".swift-format", "{}"),
    "swiftformat": (".swiftformat", ""),
}
DISPATCH = [
    ("kt", ["ktlint"], "ktlint"),
    ("kts", ["ktfmt"], "ktfmt"),
    ("java", ["google-java-format"], "google-java-format"),
    ("swift", ["swift-format"], "swift-format"),
    ("swift", ["swiftformat"], "swiftformat"),
    ("ts", ["biome", "prettier"], "biome"),
    ("tsx", ["biome"], "biome"),
    ("js", ["prettier"], "prettier"),
    ("css", ["biome", "prettier"], "biome"),
    ("json", ["biome"], "biome"),
    ("json", ["prettier"], "prettier"),
    ("html", ["prettier"], "prettier"),
    ("yaml", ["prettier"], "prettier"),
    ("yml", ["prettier"], "prettier"),
]


@pytest.mark.parametrize(("ext", "present", "expected"), DISPATCH)
def test_dispatch_picks_right_formatter(tmp_path, ext, present, expected):
    bindir, log = tmp_path / "bin", tmp_path / "called.log"
    _make_fakes(bindir, present, log)
    for name in present:
        config, content = CONFIGS[name]
        (tmp_path / config).write_text(content)
    target = tmp_path / f"sample.{ext}"
    target.write_text("x\n")

    result = _run(
        _edit_payload(target),
        path_dirs=[str(bindir), "/usr/bin", "/bin"],
        home=tmp_path,
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    logged = log.read_text() if log.exists() else ""
    assert logged.split()[:1] == [expected], logged
    assert str(target) in logged


@pytest.mark.parametrize("ext", ["py", "ts", "json", "yaml", "java", "kt", "swift"])
def test_a_project_without_formatter_config_is_not_formatted(tmp_path, ext):
    """Default settings rewrap lines the agent never touched, which bloats a small fix."""
    bindir, log = tmp_path / "bin", tmp_path / "called.log"
    names = ["ruff", "biome", "prettier", "google-java-format", "ktfmt", "ktlint", "swift-format"]
    _make_fakes(bindir, names, log)
    (tmp_path / ".git").mkdir()
    (tmp_path / "package.json").write_text('{"name": "x"}')
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\n')
    target = tmp_path / "src" / f"sample.{ext}"
    target.parent.mkdir()
    target.write_text("x\n")

    result = _run(
        _edit_payload(target),
        path_dirs=[str(bindir), "/usr/bin", "/bin"],
        home=tmp_path,
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    assert not log.exists() or log.read_text() == ""


def test_config_is_found_in_a_parent_directory_but_not_above_the_repository(tmp_path):
    bindir, log = tmp_path / "bin", tmp_path / "called.log"
    _make_fakes(bindir, ["prettier"], log)
    (tmp_path / ".prettierrc").write_text("{}")  # outside the repository: ignored
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    target = repo / "web" / "page.ts"
    target.parent.mkdir()
    target.write_text("x\n")

    _run(
        _edit_payload(target), path_dirs=[str(bindir), "/usr/bin", "/bin"], home=tmp_path, cwd=repo
    )
    assert not log.exists() or log.read_text() == ""

    (repo / "package.json").write_text('{"prettier": {}}')
    _run(
        _edit_payload(target), path_dirs=[str(bindir), "/usr/bin", "/bin"], home=tmp_path, cwd=repo
    )
    assert str(target) in log.read_text()


def test_non_code_extension_invokes_no_formatter(tmp_path):
    bindir, log = tmp_path / "bin", tmp_path / "called.log"
    _make_fakes(bindir, [name for _, present, _ in DISPATCH for name in present], log)
    target = tmp_path / "notes.md"
    target.write_text("# title\n")

    result = _run(
        _edit_payload(target),
        path_dirs=[str(bindir), "/usr/bin", "/bin"],
        home=tmp_path,
        cwd=tmp_path,
    )

    assert result.returncode == 0
    assert not log.exists() or log.read_text() == ""


@pytest.mark.parametrize(
    "payload",
    [
        '{"tool_name":"Edit","tool_input":{"file_path":"/nope/missing.py"}}',
        '{"tool_name":"Edit","tool_input":{}}',
        "not json at all",
        "",
    ],
    ids=["missing-file", "empty-tool-input", "garbage", "empty-stdin"],
)
def test_never_blocks(tmp_path, payload):
    result = _run(payload, path_dirs=["/usr/bin", "/bin"], home=tmp_path, cwd=tmp_path)
    assert result.returncode == 0


def test_codex_apply_patch_formats_each_added_or_updated_file(tmp_path):
    """Codex path: python3 extracts every Add/Update header; Delete is skipped."""
    bindir, log = tmp_path / "bin", tmp_path / "called.log"
    _make_fakes(bindir, ["biome"], log)
    (tmp_path / "biome.json").write_text("{}")
    updated, added, gone = (tmp_path / n for n in ("a.ts", "b.ts", "gone.ts"))
    updated.write_text("x\n")
    added.write_text("x\n")
    command = (
        "apply_patch <<'EOF'\n*** Begin Patch\n"
        f"*** Update File: {updated}\n*** Add File: {added}\n*** Delete File: {gone}\n"
        "*** End Patch\nEOF"
    )
    payload = json.dumps({"tool_name": "apply_patch", "tool_input": {"command": command}})

    result = _run(
        payload,
        path_dirs=[str(bindir), str(Path(sys.executable).parent), "/usr/bin", "/bin"],
        home=tmp_path,
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    logged = log.read_text()
    assert str(updated) in logged and str(added) in logged
    assert str(gone) not in logged


@requires_ruff
def test_real_ruff_formats_python(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[tool.ruff]\nline-length = 100\n")
    assert RUFF
    target = tmp_path / "m.py"
    target.write_text('a={ "k":1,"v":2 }\n')

    result = _run(
        _edit_payload(target),
        path_dirs=[str(Path(RUFF).parent), "/usr/bin", "/bin"],
        home=tmp_path,
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    assert target.read_text().strip() == 'a = {"k": 1, "v": 2}'


# Python formatter discovery must not assume one env manager. Each scenario places
# a real ruff where a given manager would and asserts it is still found:
#   on_path       any activated env (conda/venv/uv/pyenv) -> command -v
#   conda         conda/mamba/micromamba -> $CONDA_PREFIX/bin
#   venv          venv/uv/virtualenv/poetry (activated) -> $VIRTUAL_ENV/bin
#   project_venv  uv/poetry/pdm project layout -> ./.venv/bin (CWD-relative)
#   user_local    pipx / `uv tool` / pip --user -> ~/.local/bin
#   none          nothing installed -> no-op, file untouched
@requires_ruff
@pytest.mark.parametrize(
    "scenario", ["on_path", "conda", "venv", "project_venv", "user_local", "none"]
)
def test_ruff_discovery_is_env_manager_agnostic(tmp_path, scenario):
    home, work = tmp_path / "home", tmp_path / "work"
    home.mkdir()
    work.mkdir()
    (work / "ruff.toml").write_text("line-length = 100\n")
    target = work / "q.py"
    target.write_text('b={ "k":1,"v":2 }\n')
    formatted = 'b = {"k": 1, "v": 2}'

    path_dirs = ["/usr/bin", "/bin"]
    extra: dict[str, str] = {}

    def link(at: Path) -> None:
        at.parent.mkdir(parents=True, exist_ok=True)
        assert RUFF
        at.symlink_to(RUFF)

    if scenario == "on_path":
        d = tmp_path / "pbin"
        link(d / "ruff")
        path_dirs = [str(d), *path_dirs]
    elif scenario == "conda":
        cp = tmp_path / "conda"
        link(cp / "bin" / "ruff")
        extra["CONDA_PREFIX"] = str(cp)
    elif scenario == "venv":
        ve = tmp_path / "venv-env"
        link(ve / "bin" / "ruff")
        extra["VIRTUAL_ENV"] = str(ve)
    elif scenario == "project_venv":
        link(work / ".venv" / "bin" / "ruff")  # resolved relative to cwd
    elif scenario == "user_local":
        link(home / ".local" / "bin" / "ruff")
    # "none": leave ruff unreachable

    result = _run(_edit_payload(target), path_dirs=path_dirs, home=home, cwd=work, **extra)

    assert result.returncode == 0, result.stderr
    assert (target.read_text().strip() == formatted) == (scenario != "none")


# --- task-end hook -----------------------------------------------------------
# The Stop hook asks once, only when a task that ran brainstorming changed project files.

TASK_END = PLUGIN_ROOT / "hooks/task-end"
USER_PROMPT = PLUGIN_ROOT / "hooks/user-prompt"
CLAUDE_SKILL = '{"type":"tool_use","name":"Skill","input":{"skill":"development-skills:%s"}}'
CODEX_READ = '{"type":"function_call","arguments":"{\\"cmd\\":\\"cat /p/skills/%s/SKILL.md\\"}"}'
AGENT_LAUNCH = '{"toolUseResult":{"isAsync":true,"status":"async_launched","agentId":"a72fb68"}}'
BASH_LAUNCH = '{"toolUseResult":{"backgroundTaskId":"b6vq7iy","timedOutAfterMs":120000}}'


def _task(tmp_path: Path, harness: str | None = None) -> tuple[Path, dict[str, str]]:
    """A git project after the user's message, with the snapshot the prompt hook takes."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("x = 1\n")
    if harness:
        _conf(repo, harness)
    for command in (
        ["init", "-q"],
        ["add", "-A"],
        ["-c", "user.email=a@b", "-c", "user.name=a", "commit", "-qm", "f"],
    ):
        subprocess.run(["git", *command], cwd=repo, check=True)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {**_harness_env(home), "TMPDIR": str(tmp_path)}
    prompt = json.dumps({"session_id": "s1", "cwd": str(repo), "prompt": "fix it"})
    subprocess.run(
        [str(USER_PROMPT)], input=prompt, env=env, text=True, capture_output=True, check=True
    )
    return repo, env


def _task_end(
    repo: Path, env: dict[str, str], lines: list[str], message: str = "Fatto.", active: bool = False
):
    transcript = repo.parent / "transcript.jsonl"
    transcript.write_text("\n".join(lines) + "\n")
    payload = {
        "session_id": "s1", "cwd": str(repo), "transcript_path": str(transcript),
        "stop_hook_active": active, "last_assistant_message": message, "hook_event_name": "Stop",
    }  # fmt: skip
    result = subprocess.run(
        [str(TASK_END)],
        input=json.dumps(payload),
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout) if result.stdout.strip() else None


def test_task_end_asks_for_align_docs_after_a_changed_brainstormed_task(tmp_path):
    repo, env = _task(tmp_path)
    (repo / "app.py").write_text("x = 2\n")
    decision = _task_end(repo, env, [CLAUDE_SKILL % "brainstorming"])
    assert decision["decision"] == "block" and "align-docs" in decision["reason"]


def test_task_end_reads_a_codex_skill_load(tmp_path):
    repo, env = _task(tmp_path)
    (repo / "new.py").write_text("y = 1\n")
    assert _task_end(repo, env, [CODEX_READ % "brainstorming"])["decision"] == "block"
    assert _task_end(repo, env, [CODEX_READ % "brainstorming", CODEX_READ % "align-docs"]) is None


@pytest.mark.parametrize(
    ("launch", "result"),
    [
        (AGENT_LAUNCH, '{"content":"<task-notification> <task-id>a72fb68</task-id>"}'),
        (BASH_LAUNCH, '{"content":"Successfully stopped task: b6vq7iy (sleep 300)"}'),
    ],
)
def test_task_end_waits_for_background_work(tmp_path, launch, result):
    repo, env = _task(tmp_path)
    (repo / "app.py").write_text("x = 4\n")
    lines = [CLAUDE_SKILL % "brainstorming", launch]
    assert _task_end(repo, env, lines) is None
    assert _task_end(repo, env, [*lines, result])["decision"] == "block"


@pytest.mark.parametrize(
    "case",
    [
        "align-docs-ran",
        "no-brainstorming",
        "no-change",
        "plans-only",
        "question",
        "second-stop",
        "harness-off",
    ],
)
def test_task_end_lets_the_turn_end(tmp_path, case):
    repo, env = _task(tmp_path, "harness=off" if case == "harness-off" else None)
    lines: list[str] = [CLAUDE_SKILL % "brainstorming"]
    message = "Fatto.\n"
    if case == "plans-only":
        (repo / "docs/plans").mkdir(parents=True)
        (repo / "docs/plans/2026-12-09__x.md").write_text("plan\n")
    elif case != "no-change":
        (repo / "app.py").write_text("x = 3\n")
    if case == "align-docs-ran":
        lines.append(CLAUDE_SKILL % "align-docs")
    if case == "no-brainstorming":
        lines = [CLAUDE_SKILL % "data-modeling"]
    if case == "question":
        message = "Approvi il piano?\n\n"
    assert _task_end(repo, env, lines, message, active=case == "second-stop") is None
