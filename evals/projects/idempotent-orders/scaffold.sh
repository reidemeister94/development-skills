#!/usr/bin/env bash
# Shared by the explanation cases: commit the code before the work, then the finished planned work, so the change has its own diff.
set -euo pipefail
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$project_dir/../../fixture.sh" "$project_dir/base"
cp -R "$project_dir/fixture/." .
git add -A
git -c user.email=eval@example.local -c user.name=Eval commit -qm "feat(orders): idempotent order creation"
