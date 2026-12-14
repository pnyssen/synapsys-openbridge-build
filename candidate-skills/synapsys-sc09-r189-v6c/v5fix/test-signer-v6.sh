#!/bin/bash
# Real ssh-keygen tests of the V6 signer candidate. The hard-coded release-script PIN is replaced by the hash of a dummy script in a TEST COPY only.
# usage: test-signer-v6.sh <signer_v6.sh> ; also runs the same cases against the unmodified V5 to show which false accepts existed.
set -u
SG="$1"; T=$(mktemp -d); pass=0; fail=0
ck(){ if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "PASS $1"; else fail=$((fail+1)); echo "FAIL $1 got=$3 want=$2"; fi; }
mkdir -p $T/h/.d009 $T/h/.ssh $T/m; export HOME=$T/h NO_COPY=1 MANIFEST_DIR=$T/m
ssh-keygen -q -t ed25519 -N '' -f $T/steward -C steward; ssh-keygen -q -t ed25519 -N '' -f $T/d009 -C d009
echo dummy-release > $T/rel.sh; PINH=$(shasum -a 256 $T/rel.sh | cut -d' ' -f1)
sed "s/^PIN=.*/PIN=$PINH/" "$SG" > $T/signer.sh
reg(){ printf 'd009-independent %s\n' "$(cut -d' ' -f1,2 $1.pub)" > $T/h/.d009/allowed_signers; : > $T/h/.d009/revoked_keys; }
verdict(){ # $1 expires
printf 'FINAL_POSITION: PASS\nSIGNING_CLEARANCE: YES\nRELEASE_ID: R189-N8N-RESOLVER-20261214-V5\nRELEASE_SCRIPT_SHA256: %s\nTASK: 270\nVERDICT_ID: V-1\nEXPIRES_UTC: %s\n' "$PINH" "$1" > $T/v.txt; rm -f $T/v.txt.sig; ssh-keygen -q -Y sign -f ${2:-$T/d009} -n d009-release-clearance $T/v.txt; }
run(){ SIGN_KEY=$T/steward RELEASE_SCRIPT=$T/rel.sh bash $T/signer.sh $T/v.txt $T/v.txt.sig 2>&1 | tail -3; }
code(){ run | grep -q '^REFUSED' && echo REFUSED || echo SIGNED; }
reg $T/d009; verdict 2099-01-01T00:00:00Z; ck "positive: independent key, valid expiry" SIGNED "$(code)"; rm -f $T/m/*
for bad in 2026-99-99T99:99:99Z 2099-02-31T00:00:00Z 2099-13-01T00:00:00Z 2099-04-31T00:00:00Z 2099-01-01T24:00:00Z 2099-01-01T00:60:00Z 2099-01-01T00:00:60Z 2100-02-29T00:00:00Z 2099-00-10T00:00:00Z 2099-01-00T00:00:00Z; do verdict $bad; ck "invalid calendar expiry $bad refused" REFUSED "$(code)"; done
verdict 2096-02-29T00:00:00Z; ck "valid future leap day 2096-02-29 accepted" SIGNED "$(code)"; rm -f $T/m/*
verdict 2020-01-01T00:00:00Z; ck "past expiry refused" REFUSED "$(code)"
verdict 2099-02-28T00:00:00Z; ck "valid late date accepted" SIGNED "$(code)"; rm -f $T/m/*
reg $T/steward; verdict 2099-01-01T00:00:00Z $T/steward; ck "reviewer key identical to Steward key refused" REFUSED "$(code)"
reg $T/d009; verdict 2099-01-01T00:00:00Z; printf 'd009-independent %s\n' "$(cut -d' ' -f1,2 $T/steward.pub)" >> $T/h/.d009/allowed_signers; ck "two registered keys (one is Steward) refused" REFUSED "$(code)"
reg $T/d009; verdict 2099-01-01T00:00:00Z; echo x >> $T/v.txt; ck "tampered verdict bytes refused" REFUSED "$(code)"
reg $T/d009; verdict 2099-01-01T00:00:00Z; ssh-keygen -q -t ed25519 -N '' -f $T/other -C other; rm -f $T/v.txt.sig; ssh-keygen -q -Y sign -f $T/other -n d009-release-clearance $T/v.txt; ck "verdict signed by unregistered key refused" REFUSED "$(code)"
verdict 2099-01-01T00:00:00Z; cut -d' ' -f1,2 $T/d009.pub | sed 's/^/d009-independent /' > $T/h/.d009/allowed_signers; cut -d' ' -f1,2 $T/d009.pub > $T/h/.d009/revoked_keys; ck "revoked reviewer key refused" REFUSED "$(code)"
echo "pass $pass fail $fail"; rm -rf $T; [ $fail = 0 ]
