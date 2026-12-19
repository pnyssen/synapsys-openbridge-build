#!/usr/bin/env bash
# Replays the preserved v2 runner (14), the v3 runner (36) AND the v3.1 targeted runner against task277_host_intervention_v3_1.sh.
# Usage: bash run_all_v31.sh <ABSOLUTE path to task277_host_intervention_v3_1.sh> <synapsys_v20_cumulative_20261217.zip> <t0_collect_v2.sh>
H=$(cd "$(dirname "$0")" && pwd); rc=0
echo "== v2 runner (14) =="; bash "$H/run_regression.sh" "$@" || rc=1
echo "== v3 runner (36) =="; bash "$H/run_regression_v3.sh" "$@" || rc=1
echo "== v3.1 runner =="; bash "$H/run_regression_v31.sh" "$@" || rc=1
[ $rc = 0 ] && echo "RUN_ALL_V31: ALL PASS" || echo "RUN_ALL_V31: FAILURES"; exit $rc
