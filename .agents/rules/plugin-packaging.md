---
paths:
  - ".claude-plugin/**"
  - ".codex-plugin/**"
  - ".antigravity-plugin/**"
  - ".agents/plugins/**"
  - "VERSION"
  - "CHANGELOG.md"
  - "pyproject.toml"
  - "uv.lock"
---

# Package and release the plugin

## Keep the clients aligned

| Client | Manifest | Distribution |
|---|---|---|
| Claude Code | [.claude-plugin/plugin.json](../../.claude-plugin/plugin.json) | [Marketplace](../../.claude-plugin/marketplace.json) and writing output style. |
| Codex | [.codex-plugin/plugin.json](../../.codex-plugin/plugin.json) | [Marketplace](../plugins/marketplace.json) and the plugin browser. |
| Antigravity | [.antigravity-plugin/plugin.json](../../.antigravity-plugin/plugin.json) | [Builder](../../scripts/build_antigravity.py) converts the reviewer and hook layout in a separate copy. |

Keep names, descriptions and versions aligned. Check the [installation instructions](../../README.md#install) after changing a manifest.
Use the [Codex](../../skills/using-development-skills/references/codex-tools.md) and [Antigravity](../../skills/using-development-skills/references/antigravity-tools.md) maps for tool translations.
Claude Code and Codex install through their marketplaces. Keep machine-specific paths out of the manifests.
Ship runtime helpers alongside the skills that call them. Keep fixtures and developer settings out of builds.

## Prepare a release

The project version in [pyproject.toml](../../pyproject.toml) is authoritative.
Commitizen mirrors it into `VERSION`, the client manifests and the Claude marketplace.
The Codex catalog points to the repository root. `CLAUDE.md` imports `AGENTS.md`.
The Python project provides repository tooling only.

1. Check the current version with `uv run --frozen cz version --project`.
2. For a patch without a commit or tag, run `uv run --frozen cz bump --increment PATCH --version-files-only`.
3. Run `uv lock` and inspect the index. The bump hook can stage the lock.
4. Write user-visible changes under the new version and date in [CHANGELOG.md](../../CHANGELOG.md).
5. Run `make check` and `uv run --frozen pre-commit run --all-files`. Review the entire diff.

Only commit, tag and publish when authorized. Use annotated tags matching the version without a prefix.
`make bump` creates a commit and tag. `make push-tag` publishes `main` and its annotated tags.
Do not run a second bump after preparing the version manually.
