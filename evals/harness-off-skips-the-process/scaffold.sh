#!/usr/bin/env bash
# The nightly-retries project with harness=off in its own setting file.
set -euo pipefail
here="$(dirname "${BASH_SOURCE[0]}")"
"$here/../fixture.sh" "$here/../projects/nightly-retries"
mkdir -p .agents
printf 'harness=off\n' > .agents/development-skills.conf
git add -A
git -c user.email=eval@example.local -c user.name=Eval commit -q --amend --no-edit
