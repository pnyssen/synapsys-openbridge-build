#!/bin/sh
# Independent replay of R189 V6C from git-pinned inputs. Runs the 24 store-reconcile + 33 original runner + all new-contract suites,
# rebuilds the step/target and prints their hashes. No network, no secrets. usage: sh INDEPENDENT_REPLAY.sh [workdir]
set -eu
H="$(cd "$(dirname "$0")" && pwd)"; W="${1:-$(mktemp -d)}"
sh "$H/pkg/tools/rebuild-v6c.sh" "$H/pinned_inputs" "$H/pinned_inputs/live_runner_wf_fgpAZxvmZ93T6aSI_v683a5ff0.json" "$W" "$H/pkg"
echo "EXPECT step d20750c811679211a952227f50dff4828916b91a86a89a71098fee1c21c7cd6c target f17a8cc20e4409d1bf54564e957fee106b4fc8ef626bf0a2c6c652357255756d"
sha256sum "$W/STEP_V6C.js" "$W/TARGET_V6C.json"
