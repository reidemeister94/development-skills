---
paths:
  - "evals/**"
  - "scripts/plugin_eval.py"
  - "tests/test_eval_cases.py"
  - "tests/test_plugin_eval.py"
---

# Plugin evaluations

Use local tests for scripts, hooks, packaging and links.
Add a model case for a behavior a deterministic test cannot observe.
Follow the [evaluation guide](../../evals/README.md) for costs, commands and verdicts.

## Design a case

Put the prompt, tags, limits and graders in `evals/<name>/case.yaml`.
Choose `routing` to test skill selection or `workflow` for a task. Add `quality` for outcome checks.
A routing case allows only `Skill` and at most two turns, as [the case tests](../../tests/test_eval_cases.py) require.
Use one criterion per grader. For model grading, explain both PASS and FAIL.
Check the result directly unless using a particular tool is the requirement.

The scaffold builds the starting project from `fixture/` or a shared project in `evals/projects/`.
Keep hidden tests in `hidden/`. Put their commands and trace checks in `checks.json`.
See [the supported keys](../../tests/test_eval_cases.py) and [the paging example](../../evals/core-small-fix-goes-straight/checks.json).
For new command checks, include a passing `reference/good.patch` and a failing `bad-<check>.patch` for each check.
A bad patch should fail only the named check. Keep these diffs out of automatic whitespace cleanup.

## Local login

Claude evaluations use a temporary home. On macOS, run `claude setup-token` and save the token at the prompt from this command.

```sh
security add-generic-password -a "$USER" -s claude-plugin-eval -w
```

Never put the token in a file, command argument or log.
Cached runs live under `~/.cache/development-skills-plugin-eval/`.
Review the cases, client, session count and budget before requesting approval.
Get explicit authorization before paid runs, uncapped CLI runs or rejudging.
