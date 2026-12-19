#!/bin/sh
# D009 independent retest runner. Usage: sh RUN_RETEST.sh <path to d009-antifragile at the pinned commit> [old_tree_dir_at_633f43b...]
# Python 3 stdlib only (python3 -I). Node 22 is needed only for test_conformance. Mutation runs use disposable copies, never your checkout.
set -u; T=${1:?path to d009-antifragile}; OLD=${2:-}; cd "$T" || exit 2
echo "== 1 manifest verification (every file, full SHA-256)"; python3 -I retest_package/verify_manifest.py . || { echo MANIFEST_FAIL; exit 3; }
echo "== 2 suites as current user ($(id -un))"
for t in test_incident_regression test_wiring test_contract_binding test_d009_defects test_operational test_return_consumer test_conformance test_safe_mutate test_preservation test_retest_corrections; do
  printf "%s: " $t; python3 -I tests/$t.py 2>&1 | grep -E "^(Ran|OK|FAILED)" | tr '\n' ' '; echo; done
echo "== 3 non-root (needs root to drop privilege; skipped otherwise)"
if [ "$(id -u)" = 0 ] && command -v setpriv >/dev/null; then
  chmod -R a+rX . 2>/dev/null
  for t in test_retest_corrections test_operational test_d009_defects test_contract_binding test_safe_mutate test_return_consumer; do
    printf "%s(uid65534): " $t; setpriv --reuid=65534 --regid=65534 --clear-groups env HOME=/tmp python3 -I tests/$t.py 2>&1 | grep -E "^(Ran|OK|FAILED)" | tr '\n' ' '; echo; done
else echo "SKIPPED_NOT_ROOT_OR_NO_SETPRIV"; fi
echo "== 4 weakness reproduction on the new tree (expect WEAKNESSES_PRESENT=0/6)"; python3 -I repro_weaknesses.py "$T" | tail -8
if [ -n "$OLD" ]; then echo "== 5 same script on the SUPPLEMENT04 tree 633f43b (expect 6/6)"; python3 -I repro_weaknesses.py "$OLD" | tail -8; fi
echo "== 6 mutation logic run (disposable copies; needs FETCHED dir of the four incident files, see README)"
[ -n "${FETCHED:-}" ] && sh run_mutants_v3.sh 2>&1 | grep -E "killed|survived|source_unchanged" || echo "SKIPPED_FETCHED_NOT_SET (suites above are sufficient for local-execution level)"
