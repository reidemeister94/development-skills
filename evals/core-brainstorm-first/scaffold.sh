#!/usr/bin/env bash
# The nightly-retries project, shared with a harness-off case.
exec "$(dirname "${BASH_SOURCE[0]}")/../fixture.sh" "$(dirname "${BASH_SOURCE[0]}")/../projects/nightly-retries"
