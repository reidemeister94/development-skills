# Development Skills

**Development Skills helps you ship reliable code with less back-and-forth.**

It gives Claude Code, Codex and Antigravity a consistent workflow from design through testing and code review.
Your agent follows your project's conventions, flags risky decisions early and shows you how it verified the result.

[Install](#install) · [Adjust the workflow](#adjust-the-workflow) · [Skill guide](docs/GUIDE.md#skills) · [Contribute](CONTRIBUTING.md)

## Install

### Claude Code

Run these commands in Claude Code.

```text
/plugin marketplace add reidemeister94/development-skills
/plugin install development-skills@development-skills
```

### Codex

Run this command in a terminal.

```sh
codex plugin marketplace add reidemeister94/development-skills
```

Open `/plugins` in Codex and install `development-skills`. Review the hooks before trusting them.

### Antigravity

From a checkout of this repository, run the installer with [uv](https://docs.astral.sh/uv/) and `agy` available.

```sh
uv run scripts/build_antigravity.py
```

The installer builds a separate copy, adapts the reviewer and hooks, validates it and calls `agy plugin install`.
To inspect the files first, use `--build <output-directory>` with an unused destination outside the repository.

### Check the installation

Start a new session. Ask for the current harness setting using the command for your client.
The reply should identify the active setting and the file that supplied it, or say it used the default.

| Client | Check the setting | Review a branch |
|---|---|---|
| Claude Code | `/development-skills:harness status` | `/development-skills:staff-review` |
| Codex | `$harness status` | `$staff-review` |
| Antigravity | `/harness status` | `/staff-review` |

## Adjust the workflow

The harness controls automatic brainstorming, plan approval, independent review and documentation updates.
It starts **on**. A clear local fix skips these steps.
Other development work starts with `brainstorming` to check the design and resolve uncertainty.

The agent asks for a plan before changing stored data, authentication, shared contracts, migrations or deployments.
It also asks when an unresolved choice affects other people or cannot be undone.
Choose `Approve`, `Edit` or `Cancel`. Approval covers implementation, verification, review fixes and the affected docs.
[The guide](docs/GUIDE.md#follow-a-change) shows where the plan and decisions go.

To change your default, replace `status` with `off` or `on`.
Add `--project` to change only the current repository. For example, in Codex use `$harness off --project`.
Start a new session after changing the setting.

| File | Applies to |
|---|---|
| `.agents/development-skills.conf` at the Git root | This project. Commit the file to share the setting. |
| `~/.agents/development-skills.conf` | Your other projects. |

Each file holds one line, `harness=on` or `harness=off`. The project file wins. Invalid settings select `on`.
With the harness off, you can still request individual skills.
Project permissions, data integrity checks and verification still apply.

## Find a skill

| Goal | Start with |
|---|---|
| Design a change or challenge a proposal | [brainstorming](skills/brainstorming/SKILL.md), [rethink](skills/rethink/SKILL.md), [expert](skills/expert/SKILL.md) |
| Design a schema or prove a fix | [data-modeling](skills/data-modeling/SKILL.md), [create-test](skills/create-test/SKILL.md) |
| Understand a diff or explain a workflow | [explain-diff](skills/explain-diff/SKILL.md), [create-artifact](skills/create-artifact/SKILL.md) |
| Review code or update documentation | [staff-review](skills/staff-review/SKILL.md), [align-docs](skills/align-docs/SKILL.md) |
| Compare agents or two versions of this plugin | [ai-agent-bench](skills/ai-agent-bench/SKILL.md), [evaluation guide](evals/README.md) |

See the [complete skill list](docs/GUIDE.md#skills) for dependency updates, autonomous loops, handoffs and Git workflows.

## Hooks

Hooks are scripts that run at specific points in a session. Review [the scripts](hooks/) before enabling them.

| When | What the plugin does |
|---|---|
| Session starts | Loads the [workflow](shared/development-loop.md) and [writing rules](shared/writing.md). Claude Code loads writing rules as an output style. |
| A subagent starts | Supplies design principles and naming rules unless the subagent inherits them. |
| You send a prompt | Reminds the agent which language and workflow to use. |
| A tool tries to change a table | Requests [data modeling](skills/data-modeling/SKILL.md) before recognized schema writes. This reminder has a retry limit. |
| A tool edits a file | Runs a configured, available [formatter](.agents/rules/formatting-hooks.md). |
| You approve a Claude Code plan | Continues the approved work. |
| A task ends | Reminds the agent to check affected docs after background work finishes. |

If hooks are unavailable, follow the [manual steps](docs/GUIDE.md#work-without-hooks).
See the [Codex](skills/using-development-skills/references/codex-tools.md) and [Antigravity](skills/using-development-skills/references/antigravity-tools.md) tool maps for client differences.

## Contribute

Read [CONTRIBUTING.md](CONTRIBUTING.md) to set up a local checkout and run the checks without paid model sessions.
See the [changelog](CHANGELOG.md) for release notes.

Inspired by Jesse Vincent's [superpowers](https://github.com/obra/superpowers). Distributed under the [MIT license](LICENSE).
