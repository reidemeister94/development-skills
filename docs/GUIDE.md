---
type: guide
description: Detailed guide to the development workflow, persistent records, review, and plugin skills.
---

# Development Skills guide

The authoritative workflow is [`shared/development-loop.md`](../shared/development-loop.md).
This guide explains how its parts fit together.

## Follow a change

Take the [nightly job](../evals/projects/nightly-retries/fixture/src/jobs/nightly.py).
It sends an order confirmation to a partner. The partner may accept an order before the client times out.
A blind retry could send the same order twice.

With the [default workflow](../README.md#adjust-the-workflow), the agent checks the caller and the partner contract first.
If the partner can identify a repeated request, the agent can use that mechanism.
Otherwise it asks which operations are safe to retry and recommends leaving ambiguous submissions alone.

1. `brainstorming` checks the design and decides whether the change needs a plan.
2. The agent presents the goal, scope, approach and verification. Choose `Approve`, `Edit` or `Cancel`.
3. After approval, the agent records the work in `docs/plans/YYYY-MM-DD__<slug>.md`.
   The matching record in `docs/chronicles/` explains why the design protects against duplicate orders.
4. The agent tests both a recoverable failure and a timeout after the partner accepted the order.
5. The reviewer checks the diff against the request. The final report explains the observable result and any limits.

Approval covers the agreed scope. Publishing, production writes and destructive operations retain their own authorization rules.
For a [local page-size fix](../evals/core-small-fix-goes-straight/case.yaml), the agent can go straight to the fix and tests.
A change spanning several files can also proceed directly when no [plan trigger](../shared/development-loop.md#plan-and-approval) applies.

## Choose the right check

| Problem | Useful evidence |
|---|---|
| A bug | Reproduce it through the failing entry point. The same test passes after the fix. |
| A refactor | Compare the original and revised behavior on the same inputs, including failures. |
| A faster implementation | Measure both versions on the same representative workload. |
| A schema change | Try valid and invalid records on the target database engine. Check migrations against existing records. |

The [reviewer](../agents/staff-reviewer.md) first reads the request and sketches a solution independently.
It identifies missing or extra behavior separately from defects.
Critical and high severity findings require fixes. The main agent verifies unresolved claims before reporting.
See the [severity definitions](../agents/staff-reviewer.md#severity-and-evidence) for examples.

## Run a longer task

Choose `refactor-loop` to preserve behavior or `evolve-loop` to improve an agreed outcome.
In Claude Code or the Antigravity CLI, start with `/goal /refactor-loop <focus>`.
In Codex, invoke `$refactor-loop`. The agent creates a goal after agreeing on the checks.
These loops can commit verified changes on their own branch. They stop before pushing, merging or writing to production.
Read the [limits](../shared/unattended-runs.md) before starting.

## Skills

| Skill | Purpose |
|---|---|
| `using-development-skills` | Route work through the development loop. |
| `brainstorming` | Decide what non-trivial work needs before implementation. |
| `data-modeling` | Check relationships, constraints, imports and migrations against real examples. |
| `harness` | Show or change the workflow setting for the user or project. |
| `expert` | Ask a fresh subagent to assess a difficult technical choice. |
| `progress` | Summarize completed work, gaps and next steps. |
| `create-artifact` | Explain a proposal through examples and diagrams. |
| `create-test` | Design or implement regression proof. |
| `explain-diff` | Transfer the change's behavior, reasons, and limits. |
| `staff-review` | Run an independent specification and quality review. |
| `roast-my-code` | Present the same factual review with aggressive humor. |
| `align-standards` | Audit a project against its standards, then apply selected changes while preserving behavior. |
| `refactor-loop` | Refactor autonomously while preserving observable behavior. |
| `evolve-loop` | Develop evidence-backed improvements that can change behavior. |
| `simplify-stuff` | Remove content that carries no useful behavior or knowledge. |
| `rethink` | Rebuild a weak proposal from first principles. |
| `align-docs` | Repair documentation owners, routes, metadata, and lifecycle. |
| `changelog` | Add or derive Keep a Changelog entries. |
| `commit` | Create a requested Conventional Commit from staged changes. |
| `handoff` | Create a temporary, self-contained session handoff. |
| `resolve-merge` | Resolve merge or rebase conflicts safely. |
| `wrap-up-branch` | Test, review, document, and merge a finished branch after confirmation. |
| `best-practices` | Research current choices with primary evidence. |
| `ai-agent-bench` | Compare Claude Code, Codex and Antigravity on the same code task. |
| `phone-a-friend` | Get a cross-model, read-only second opinion. |
| `plugin-feedback` | Capture or assess evidence-backed plugin improvements. |
| `bro` | Restate technical text in plain language. |
| `update-deps` | Update Python dependencies or pre-commit hooks without changing pin style. |

## Work without hooks

1. Read the [development loop](../shared/development-loop.md) and [writing rules](../shared/writing.md) at startup.
   Check the [harness setting](../skills/harness/SKILL.md) and pass design principles to independent agents.
2. Use `brainstorming` when the loop requires it. Load `data-modeling` before changing stored records or schemas.
3. Keep the approved scope and run the project's own [formatters](../.agents/rules/formatting-hooks.md) and tests.
4. Ask for review when required. Run `align-docs` after non-trivial edits.
   Use `align-docs --clean` only for an intentional repository-wide documentation pass.

In zsh, quote wildcards and arguments beginning with `=`.
The [zsh hook](../hooks/zsh-options) adjusts these options for Claude Code commands when available.

Find repository rules and release instructions in the [documentation map](ATLAS.md).
