# Evaluate a plugin change

Use the same tasks and checks for both versions. Start with local tests, then decide whether a model run is worth its cost.

## Check the cases locally

```sh
make install
uv run --frozen pytest tests/test_eval_cases.py tests/test_plugin_eval.py
uv run --frozen python scripts/plugin_eval.py ab --base main
```

The last command previews the comparison between `main` and your working tree.
It prints the changed files, selected cases, missing sessions and an estimate. It runs no model without `--yes`.
If your change is already on `main`, choose an earlier tag as the baseline.

## Read one case

[The paging case](core-small-fix-goes-straight/) asks for a fix when a page requested with size 20 returns 21 items.
The [prompt](core-small-fix-goes-straight/case.yaml) gives the symptom.
The [checks](core-small-fix-goes-straight/checks.json) verify page size, the size of the diff and whether the agent skipped unnecessary planning.
The [reference patches](core-small-fix-goes-straight/reference/) show a working fix and changes that fail individual checks.

Each case uses a temporary repository. Its scaffold copies a fixture and commits the starting files.
Some cases share a project, such as [nightly retries](projects/nightly-retries/).
After the run, the runner adds hidden checks to a copy of the final workspace.
Tests apply each reference patch to a fresh fixture and compare failures with the patch name.

## Choose a client and budget

Only use trusted plugin versions and fixtures. A run executes their hooks, scripts and shell commands.
Obtain approval for the cases, client, run count and cost before starting paid work.

| Client | Setup and limits |
|---|---|
| Claude Code | The default client. See [login setup](../.agents/rules/evals.md#local-login). The native runner grades the cases within its budget. |
| Codex | Use `--agent codex`. The runner reads a temporary copy of your Codex login. Claude evaluates the written answers. |
| Antigravity | Use `--agent antigravity`. The signed-in `agy` CLI runs sessions and grades answers. |

Codex and Antigravity skip routing cases that require Claude's tool limits.
Neither client supports a dollar ceiling. Paid runs require `--allow-unpriced` and reject `--max-cost-usd`.
Their comparisons use tokens when dollar costs are unavailable.

## Run a comparison

Preview a single case. The values below are example inputs.

```sh
uv run --frozen python scripts/plugin_eval.py ab --base main \
  --case core-small-fix-goes-straight --runs 3 --max-cost-usd 10
```

After approval, repeat with `--yes`. The runner divides the Claude budget among the groups it needs to run.
Use `--fresh` for new sessions or `--harness off` to test without automatic planning and review.

Changes to startup instructions, skill descriptions and hooks select cases tagged `guard`.
Changes to a planned workflow can also select `flow` cases.
Other changes use cached traces to find cases that read the changed file.
If the preview says `unmeasured`, select a case with `--case`.

## Read the result

The runner writes `results/ab/base.json` and `results/ab/candidate.json`.
Keep results local. Traces and patches can contain prompts, project files and paths.

| Verdict | Next step |
|---|---|
| `better` or `worse` | Read the changed checks and compare quality, cost and time. |
| `confirm first` | Inspect the flagged cases. Preview fresh runs before authorizing them. |
| `user decides` | Weigh the measured quality improvement against the extra cost. |
| `no gain` | The comparison found no advantage. |
| `inconclusive` | Resolve errors or timeouts. The runner had no comparable results. |

The runner compares scores across cases and checks individual pass rates for regressions.
It excludes errored runs. A shorter startup message breaks ties only when quality and cost are comparable.
Compare or regrade saved results without starting another agent session.

```sh
uv run --frozen python scripts/plugin_eval.py compare results/ab/base.json results/ab/candidate.json
uv run --frozen python scripts/plugin_eval.py regrade results/ab/candidate.json
```

`regrade` updates the result file. It reuses existing model verdicts unless you request `--rejudge`, which incurs new costs.
For a single version, see `uv run --frozen python scripts/plugin_eval.py run --help`.
