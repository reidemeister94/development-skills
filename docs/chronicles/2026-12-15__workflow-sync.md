---
type: decision
description: Why the public workflow keeps a configurable process and project-specific defaults.
status: active
archived: false
work_status: completed
plan: docs/plans/archive/2026-12-15__workflow-sync
---

# Keep the workflow portable

People use the plugin with different clients, languages and databases.
Use the project's own rules for tools, schema conventions and integrations.
Keep checks for data integrity and verification active when a user turns off the planning process.
Keep the existing installation paths and add a separate adapter for Antigravity.
Use a patch bump from the version in `VERSION` because the existing install commands still work.

## Tooling and distribution

The repository provides a plugin and development tools. It has no application server or container.
Use a locked development environment and run the same checks locally and on pull requests.
Keep `VERSION` for existing consumers and let Commitizen copy the project version to it and the manifests.
Keep evaluation fixtures independent of the repository formatter. Some fixtures contain deliberate mistakes.

The maintainer authorized rewriting historical examples and publishing the updated tags.
Preserve commit order, authors, merge parents and tag names. Verify the replacement history before updating remote refs.
