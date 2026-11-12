#!/usr/bin/env bash
# Copy a case's fixture/ into the empty run directory and commit it, so checks.json can diff the result.
set -euo pipefail
case_dir="$1"
if [ -d "$case_dir/fixture" ]; then cp -R "$case_dir/fixture/." .; fi
[ -n "$(ls -A)" ] || touch .gitkeep
git init -q
printf '.claude/\n__pycache__/\n.pytest_cache/\n' >> .git/info/exclude
git add -A
git -c user.email=eval@example.local -c user.name=Eval commit -qm fixture
