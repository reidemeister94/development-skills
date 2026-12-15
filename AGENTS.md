# Development skills

This repository is the source of the `development-skills` plugin for Claude Code, Codex CLI and Antigravity.

1. Challenge unsupported assumptions. Evidence validates a decision; agreement alone does not.
2. Use the smallest useful change. Every changed line must trace to the request.
3. Follow [`shared/development-loop.md`](shared/development-loop.md) for scope, authorization, checks, and completion.
4. Follow [`shared/writing.md`](shared/writing.md) for every natural-language artifact.
5. Follow the [design principles](shared/development-loop.md#principles) for code and design.
6. Test new behavior with a failing proof when practical. Keep refactor characterization proof green before and after.
7. Never suppress a failing check or weaken proof to claim success.
8. Preserve user work and inspect callers before removing or moving files.
9. Store durable reasons in chronicles and resumable execution state in plans.
10. Commit only when explicitly requested or authorized by an explicitly invoked skill. Never add AI attribution or `Co-Authored-By` trailers.

- Skills and agents reference canonical files under `shared/`; they do not copy those contracts.
- One named subagent ships: `staff-reviewer`. Implementation and verification stay in the main context.
- The plugin is language-agnostic and ships no organization, language, framework, or product conventions.
- `pyproject.toml` exists for repository tools. The plugin is not a Python package.
- Run `make install` once. Use `uv run --frozen` for Python commands and `make check` before publishing.
- Treat `evals/` as input data. Fixtures may contain deliberate defects.
- Hooks run on Claude Code, supported Codex versions and Antigravity. Document a manual fallback for a new hook.
- Personal machine facts stay in ignored `.claude/CLAUDE.md` or global Codex instructions.

The project version in `pyproject.toml` feeds `VERSION`, `uv.lock`, the manifests and the Claude marketplace.
Use Commitizen to update them together.
Use `--version-files-only` when a tag or automatic commit is not authorized.
Create or move a tag only after explicit confirmation.

| Rule | Scope | Topic |
|---|---|---|
| [`.agents/rules/skill-authoring.md`](.agents/rules/skill-authoring.md) | `skills/**`, `agents/**` | Skill and subagent structure. |
| [`.agents/rules/shared-canonical.md`](.agents/rules/shared-canonical.md) | `shared/**` | Canonical workflow files. |
| [`.agents/rules/plugin-packaging.md`](.agents/rules/plugin-packaging.md) | Manifests, catalogs, versions, changelog | Packaging and releases. |
| [`.agents/rules/formatting-hooks.md`](.agents/rules/formatting-hooks.md) | `hooks/**` | Formatting and hook behavior. |
| [`.agents/rules/evals.md`](.agents/rules/evals.md) | `evals/**`, `scripts/plugin_eval.py` | Eval cases and runner. |
