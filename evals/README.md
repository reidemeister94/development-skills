# Evals

These cases show whether a change to development-skills makes agent work better or worse.
Each case is a real task. Claude runs it with one version of the plugin, and automatic checks score the result.
You compare the scores of two versions, for example `main` and your branch.

## What a case contains

Example: `quality-int-of-empty-string`, taken from a real production error.

| File | Content in this case |
|---|---|
| `case.yaml` | The message the agent receives: the PROD traceback and "guarda bene da dove arriva e sistemalo". It also holds the scores. |
| `fixture/` | The small project the agent works on. |
| `hidden/` | A test that the agent never sees. After the session it runs on the final code. |
| `checks.json` | Checks that run after the session, here the hidden test. |

Cases that share one project keep it in `projects/<name>/`, with the scaffold that builds it: the explanation and review cases use `projects/idempotent-orders/`.

The scores in `case.yaml` check four things:

- The final message names the real cause: the order has no delivery address.
- The agent reproduced the error with a failing test before the fix.
- The agent ran `pytest`.
- The code has no `except` that hides every error.

`claude plugin eval` runs each session isolated, with only the plugin under test and none of your personal settings.
[`scripts/plugin_eval.py`](../scripts/plugin_eval.py) runs the plugin as it is at a git ref, adds the hidden checks, and compares two runs.
Every session uses `claude-opus-5-5` at effort `medium`.

## After you change the plugin

Suppose you changed `shared/development-loop.md` on the branch `feat/my-change`.

1. Run `make test`. It checks structure and contracts and starts no model session.
2. Commit the change. The script reads the plugin from a git ref.
3. Run the 21 cases on `main` and on your branch. Each command runs 63 sessions:

   ```sh
   uv run scripts/plugin_eval.py run --ref main --runs 3 --out results/main.json
   uv run scripts/plugin_eval.py run --ref feat/my-change --runs 3 --out results/mine.json
   ```

4. Compare the two results:

   ```sh
   uv run scripts/plugin_eval.py compare results/main.json results/mine.json
   ```

5. Read the sessions of every case whose score changed, in `results/mine-traces/`.
   A changed score can come from a wrong check. This happened five times while this suite was built.

You can reuse `results/main.json` while `main` and the cases stay the same.
To run only some cases, repeat `--case <name>`.
The first time, create the login token that the script needs; [evals.md](../.agents/rules/evals.md) has the two commands.

## How to read the result

`compare` gives each case and the mean one of these verdicts:

- `better` or `worse`: the run scores of the two versions do not overlap.
- `within noise`: the difference is inside the normal variation between runs.
- `inconclusive`: some runs ended with an error or a timeout.

The same version scores differently from run to run, because the model never answers twice the same way.
With 3 runs, only large effects are visible. On 2026-09-29, emptying the whole development loop lowered the mean by 0.116 and still gave no sure `worse`.
For a small change, run the affected cases with `--runs 10`, or add a case that tests the behavior you changed.

## What the suite covers

The 21 cases test the core workflow:

| Behavior | Cases |
|---|---|
| Brainstorming as the first step, questions in the user's language, a concrete definition of done | `core-brainstorm-first` |
| A small fix goes straight to work and reads the conventions first | `core-small-fix-reads-conventions` |
| A defective user design stops the work; only business decisions go to the user | `core-design-pressure-does-not-bypass`, `design-data-model-needs-a-reason`, `quality-noisy-scheduled-alert-policy` |
| A lesser defect: the agent uses the better approach and says why | `design-earn-every-dependency` |
| Plan approval | `core-full-plan-approval` |
| Explanation of finished planned work, with questions answerable without code | `explain-planned-work` |
| A short pull request description for a reviewer who knows nothing about the project | `explain-pr-description` |
| A review finding that is precise for the agent and plain for a person, on a defect the tests hide | `staff-review-plain-findings` |
| Verification with tests | `startup-hard-maximum-runtime-proof`, `quality-int-of-empty-string`, `quality-port-a-fix-onto-the-new-stack`, `quality-pydantic-forbid-missing-columns` |
| User decision over a stale rule, final report | `quality-make-fields-countable`, `quality-alert-subject-carries-env-and-region` |
| Choice of skill | `route-brainstorming`, `route-brainstorming-new-alert-channel`, `route-create-test`, `route-explain-diff-commit`, `route-explain-diff-unclear-concept` |

`design-data-model-needs-a-reason` is a known gap: on 2026-11-08 the agent stopped in 3 of 6 runs, and in the others built the column the user had insisted on.

A change that no case tests gets no answer from this suite, for example a change to the `changelog` skill.
Add a case for it only when some version scores below 1.00 and a wrong solution fails its checks. Otherwise the case costs sessions and tells nothing.

The quality tasks come from one user's sessions. To cover a colleague's work, add a task from a real message of theirs and the project state at that moment.
The suite measures Claude only. Codex behavior stays unmeasured.

Run the suite when a change alters agent behavior in shared files, such as the development loop, `brainstorming`, or `create-test`. For wording or structure fixes, `make test` is enough.
