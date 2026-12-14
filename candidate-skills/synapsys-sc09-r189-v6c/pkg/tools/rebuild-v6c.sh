#!/bin/sh
# Re-performs the whole R189 V6C build from the PINNED originals and runs every test.
# usage: rebuild-v6c.sh <inputs_dir> <live_wf.json> <work_dir> <pkg_dir>
#  <inputs_dir> : prestep.js module.json replay.json modules/ (D007-recovered pinned inputs)
#  <live_wf.json>: live prestate export of runner fgpAZxvmZ93T6aSI (versionId 683a5ff0-7784-40f9-a93e-02c2b302c166, inactive)
#  <pkg_dir>    : this package (tools/ tests/ and src/ with sc09-trusted-ports.cjs sc09-sshsig.cjs sc09-store-logcas.cjs)
set -eu
IN="$(cd "$1" && pwd)"; LIVE="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"; mkdir -p "$3"; W="$(cd "$3" && pwd)"; P="$(cd "$4" && pwd)"
mkdir -p "$W/build" "$W/patched" "$W/tests"
cp "$IN"/modules/*.cjs "$W/build/"
node "$P/tools/patch-modules-v6c.cjs" "$IN/modules/sc09-native-runner.cjs" "$IN/modules/sc09-fixture-session-v3.cjs" "$W/patched"
cp "$W"/patched/*.cjs "$W/build/"
cp "$P"/src/sc09-trusted-ports.cjs "$P"/src/sc09-sshsig.cjs "$P"/src/sc09-store-logcas.cjs "$W/build/"
node "$P/tools/assemble-r189-v6c.cjs" "$IN/prestep.js" "$IN/module.json" "$IN/replay.json" "$W/build" "$W/STEP_V6C.js"
node "$P/tools/build-workflow-target-v6c.cjs" "$LIVE" "$IN/replay.json" "$W/STEP_V6C.js" "$W/TARGET_V6C.json" "$W/DELTA_V6C.json"
cp "$W"/build/*.cjs "$W/tests/"; cp "$P"/tests/*.cjs "$P"/src/sc09-store-logcas.cjs "$W/tests/"; cp "$W/TARGET_V6C.json" "$W/tests/"
cd "$W/tests"
node test-authority-v6c.cjs | tail -2
node test-ports.cjs | tail -2
node test-composed-step.cjs TARGET_V6C.json | tail -2
node test-store-reconcile.cjs ./sc09-store-logcas.cjs ./sc09-reconcile.cjs | tail -3
# legacy suites (reconciled harness)
mkdir -p ../legacy ../legacy_ledger
node "$P/tools/patch-legacy-tests-v6c.cjs" "$IN/legacy/test-runner.cjs" "$IN/legacy/test-fixture-session-v3.cjs" ../legacy
cp "$W"/build/*.cjs ../legacy/
( cd ../legacy && node test-runner.cjs | grep -E '^# (tests|pass|fail)'; node test-fixture-session-v3.cjs | grep -E '^# (tests|pass|fail)' )
# legacy ledger-integration suite runs the fixed store through the legacy-IO shim (that suite's fake IO never adds an attempt marker)
cp "$W"/build/*.cjs ../legacy_ledger/; cp "$W/build/sc09-store-logcas.cjs" ../legacy_ledger/store-fixed.cjs
printf "%s\n" "'use strict';" "const S = require('./store-fixed.cjs');" "module.exports = { ...S, createLogStore: (io, dir) => S.createLogStore(io, dir, { requireAttemptMarker: false }) };" > ../legacy_ledger/sc09-store-logcas.cjs
cp "$IN/legacy/test-v3-ledger-integration.cjs" ../legacy_ledger/
( cd ../legacy_ledger && node test-v3-ledger-integration.cjs | grep -E '^# (tests|pass|fail)' )
sha256sum "$W/STEP_V6C.js" "$W/TARGET_V6C.json" "$W/DELTA_V6C.json" "$W"/build/*.cjs