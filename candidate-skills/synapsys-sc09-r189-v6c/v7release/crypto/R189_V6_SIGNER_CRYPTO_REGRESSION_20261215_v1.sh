#!/bin/bash
# R189 v6 signer crypto regression. Temporary test keys only; no production keys; no host access.
# Usage: bash R189_V6_SIGNER_CRYPTO_REGRESSION_20261215_v1.sh /abs/path/signer_v6_bound_v2.sh
# The signer under test is copied; only the PIN constant is rebound to a stand-in release script
# (the exact 32803 B release is not required for the signing logic). The unmodified signer is also
# exercised for the "script hash differs from pinned" refusal.
set -u
SGX=$1; T=$(mktemp -d); cd "$T"; mkdir -p h/.d009 h/Downloads in
export HOME=$T/h
REALPIN=2f80d0f5cbb1a7e94343e007eae828521d075121d42648ec967c0ff0b0195a97
if [ -n "${EXACT_RELEASE:-}" ]; then
  # BYTE-EXACT MODE: unmodified signer, actual pinned release payload, no PIN substitution.
  cp "$EXACT_RELEASE" rel.sh; PIN=$(sha256sum rel.sh | cut -d' ' -f1)
  [ "$PIN" = "$REALPIN" ] && [ "$(wc -c < rel.sh)" = 32803 ] || { echo "FATAL release payload is not the pinned 32803-byte file"; exit 9; }
  cp "$SGX" signer.sh; cmp -s "$SGX" signer.sh || exit 9
  [ "$(sha256sum signer.sh | cut -d' ' -f1)" = 083fb638af55e12a4b9ae6a56c524ead453ff5e6688c86d0678074bdd330e4b3 ] || { echo "FATAL signer is not the pinned v6_bound_v2"; exit 9; }
  grep -q "^PIN=$REALPIN" signer.sh || exit 9
else
  printf 'standin release script\n' > rel.sh
  PIN=$(sha256sum rel.sh | cut -d' ' -f1)
  sed "s/^PIN=$REALPIN/PIN=$PIN/" "$SGX" > signer.sh
  grep -q "^PIN=$PIN" signer.sh || { echo "FATAL pin rebind failed"; exit 9; }
fi
echo "MODE=$([ -n "${EXACT_RELEASE:-}" ] && echo BYTE_EXACT || echo STANDIN) pin=$PIN signer_sha256=$(sha256sum signer.sh | cut -d' ' -f1)"
SG=$T/signer.sh; SGH=$(sha256sum signer.sh | cut -d' ' -f1)
RB=f63c17bdb8404b7ebfe4991cdeb9234bbe38d765963c9640e760c5c0d1c5fee4
PL=c920316e5273f79471a8e964d18b8a404e04c30a4448adf56bab31c26458fc0f
IV=f7c619c7d0b732f4a96b2291c2a774b9bac940750b9357e12660dd96e6cb6e7f
ssh-keygen -q -t ed25519 -N '' -f d009key -C d009; ssh-keygen -q -t ed25519 -N '' -f foreign -C foreign; ssh-keygen -q -t ed25519 -N '' -f steward -C steward
echo "d009-independent namespaces=\"d009-release-clearance\" $(cut -d' ' -f1,2 d009key.pub)" > h/.d009/allowed_signers; : > h/.d009/revoked_keys
export SIGN_KEY=$T/steward RELEASE_SCRIPT=$T/rel.sh MANIFEST_DIR=$T/m
FUT=$(date -u -d '+1 hour' +%FT%TZ); FAR=$(date -u -d '+30 days' +%FT%TZ); SOON=$(date -u -d '+30 minutes' +%FT%TZ); PAST=$(date -u -d '-1 hour' +%FT%TZ)
HEX64=$(printf 'c%.0s' {1..64}); IMG="sha256:$(printf 'd%.0s' {1..64})"
printf 'prestate receipt body\n' > receipt.txt
RH=$(sha256sum receipt.txt | cut -d' ' -f1)
pass=0; fail=0
ck(){ if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "PASS $1"; else fail=$((fail+1)); echo "FAIL $1 want=$2 got=$3"; fi; }
# mk NAME KEY NS [EXPIRY] ; fields overridable through env F_<NAME>
mk(){ local n=$1 key=$2 ns=$3 exp=${4:-$FUT}
 printf 'FINAL_POSITION: PASS\nSIGNING_CLEARANCE: YES\nRELEASE_ID: R189-N8N-RESOLVER-20261215-V6\nRELEASE_SCRIPT_SHA256: %s\nTASK: 270\nVERDICT_ID: V-%s\nEXPIRES_UTC: %s\nPRESTATE_RECEIPT_SHA256: %s\nPRESTATE_COMPOSE_SHA256: %s\nPRESTATE_IMAGE_ID: %s\nPRESTATE_ENV_SHA256: %s\nPRESTATE_INVENTORY_SHA256: %s\nTARGET_HOST: srv1536619.hstgr.cloud\nROLLBACK_SHA256: %s\nPLACER_SHA256: %s\nINVOCATION_SHA256: %s\nSIGNER_SHA256: %s\n' "$PIN" "$n" "$exp" "$RH" "$HEX64" "$IMG" "$HEX64" "$HEX64" "$RB" "$PL" "$IV" "$SGH" > in/$n.txt; }
sign(){ rm -f in/$1.txt.sig; ssh-keygen -q -Y sign -f ${2:-d009key} -n ${3:-d009-release-clearance} in/$1.txt 2>/dev/null; }
edit(){ sed -i "$2" in/$1.txt; }   # edit then re-sign so only the field under test is wrong
run(){ rm -rf m; out=$(bash ${SIGNER:-$SG} in/$1.txt in/$1.txt.sig ${RCPT:-receipt.txt} 2>&1); rc=$?; echo "$out" > last.out
 if [ "$2" = ok ]; then ck "$1 accepted" 0 "$rc"; else echo "$out" | grep -q "$3" && ck "$1 refused ($3)" "2" "$rc" || ck "$1 refused ($3)" "2:$3" "$rc:$(head -c 90 last.out)"; fi; }
fresh(){ mk $1 d009key d009-release-clearance ${2:-$FUT}; }
# --- baseline and crypto identity
fresh valid; sign valid; run valid ok
fresh junk; echo junk > in/junk.txt.sig; run junk no "not a valid registered"
fresh foreign; sign foreign foreign; run foreign no "not a valid registered"
fresh wrongns; sign wrongns d009key other-ns; run wrongns no "not a valid registered"
fresh tamper; sign tamper; edit tamper 's/TASK: 270/TASK: 271/'; run tamper no "not a valid registered"
fresh tamper2; sign tamper2; edit tamper2 's/ROLLBACK_SHA256: .*/ROLLBACK_SHA256: '$HEX64'/'; run tamper2 no "not a valid registered"
fresh revoked; sign revoked; cut -d' ' -f1,2 d009key.pub > h/.d009/revoked_keys; run revoked no "not a valid registered"; : > h/.d009/revoked_keys
fresh stewardkey; sign stewardkey steward d009-release-clearance; run stewardkey no "not a valid registered"
# missing allowed_signers / revocation list
fresh noas; sign noas; mv h/.d009/allowed_signers h/.d009/as.bak; run noas no "allowed-signers file not found"; mv h/.d009/as.bak h/.d009/allowed_signers
fresh norv; sign norv; mv h/.d009/revoked_keys h/.d009/rv.bak; run norv no "revocation list not found"; mv h/.d009/rv.bak h/.d009/revoked_keys
# --- structured fields (signed by trusted key, so only structure is tested)
fresh dup; echo "FINAL_POSITION: HOLD" >> in/dup.txt; sign dup; run dup no "missing or duplicated"
fresh dup2; echo "RELEASE_SCRIPT_SHA256: $HEX64" >> in/dup2.txt; sign dup2; run dup2 no "missing or duplicated"
fresh missing; edit missing '/^PLACER_SHA256/d'; sign missing; run missing no "missing or duplicated"
fresh notpass; edit notpass 's/FINAL_POSITION: PASS/FINAL_POSITION: HOLD/'; sign notpass; run notpass no "not FINAL_POSITION"
fresh clrno; edit clrno 's/SIGNING_CLEARANCE: YES/SIGNING_CLEARANCE: NO/'; sign clrno; run clrno no "not FINAL_POSITION"
fresh wrongrel; edit wrongrel 's/V6$/V5/'; sign wrongrel; run wrongrel no "different release id"
fresh wrongpin; edit wrongpin "s/^RELEASE_SCRIPT_SHA256: .*/RELEASE_SCRIPT_SHA256: $HEX64/"; sign wrongpin; run wrongpin no "pinned release script hash"
fresh wrongtask; edit wrongtask 's/TASK: 270/TASK: 271/'; sign wrongtask; run wrongtask no "different task"
# --- expiry
fresh expired $PAST; sign expired; run expired no "expired"
fresh expmal "2026-02-30T10:00:00Z"; sign expmal; run expmal no "malformed"
fresh expmal2 "2026-12-15 10:00:00"; sign expmal2; run expmal2 no "malformed"
fresh expmal3 "2026-13-01T00:00:00Z"; sign expmal3; run expmal3 no "malformed"
# --- prestate binding and component identity (all signed by the trusted key)
fresh rcpt; sign rcpt; echo tampered >> receipt.txt; run rcpt no "prestate receipt hash mismatch"; printf 'prestate receipt body\n' > receipt.txt
fresh rcpt2; sign rcpt2; RCPT=nonexistent.receipt run rcpt2 no "receipt required"
fresh badhex; edit badhex 's/^PRESTATE_COMPOSE_SHA256: .*/PRESTATE_COMPOSE_SHA256: XYZ/'; sign badhex; run badhex no "invalid PRESTATE_COMPOSE_SHA256"
fresh badenv; edit badenv 's/^PRESTATE_ENV_SHA256: .*/PRESTATE_ENV_SHA256: '"$(printf 'C%.0s' {1..64})"'/'; sign badenv; run badenv no "invalid PRESTATE_ENV_SHA256"
fresh badinv; edit badinv 's/^PRESTATE_INVENTORY_SHA256: .*/PRESTATE_INVENTORY_SHA256: abc/'; sign badinv; run badinv no "invalid PRESTATE_INVENTORY_SHA256"
fresh badimg; edit badimg 's/^PRESTATE_IMAGE_ID: .*/PRESTATE_IMAGE_ID: dddd/'; sign badimg; run badimg no "invalid prestate image id"
fresh badhost; edit badhost 's/^TARGET_HOST: .*/TARGET_HOST: evil.example.com/'; sign badhost; run badhost no "target host outside scope"
fresh badhost2; edit badhost2 's/^TARGET_HOST: .*/TARGET_HOST: srv1536619evil/'; sign badhost2; run badhost2 no "target host outside scope"
fresh badrb; edit badrb "s/^ROLLBACK_SHA256: .*/ROLLBACK_SHA256: $HEX64/"; sign badrb; run badrb no "rollback identity mismatch"
fresh badpl; edit badpl "s/^PLACER_SHA256: .*/PLACER_SHA256: $HEX64/"; sign badpl; run badpl no "placer identity mismatch"
fresh badiv; edit badiv "s/^INVOCATION_SHA256: .*/INVOCATION_SHA256: $HEX64/"; sign badiv; run badiv no "invocation identity mismatch"
fresh badsg; edit badsg "s/^SIGNER_SHA256: .*/SIGNER_SHA256: $HEX64/"; sign badsg; run badsg no "signer identity mismatch"
# signer-binding: a modified signer copy (any byte change) must be refused by a verdict bound to the original signer
cp signer.sh signer_mod.sh; echo '# x' >> signer_mod.sh; fresh modsg; sign modsg; SIGNER=$T/signer_mod.sh run modsg no "signer identity mismatch"
# component identity of the release script: unmodified signer pinned to real hash refuses stand-in script
if [ -z "${EXACT_RELEASE:-}" ]; then fresh realpin; sign realpin; rm -rf m; out=$(bash "$SGX" in/realpin.txt in/realpin.txt.sig receipt.txt 2>&1); ck "unmodified signer refuses non-pinned script" 2 $?; echo "$out" | grep -q "verdict does not name the pinned release script hash" && ck "refusal reason is verdict pin" ok ok || ck "refusal reason is verdict pin" ok "$(echo $out | head -c 80)"; fi
# --- missing key / script
fresh nokey; sign nokey; SIGN_KEY=$T/none run nokey no "signing key not found"
fresh noscr; sign noscr; RELEASE_SCRIPT=$T/none run noscr no "release script not found"
cp rel.sh rel2.sh; echo x >> rel2.sh; fresh scrhash; sign scrhash; RELEASE_SCRIPT=$T/rel2.sh run scrhash no "differs from pinned"
# --- relative paths: run from a different cwd with relative args and relative key / manifest dir
fresh rel; sign rel
mkdir -p cwd; cp in/rel.txt in/rel.txt.sig receipt.txt cwd/; rm -rf cwd/mm
( cd cwd; SIGN_KEY=../steward RELEASE_SCRIPT=../rel.sh D009_ALLOWED_SIGNERS=../h/.d009/allowed_signers D009_REVOKED=../h/.d009/revoked_keys MANIFEST_DIR=mm bash ../signer.sh rel.txt rel.txt.sig receipt.txt > ../rel.out 2>&1 ); ck "relative paths accepted (cwd differs from files)" 0 $?
ls cwd/mm/*/R189-N8N-RESOLVER-20261215-V6.manifest >/dev/null 2>&1 && ck "relative MANIFEST_DIR manifest present under cwd" ok ok || ck "relative MANIFEST_DIR manifest present under cwd" ok missing
( cd cwd; env -u SIGN_KEY bash ../signer.sh ./rel.txt ./rel.txt.sig ./receipt.txt >/dev/null 2>&1 ); ck "relative paths with default key location refused (no key)" 2 $?
# invoked via relative path of the signer itself (SELF identity)
( cd "$T"; rm -rf m; bash ./signer.sh in/valid.txt in/valid.txt.sig receipt.txt >/dev/null 2>&1 ); ck "signer invoked by relative path self-identity ok" 0 $?
# --- manifest content, signature, binding and expiry
rm -rf m; bash $SG in/valid.txt in/valid.txt.sig receipt.txt > ok.out 2>&1; M=$(ls m/*/R189-N8N-RESOLVER-20261215-V6.manifest)
echo "phil-steward $(cut -d' ' -f1,2 steward.pub)" > allowed2
ssh-keygen -Y verify -f allowed2 -I phil-steward -n d007-release -s $M.sig < $M >/dev/null 2>&1; ck "manifest verifies under steward key, ns d007-release" 0 $?
ssh-keygen -Y verify -f allowed2 -I phil-steward -n d009-release-clearance -s $M.sig < $M >/dev/null 2>&1; ck "manifest sig refused under wrong namespace" 255 $?
cp $M mt; echo extra=1 >> mt; ssh-keygen -Y verify -f allowed2 -I phil-steward -n d007-release -s $M.sig < mt >/dev/null 2>&1; [ $? -ne 0 ] && ck "tampered manifest fails verify" ok ok || ck "tampered manifest fails verify" ok verified
for kv in "script_sha256=$PIN" "d009_verdict_sha256=$(sha256sum in/valid.txt | cut -d' ' -f1)" "d009_verdict_sig_sha256=$(sha256sum in/valid.txt.sig | cut -d' ' -f1)" "prestate_receipt_sha256=$RH" "prestate_compose_sha256=$HEX64" "prestate_image_id=$IMG" "prestate_env_sha256=$HEX64" "prestate_inventory_sha256=$HEX64" "target_host=srv1536619.hstgr.cloud" "rollback_sha256=$RB" "placer_sha256=$PL" "invocation_sha256=$IV" "signer_sha256=$SGH" "release_id=R189-N8N-RESOLVER-20261215-V6" "script=ss_release_n8n_mcp_resolver_20261215_v6.sh"; do grep -qx "$kv" $M && ck "manifest binds ${kv%%=*}" ok ok || ck "manifest binds ${kv%%=*}" ok "absent"; done
ep(){ date -u -d "$(grep "^$1=" $2 | cut -d= -f2)" +%s; }
D=$(( $(ep expires_utc $M) - $(ep issued_utc $M) )); [ "$D" -le 3600 ] && ck "manifest expiry capped by 1h verdict expiry" ok ok || ck "manifest expiry capped by 1h verdict expiry" ok "$D"
fresh far $FAR; sign far; run far ok; M2=$(ls m/*/*.manifest); D=$(( $(ep expires_utc $M2) - $(ep issued_utc $M2) )); ck "far-future verdict: manifest exactly 7200 s" 7200 "$D"
fresh soon $SOON; sign soon; run soon ok; M3=$(ls m/*/*.manifest); D=$(( $(ep expires_utc $M3) - $(ep issued_utc $M3) )); [ "$D" -le 1800 ] && [ "$D" -ge 1790 ] && ck "30 min verdict: manifest capped at verdict expiry" ok ok || ck "30 min verdict: manifest capped at verdict expiry" ok "$D"
ls -ld m/*/ | head -1 | grep -q '^drwx------' && ck "manifest dir mode 700" ok ok || ck "manifest dir mode 700" ok "$(ls -ld m/*/ | cut -c1-10)"
# --- immutable inputs: mutate the ORIGINAL verdict, signature and receipt after verification starts; manifest must bind snapshot bytes
mkdir -p shim; REALSK=$(command -v ssh-keygen)
cat > shim/ssh-keygen <<'EOS'
#!/bin/bash
"$REALSK" "$@"; rc=$?
if [ "${1:-}" = "-Y" ] && [ "${2:-}" = "verify" ] && [ -n "${MUTATE:-}" ]; then printf 'FINAL_POSITION: HOLD\n' > "$MUTATE/verdict.txt"; printf 'x' > "$MUTATE/verdict.sig"; printf 'mutated\n' > "$MUTATE/receipt.txt"; fi
exit $rc
EOS
chmod +x shim/ssh-keygen
fresh imm; sign imm; mkdir -p mut; cp in/imm.txt mut/verdict.txt; cp in/imm.txt.sig mut/verdict.sig; cp receipt.txt mut/receipt.txt
EXPV=$(sha256sum mut/verdict.txt | cut -d' ' -f1); EXPS=$(sha256sum mut/verdict.sig | cut -d' ' -f1)
rm -rf m; REALSK=$REALSK MUTATE=$T/mut PATH=$T/shim:$PATH bash $SG mut/verdict.txt mut/verdict.sig mut/receipt.txt >/dev/null 2>&1; rc=$?
ck "inputs mutated after verification: run accepted on snapshot" 0 $rc
M4=$(ls m/*/*.manifest 2>/dev/null | head -1)
grep -qx "d009_verdict_sha256=$EXPV" $M4 && grep -qx "d009_verdict_sig_sha256=$EXPS" $M4 && grep -qx "prestate_receipt_sha256=$RH" $M4 && ck "manifest binds original bytes, not mutated files" ok ok || ck "manifest binds original bytes, not mutated files" ok "binding differs"
# input directory not written by signer
fresh ro; sign ro; chmod a-w in; run ro ok; chmod u+w in
# snapshot dir cleaned up
n=$(ls -d "${TMPDIR:-/tmp}"/d007-review.* 2>/dev/null | wc -l); ck "snapshot temp dirs cleaned up" 0 "$n"
# no private key material in output
grep -q "PRIVATE KEY" ok.out && ck "no private key in output" ok leaked || ck "no private key in output" ok ok
echo "RESULT pass=$pass fail=$fail"; [ $fail = 0 ] && echo R189_V6_SIGNER_ALL_PASS || echo R189_V6_SIGNER_SOME_FAIL
rm -rf "$T"