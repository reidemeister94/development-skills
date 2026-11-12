#!/usr/bin/env bash
# The idempotent-orders project, with its planned work in the last commit.
set -euo pipefail
"$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../projects/idempotent-orders/scaffold.sh"
