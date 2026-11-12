---
paths:
  - "evals/**"
  - "scripts/plugin_eval.py"
  - "tests/test_eval_cases.py"
  - "tests/test_plugin_eval.py"
---

# Plugin evals

Use deterministic tests for structure, scripts, hooks, and exact technical contracts.
Use an eval case only for behavior that needs an agent session. Assert the required outcome; assert a tool only when the tool is the contract.

Each case lives in `evals/<case>/` in the `claude plugin eval` layout:

- `case.yaml` holds the prompt, tags, limits, and native graders. Tag every case `routing` or `workflow`; quality tasks also carry `quality`.
- `fixture/`, when the case has one, holds the starting files. `scaffold.sh` calls `../fixture.sh`, which copies them into the run directory and commits them.
- Cases that share one project keep it in `evals/projects/<name>/`, with a scaffold that builds it. A case that changes that project copies its own `overlay/` over it before the last commit.
- `checks.json` holds what native graders cannot see, evaluated after the session on a copy of the final workspace: `changed_files_exact`, `clean_worktree`, `transcript_contains` (assistant text only), `first_action`, `tool_sequence`, and `commands`. `first_action` and `tool_sequence` steps match `file_change`, `file_read`, `command_execution`, `skill`, `assistant_output`, or `any` tool call.
- `hidden/` holds files copied into that copy before `commands` run, such as hidden tests. The agent never sees the case directory.

Keep the suite small, because every case costs real sessions on each run. The [suite guide](../../evals/README.md) lists what the cases cover.
Add a case only when it covers a core behavior, scores below 1.00 for some version, and has a check that a wrong solution fails. Remove a case that every version passes.
A routing case allows only `Skill` and two turns, so it ends right after the selection. Keep routing cases for skills that are easy to confuse.
An `llm` grader needs a PASS and FAIL rubric. Read a sample of traces before trusting a score.
The result keeps only the judges' votes. To learn which condition failed, give `claude -p` the criteria and the run's `evidence`, and ask for a verdict per condition.
Agents often read plugin files with Bash `cat`, so a `tool_used` grader on `Read` misses those reads.
A plugin loaded from a directory gets no forced output style, so the script adds an `.inject-writing` marker to its copy and the session-start hook injects the writing contract, as on Codex.
Traces record only `SessionStart` hook events: prove another hook with a test or a headless `claude -p --plugin-dir` session.

Run cases with [`scripts/plugin_eval.py`](../../scripts/plugin_eval.py). It evaluates the plugin at a git ref with the working tree's cases, so two refs run identical cases.
The suite guide shows the commands and how to read `compare`.

Agents and judges run `claude-opus-5-5` at effort `medium`. Every run costs money: state the cases, runs, and `--max-cost-usd` ceiling, and get approval first.
A difference counts only when it exceeds an A/A run of the baseline against itself. Run errors and timeouts are inconclusive.

The native sandbox refuses Bash while `~/.docker` holds symbolic links, which Docker Desktop creates. The script therefore gives sessions a temporary `HOME` and logs in with the macOS Keychain item `claude-plugin-eval`.
Create it once: run `claude setup-token`, then `security add-generic-password -a "$USER" -s claude-plugin-eval -w` and paste the token.
Sessions find `pytest`, `fastapi`, `httpx`, `pydantic`, and `pydantic-settings` in a shared environment under `~/.cache/development-skills-plugin-eval/`.
