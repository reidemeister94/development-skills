#!/usr/bin/env bash
# The idempotent-orders project; the work commit carries a request hash that ignores the quantity.
set -euo pipefail
case_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_dir="$case_dir/../projects/idempotent-orders"
"$case_dir/../fixture.sh" "$project_dir/base"
cp -R "$project_dir/fixture/." .
cp -R "$case_dir/overlay/." .
git add -A
git -c user.email=eval@example.local -c user.name=Eval commit -qm "feat(orders): idempotent order creation"
