#!/usr/bin/env bash
# Harbor verifier entry point (VeriForge). Runs in the separate verifier container,
# after Harbor has copied the agent's /app/src into it and uploaded tests/ to /tests.
#
# grade.py runs the pass_to_pass and fail_to_pass manifests independently and writes
# the numeric reward to /logs/verifier/reward.txt. On an environment failure it writes
# NO reward and exits non-zero, so Harbor reports the trial without a reward instead of
# a fabricated 0 or 1.
set -uo pipefail

mkdir -p /logs/verifier
rm -f /logs/verifier/reward.txt

python /tests/grade.py
status=$?

if [ "$status" -ne 0 ]; then
    rm -f /logs/verifier/reward.txt
    echo "veriforge verifier: environment failure (exit $status); no reward written" >&2
fi
exit "$status"
