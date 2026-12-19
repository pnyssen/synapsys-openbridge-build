#!/bin/sh
# Runs the four suites on every mutant, in disposable copies, with source-integrity proof. Never mutates the source.
set -e; D=$(cd "$(dirname "$0")" && pwd)
LIVE=0 FETCHED=${FETCHED:?set FETCHED to a dir holding verified copies of A,B,C,E} \
python3 "$D/safe_mutate.py" "$D" "$D/mutations_d009_v1.json" --report "${REPORT:-/tmp/safe_mutate_report.json}" -- \
  sh -c 'for t in test_incident_regression test_wiring test_contract_binding test_d009_defects; do python3 -I tests/$t.py || exit 1; done'
