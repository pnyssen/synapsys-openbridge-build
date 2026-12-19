#!/bin/sh
# Mutation run for the SUPPLEMENT04 correction logic, disposable copies, source integrity proven by safe_mutate.py.
set -e; D=$(cd "$(dirname "$0")" && pwd)
LIVE=0 FETCHED=${FETCHED:?set FETCHED} python3 "$D/safe_mutate.py" "$D" "$D/mutations_d009_v3.json" --report "${REPORT:-/tmp/safe_mutate_report_v3.json}" -- \
  sh -c 'for t in test_retest_corrections test_operational test_return_consumer test_contract_binding test_d009_defects test_wiring; do python3 -I tests/$t.py >/dev/null 2>&1 || exit 1; done'
