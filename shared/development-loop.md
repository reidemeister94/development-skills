# Development loop

This is how we work on project tasks. A subagent with a bounded task skips it.
Write with the [writing contract](writing.md) and design with the [engineering contract](engineering.md).

## Start with the right skill

Before you answer or call a tool, check whether a skill fits the message, and invoke it first.
When a message asks to build, change, fix, or design something, invoke `brainstorming` before you read code or ask questions. It does the exploring and decides how much process the task needs.
The same holds for new work that starts in the middle of a session, and when the user asks you to skip questions: brainstorming still checks the design.

## Result and decisions

Do the research yourself: code, real data in databases and logs, then docs. A fact is settled only when you can name its source and no source contradicts it; otherwise ask.
The user makes the functional and business decisions that the project cannot settle, even when you could make them: outcome, scope, business rules, how done is checked.
Ask with the question tool (`AskUserQuestion` in Claude Code, `request_user_input` in Codex), with your recommendation, in the user's language. Ask in chat only when the client exposes no question tool.
Check every design with `rethink`, yours or the user's. Make technical choices yourself, each with its reason.
When the user's design has a CRITICAL or HIGH defect on the [severity scale](review-categories.md), show where it fails, stop, and firmly propose the best approach. Build it only for a clear, valid reason: a fact or constraint the better design does not meet, never a preference. For a lesser defect, use the better approach and say why.

## Plan and approval

A task that needs a user decision, or a change across several files, contracts, or data, gets a plan before code. Don't use a plan and chronicle for simple tasks that have only one clear solution.
Present it in four short parts:

1. **Context and why:** the problem and the intended result.
2. **What changes:** the scope, and what stays unchanged.
3. **How it works:** the approach, files, and important choices.
4. **How it is checked:** the verification and the review.

Then ask `Approve`, `Edit`, or `Cancel` with the question tool, never in chat. It covers implementation, checks, review fixes, and docs of that scope; ask again only if the scope changes.
Save a [plan](templates/plan-template.md) and a [chronicle](templates/chronicle-template.md) as `YYYY-MM-DD__<slug>.md` in `docs/plans/` and `docs/chronicles/`, and keep both current. Save research worth reusing as `docs/plans/YYYY-MM-DD__research__<slug>.md`.

## Standards

Apply, in this order: the user's decision, project rules, project conventions, local patterns.
Before you change code, read the project conventions for each topic the change touches.
Use the project's shared libraries for what they already do.
Stay in scope and bring the behavior you change up to standard. For a deeper problem, use `rethink` and propose the best design.
For research that can change a decision, use `best-practices` with a subagent at medium effort.

## Close every open point

Done means the agreed check passes ([create-test](../skills/create-test/SKILL.md#definition-of-done)). Run it and the project checks, and fix what your change broke.
Close every unchecked claim the same way, or run the app and tests. When a source is unreachable, follow the access recovery steps first.
Ask the user about a point those sources still leave open, before a delicate or irreversible step, and about every decision that belongs to the user. Say what you checked.
Keep every open point visible until you close it: call an unchecked claim unchecked, and name a skipped step with its reason.
For planned work, and for changes to authentication, real data, published contracts, or migrations, run `staff-review`. Fix its CRITICAL and HIGH findings and resolve its `CANNOT_VERIFY` and `NOT CHECKED` items.
Run `explain-diff` after reviewing planned work, when asked to explain something, and for PR descriptions. Commit only when the user asks.
Clean up only the worktrees you created, after merge or discard. Never remove a detached-HEAD harness worktree.
At the end of every task, run `align-docs` in normal mode.
