#!/bin/sh
# One command, all five offline suites, from a clean tree. Exit nonzero on any failure. Offline fixtures only: native-observed 0.
set -u
cd "$(dirname "$0")/.." || exit 2
fail=0; total=0
for d in closed-loop goal-persistence domain-router wm-retrieval integration; do
  out=$( (cd "$d" && python3 -m pytest -q -p no:cacheprovider 2>&1) ); rc=$?
  n=$(printf '%s\n' "$out" | sed -n 's/^\([0-9][0-9]*\) passed.*/\1/p' | tail -1)
  echo "$d rc=$rc passed=${n:-0}"; total=$((total + ${n:-0})); [ $rc -eq 0 ] || fail=1
done
echo "TOTAL passed=$total fail=$fail"; exit $fail
