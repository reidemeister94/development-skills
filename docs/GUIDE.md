---
type: guide
description: Detailed guide to the development workflow, persistent records, review, and plugin skills.
---

# Development Skills guide

The authoritative workflow is [`shared/development-loop.md`](../shared/development-loop.md).
This guide explains how its parts fit together.

## Task sizing

```mermaid
flowchart TD
    T["Request to build, change, fix, or design"] --> B["brainstorming"]
    B --> C{"Open decisions, or a change across several files, contracts, or data?"}
    C -->|No| D["Do the work, run the agreed check, report"]
    C -->|Yes| E["Explore, ask the user's decisions, check the design with rethink"]
    E --> P["Present the plan in four parts"]
    P --> A{"Approve, Edit, or Cancel"}
    A -->|Approve| F["Implement, verify, review, explain, align docs"]
    A -->|Edit| E
```

A small, clear task with one obvious solution goes straight to work, with no plan and no chronicle.
A task that needs a user decision, or a change across several files, contracts, or data, gets a plan before code.
Authentication, real data, published contracts, and migrations always get an independent review.

## Decisions

The agent does the research itself: code, real data in databases and logs, then docs.
A fact is settled only when the agent can name its source and no source contradicts it.

The user makes the functional and business decisions the project cannot settle: outcome, scope, business rules, and how done is checked.
The agent makes the technical choices, each with its reason, and checks every design with `rethink`.
When the user's design has a CRITICAL or HIGH defect, the agent shows where it fails, stops, and proposes the better design.

## Plan approval

The agent presents the plan in four short parts: context and why, what changes, how it works, and how it is checked.
The user selects `Approve`, `Edit`, or `Cancel` in the question tool.
Approval covers the planned implementation, checks, required review fixes, explanation, and documentation alignment.
The agent asks again only when the scope changes.

A planning, review, or audit request does not authorize implementation.
Protected branches, releases, tags, publishing, production changes, and destructive actions keep their own approval rules.

Planned work creates paired files:

```text
docs/plans/2026-09-19__cache-policy.md
docs/chronicles/2026-09-19__cache-policy.md
```

The plan records the result, design, exact paths, work items, checks, and current step.
The chronicle records the request, decision reasons, rejected alternatives, and useful failed approaches.

The plan links the chronicle instead of duplicating its rationale.
The chronicle links the plan instead of storing execution status.
[`shared/documentation.md`](../shared/documentation.md) defines metadata, lifecycle, and archive rules.

## Proof

`create-test` starts from externally observable behavior.
It prefers black-box and integration proof over mocks and internal call assertions.

New behavior normally starts with a focused failing test.
A refactor starts with a passing characterization baseline and keeps it passing.
A large refactor or behavior change passes a regression gate against a trusted reference version before merge.
A performance claim needs comparable measurements before and after the change.
For an autonomous loop, agree on a proven regression gate and the definition of done before starting.

Every report states what the evidence proves and what remains unchecked.

## Independent review

`staff-review` sends the diff and evidence to a clean-context `staff-reviewer`.
The reviewer reads the change before the requirements and supplied conclusions.

It returns separate verdicts:

- Specification: `MISSING`, `EXTRA`, or `CANNOT_VERIFY`.
- Quality: findings ranked with [`shared/review-categories.md`](../shared/review-categories.md).

Required specification fixes and CRITICAL or HIGH quality findings block completion.
MEDIUM and LOW findings remain visible for the author to decide.

## Skills

| Skill | Purpose |
|---|---|
| `using-development-skills` | Route work through the development loop. |
| `brainstorming` | Size every task and settle its decisions before code. |
| `create-test` | Design or implement regression proof. |
| `explain-diff` | Transfer the change's behavior, reasons, and limits. |
| `staff-review` | Run an independent specification and quality review. |
| `roast-my-code` | Present the same factual review with aggressive humor. |
| `align-standards` | Audit a project against its standards, then apply selected behavior-preserving tranches. |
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
| `ai-agent-bench` | Compare Claude Code and Codex on the same code task. |
| `phone-a-friend` | Get a cross-model, read-only second opinion. |
| `plugin-feedback` | Capture or assess evidence-backed plugin improvements. |
| `bro` | Restate technical text in plain language. |
| `update-deps` | Update Python dependencies or pre-commit hooks without changing pin style. |

## Hooks

`session-start` injects the development loop, and for Codex also the writing contract.
`user-prompt` reminds the agent to start new work with `brainstorming`.
`auto-format` runs a formatter when one is available.
`plan-approved` records that the current plan already has approval.

Hooks provide convenience and context. Project checks remain authoritative.

## Repository layout

```text
skills/       Task-specific workflows.
agents/       The clean-context staff reviewer.
shared/       Canonical workflow, engineering, writing, and documentation contracts.
hooks/        Session, formatting, and approval hooks.
evals/        Native `claude plugin eval` cases.
scripts/      Repository checks and the eval runner.
tests/        Tests for the scripts and eval cases.
```

The plugin stays language-agnostic.
Target repositories own their language, framework, architecture, and operational conventions.
