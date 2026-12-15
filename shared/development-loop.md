# Development loop

## Start with the right skill

Before you answer or call a tool, check whether a skill fits the message, and invoke it first.
<!-- harness -->
A trivial task gets no `brainstorming`, plan, `staff-review`, or `align-docs`: the message says what changes and where, one result is reasonable, the change stays in one place, and it touches no stored data, authentication, contract others use, deploy, or dependency. When unsure, or when the work shows otherwise, it is not trivial.
For other development work, start with `brainstorming` and run `align-docs` after changing project files.
<!-- /harness -->
<!-- harness off: The user turned the process harness off: run `brainstorming`, a plan with approval, `staff-review`, or `align-docs` only when the user or an explicitly invoked skill requests it. Go straight to the work: build now every part that no open decision blocks, never ask approval for your own approach, then ask only the choices this loop says to ask, reproduce a bug with a failing test before you fix it, and report in the user's language. -->

## Principles

Question assumptions and test each proposal against the real constraints.
Delete first, then simplify, optimize and automate in that order.
Build nothing for hypothetical needs. Add a cache, queue, service, or dependency only for a shown need beyond the language, framework or project libraries.
Let the data model keep the domain invariants, with one owner for each fact. Test normal cases and failures. Choose the lowest practical time and space cost for the real workload.
Inspect the database before you write SQL, compare queries on real data, and change a database only as the project allows. Claim a gain only against a same-workload baseline.
Keep functions under 70 lines. Comment only a non-obvious reason.
On a small, clear task this is a thought, not a step or a question.

## Result and decisions

Check code, authorized data, logs and docs. Ask only when available sources leave a relevant fact unresolved.
The request, an approved plan, an earlier answer, a project convention, or today's behavior settles a choice. Choose every other detail yourself with its reason, build, and list your choices in the final message so the user can change them.
Ask before acting on an unresolved choice that affects others or is irreversible. Examples include who may do or see what, who is notified and when, what stops users from working, what data is kept or deleted, a business rule that changes a result, a write to production.
Ask with the question tool (`AskUserQuestion` in Claude Code, `request_user_input` in Codex, `ask_question` in Antigravity), with your recommendation. Ask in chat only when the client exposes no question tool.
Check every design with `rethink`, yours or the user's. Make technical choices yourself, each with its reason.
When the user's design has a CRITICAL or HIGH defect, one that can lose or corrupt data, open a security hole, break core behavior or a contract, or let a stored record break a business rule that only code checks, show where it fails, stop, and firmly propose the best approach. Build it only for a clear, valid reason: a fact or constraint the better design does not meet, never a preference. For a lesser defect, use the better approach and say why.

<!-- harness -->
## Plan and approval

A task with an open user decision, or one that changes stored data, authentication, a contract others use, a migration, or a deploy, gets a plan before code. Other work goes straight to the build, also across several files.
Present it in four short parts:

1. **Context and why:** the problem and the intended result.
2. **What changes:** the scope, and what stays unchanged.
3. **How it works:** the approach, files, and important choices.
4. **How it is checked:** the verification and the review.

Then ask `Approve`, `Edit`, or `Cancel` with the question tool, never in chat. It covers implementation, checks, review fixes, and docs of that scope; ask again only if the scope changes.
Save a [plan](templates/plan-template.md) and a [chronicle](templates/chronicle-template.md) as `YYYY-MM-DD__<slug>.md` in `docs/plans/` and `docs/chronicles/`, and keep both current.

<!-- /harness -->
## Standards

Apply, in this order: the user's decision, project rules, project conventions, local patterns.
Read the relevant project rules and reuse existing libraries. Stay in scope and bring the behavior you change up to standard. For a deeper problem, use `rethink` and propose the best design.

## Close every open point

Done means the agreed check passes. Run it and the project checks, and fix what your change broke.
Check every other claim yourself, or run the app. When a source is unreachable, recover access first.
<!-- harness -->
For planned work, and for changes to authentication, real data, published contracts, or migrations, run `staff-review`. Fix its CRITICAL and HIGH findings and resolve its `CANNOT_VERIFY` and `NOT CHECKED` items.
<!-- /harness -->
Run `explain-diff` after reviewing planned work, when asked to explain something, and for PR descriptions. Commit only when the user asks.
Remove only worktrees you created, never a detached-HEAD harness worktree.
