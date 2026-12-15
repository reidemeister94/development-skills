---
type: plan
description: Check the public workflow, hooks, client packaging and release metadata.
status: active
archived: true
work_status: completed
chronicle: docs/chronicles/2026-12-15__workflow-sync
---

# Update the public workflow

Keep the plugin independent of any organization. See the [decisions](../../chronicles/2026-12-15__workflow-sync.md).

- [x] Align the shared loop, skills and reviewer. Check local links and skill discovery.
- [x] Test hook behavior with the harness on and off, including schema edits and task completion.
- [x] Check client packaging, evaluation fixtures and the runner with local tests.
- [x] Update the guides and version files. Run `make test`, review the diff and scan for private references.

- [x] Lock the developer tools with uv. Verify Ruff, ty, CI configuration and the installed Git hooks.
- [x] Sanitize historical examples, compare all branch and tag tips and verify the release contents.

Keep existing client installs and public features working. Run local tests without paid model sessions.

## Verification

Run `make check`, `uv run --frozen pre-commit run --all-files` and the client package checks described in [Contributing](../../../CONTRIBUTING.md).
The review found gaps in packaging, evaluation costs, error scoring and login isolation.
Regression tests cover each fix. Paid model sessions remain outside this check.
