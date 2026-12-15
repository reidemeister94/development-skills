---
paths:
  - "hooks/**"
  - "hooks.json"
---

# Hooks and formatting

[The hook list](../../hooks/hooks.json) connects client events to scripts.
[Antigravity](../../hooks.json) calls an adapter that maps native events to the shared list.
Keep the [manual fallback](../../docs/GUIDE.md#work-without-hooks) current.

## Format an edited file

[Auto-format](../../hooks/auto-format) searches from the file's directory up to the repository root.
It skips missing files and tools. Errors leave the edit available for project checks.

| Files | Project setting | Command |
|---|---|---|
| Python | Ruff config or a Ruff section in `pyproject.toml` | `ruff format` |
| JavaScript, TypeScript, CSS, JSON and GraphQL | Biome config, then Prettier config | `biome format --write` or `prettier --write` |
| HTML, Vue, Svelte and YAML | Prettier config | `prettier --write` |
| Java | Google Java Format config | `google-java-format --replace` |
| Kotlin | ktfmt or ktlint config | `ktfmt` or `ktlint --format` |
| Swift | swift-format or SwiftFormat config | `swift-format format --in-place` or `swiftformat` |

## Change a hook

Keep startup hooks fast, repeatable and offline. Preserve the client's permission decisions.
Exercise both individual file edits and patches with multiple files.
Test empty inputs, malformed events and missing tools. Run `make check` before publishing.
