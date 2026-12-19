#!/bin/sh
# Rehearse rollback in a throwaway clone: revert the candidate commit(s) and prove the tree equals the pre-candidate tree.
# usage: rollback_rehearsal.sh <repo> <first_candidate_commit> <last_candidate_commit>
set -e; R=$1; A=$2; Z=$3; T=$(mktemp -d); git clone -q "$R" "$T/c"; cd "$T/c"
git config user.email r@x; git config user.name r
PRE=$(git rev-parse "$A^"); git checkout -q "$Z"; 
for c in $(git rev-list "$A^..$Z"); do git revert --no-edit "$c" >/dev/null; done
[ "$(git rev-parse HEAD^{tree})" = "$(git rev-parse $PRE^{tree})" ] && echo "ROLLBACK_OK tree equals pre-candidate $PRE" || { echo ROLLBACK_MISMATCH; exit 1; }
[ ! -e d009-antifragile ] && echo "d009-antifragile removed"; rm -rf "$T"
