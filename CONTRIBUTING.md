# Contributing to Development Skills

Open an issue before substantial work. Describe a task, what happened and what should have happened.
Remove credentials, personal information and private project details from examples.

## Set up a checkout

Install [uv](https://docs.astral.sh/uv/), Git, Bash and Make. Run these commands from the repository root.

```sh
make install
make check
```

`make install` creates the environment from [uv.lock](uv.lock) and installs the pre-commit and commit-msg hooks.
[.python-version](.python-version) selects Python for development. The plugin itself is distributed through the clients.
`make check` runs Ruff, ty, workflow checks, documentation checks and automated tests. It starts no paid model sessions.
With `agy` installed, the tests also validate a temporary Antigravity build.

## Choose a check

| Change | Command | What it checks |
|---|---|---|
| Skill instructions or links | `uv run --frozen python scripts/check_docs.py .` | Local links and document lifecycle. |
| Workflow hooks | `uv run --frozen pytest tests/test_hooks.py tests/test_antigravity.py` | Hook events, settings, schema checks and client behavior. |
| Eval runner or fixtures | `uv run --frozen pytest tests/test_plugin_eval.py tests/test_eval_cases.py` | Scoring, fixture setup and reference solutions. |
| Plugin package | `claude plugin validate .` | Claude Code manifest and discovered components. |
| Dependencies | `make lock` then `make install` | Refresh the lock and install the new environment. |
| Before opening a pull request | `make check` then `uv run --frozen pre-commit run --all-files` | Full local checks and Git hooks. |

Run `make help` for coverage, dependency audits and release commands.
See [evaluations](evals/README.md) before running paid comparisons.

## Add or change a skill

1. Put the skill in `skills/<name>/SKILL.md`. Match its frontmatter name to the folder.
2. Describe the request that should select it. Explain how it differs from nearby skills.
3. Link shared rules instead of copying them. Put optional detail in `references/`.
4. Add an entry to the [guide](docs/GUIDE.md#skills). Document a manual fallback for new hooks.
5. Test scripts directly. For behavior that depends on a model, provide a case showing the failure.

Follow the [authoring rules](shared/skill-authoring.md) and [development loop](shared/development-loop.md).
Keep language and framework conventions in the projects that use the plugin.

## Submit a change

Keep one concern per pull request. Describe the user-visible result, the cause and how you checked it.
Include the limits of your tests. Keep generated traces and local settings out of commits.
Use a Conventional Commit subject such as `fix: preserve filters when switching tabs`.
Release maintainers can follow the [packaging guide](.agents/rules/plugin-packaging.md).
