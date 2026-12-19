#!/usr/bin/env bash
# Replays the preserved v2 runner (14 scenarios, byte-identical to v2) AND the new v3 coverage against the v3 script.
# Usage: bash run_all.sh <ABSOLUTE path to task277_host_intervention_v3.sh> <synapsys_v20_cumulative_20261217.zip> <t0_collect_v2.sh>
H=$(cd "$(dirname "$0")" && pwd); rc=0
echo "== existing v2 runner (14) =="; bash "$H/run_regression.sh" "$@" || rc=1
echo "== new v3 runner =="; bash "$H/run_regression_v3.sh" "$@" || rc=1
[ $rc = 0 ] && echo "RUN_ALL: ALL PASS" || echo "RUN_ALL: FAILURES"; exit $rc
