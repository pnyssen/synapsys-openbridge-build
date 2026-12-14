#!/bin/bash
# Run on Phil's Mac. Usage: bash ~/Downloads/phil_mac_sign_n8n_resolver_release_v5.sh VERDICT_FILE VERDICT_SIG_FILE
# v6 (candidate): strict real-calendar expiry; reviewer and Steward key fingerprints must differ and exactly one d009-independent key must be registered.
# v5: D009 clearance is verified CRYPTOGRAPHICALLY (detached OpenSSH signature over the exact verdict bytes, namespace d009-release-clearance,
# principal d009-independent, key from the registered allowed-signers file, revocation list honoured) BEFORE the Steward manifest is signed.
# Filename or matching text is never proof. Verdict fields must be unique and exactly bind release, script hash, task and expiry.
# Trust anchors (registered by D007 custody, NOT supplied by D009 or the builder): D009_ALLOWED_SIGNERS (default ~/.d009/allowed_signers), D009_REVOKED (default ~/.d009/revoked_keys).
set -eu
VF="${1:-}"; VS="${2:-}"; K="${SIGN_KEY:-$HOME/.ssh/synapsys_release_signing}"
AS="${D009_ALLOWED_SIGNERS:-$HOME/.d009/allowed_signers}"; RV="${D009_REVOKED:-$HOME/.d009/revoked_keys}"
S="${RELEASE_SCRIPT:-$HOME/Downloads/ss_release_n8n_mcp_resolver_20261214_v5.sh}"
PIN=31197ba766093508d47df8dcf6854d509e0278abc6c65007c45b2cdf5409291a
REL=R189-N8N-RESOLVER-20261214-V5; NAME=ss_release_n8n_mcp_resolver_20261214_v5.sh; TASK=270
refuse(){ echo "REFUSED: $1"; exit 2; }
validutc(){ printf '%s' "$1" | awk -F'[-T:Z]' 'NF>=6 { y=$1+0; m=$2+0; d=$3+0; H=$4+0; M=$5+0; S=$6+0; dim[1]=31; dim[2]=((y%4==0&&y%100!=0)||y%400==0)?29:28; dim[3]=31; dim[4]=30; dim[5]=31; dim[6]=30; dim[7]=31; dim[8]=31; dim[9]=30; dim[10]=31; dim[11]=30; dim[12]=31; if (y>=2000&&m>=1&&m<=12&&d>=1&&d<=dim[m]&&H<24&&M<60&&S<60) ok=1 } END{exit ok?0:1}'; }
[ -f "$VF" ] && [ -f "$VS" ] || refuse "give the D009 verdict file and its detached signature file as arguments 1 and 2"
[ -f "$AS" ] || refuse "registered D009 allowed-signers file not found at $AS"
[ -f "$RV" ] || refuse "revocation list not found at $RV (create an empty file if nothing is revoked)"
# 1. cryptographic identity first: exact bytes, namespace, registered principal, not revoked
ssh-keygen -Y verify -f "$AS" -I d009-independent -n d009-release-clearance -r "$RV" -s "$VS" < "$VF" >/dev/null 2>&1 || refuse "verdict signature is not a valid registered, unrevoked d009-independent signature over these exact bytes"
# 2. structured, unique fields
field(){ awk -v k="$1" 'index($0, k": ")==1 {n++; v=substr($0, length(k)+3)} END {if (n!=1) exit 1; print v}' "$VF"; }
for k in FINAL_POSITION SIGNING_CLEARANCE RELEASE_ID RELEASE_SCRIPT_SHA256 TASK VERDICT_ID EXPIRES_UTC; do field "$k" >/dev/null || refuse "verdict field $k missing or duplicated"; done
[ "$(field FINAL_POSITION)" = PASS ] && [ "$(field SIGNING_CLEARANCE)" = YES ] || refuse "verdict is not FINAL_POSITION: PASS with SIGNING_CLEARANCE: YES"
! grep -qE '^(FINAL_POSITION: (HOLD|FAIL)|SIGNING_CLEARANCE: NO)' "$VF" || refuse "verdict also carries a HOLD/FAIL/NO line"
[ "$(field RELEASE_ID)" = "$REL" ] || refuse "verdict is scoped to a different release id"
[ "$(field RELEASE_SCRIPT_SHA256)" = "$PIN" ] || refuse "verdict does not name the pinned release script hash"
[ "$(field TASK)" = "$TASK" ] || refuse "verdict is scoped to a different task"
EXP=$(field EXPIRES_UTC); NOW=$(date -u +%FT%TZ)
printf '%s' "$EXP" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$' || refuse "verdict expiry malformed"
validutc "$EXP" || refuse "verdict expiry is not a real UTC calendar time"
[ "$NOW" \< "$EXP" ] || refuse "verdict expired at $EXP"
V=$(shasum -a 256 "$VF" | cut -d' ' -f1)
# 3. release script and Steward key
[ -f "$K" ] || refuse "signing key not found at $K"
SFP=$(ssh-keygen -lf "$K" 2>/dev/null | awk '{print $2}'); [ -n "$SFP" ] || refuse "cannot fingerprint the Steward signing key"
DKEYS=$(awk '$1=="d009-independent"{print $2" "$3}' "$AS" | sort -u); [ "$(printf '%s\n' "$DKEYS" | grep -c .)" = 1 ] || refuse "allowed-signers must register exactly one key for d009-independent"
DFP=$(printf '%s\n' "$DKEYS" | ssh-keygen -lf /dev/stdin 2>/dev/null | awk '{print $2}'); [ -n "$DFP" ] || refuse "cannot fingerprint the registered d009-independent key"
[ "$SFP" != "$DFP" ] || refuse "reviewer and Steward keys are identical: independent custody is not shown"
[ -f "$S" ] || refuse "release script not found at $S"
H=$(shasum -a 256 "$S" | cut -d' ' -f1)
[ "$H" = "$PIN" ] || refuse "script hash $H differs from pinned $PIN"
D=${MANIFEST_DIR:-~/d007_manifests}; mkdir -p "$D"; cd "$D"
E=$(date -u +%s); fmt(){ date -u -r "$1" +%FT%TZ 2>/dev/null || date -u -d "@$1" +%FT%TZ; }
printf 'release_id=%s\nscript=%s\nscript_sha256=%s\nd009_verdict_sha256=%s\nd009_verdict_id=%s\nd009_verdict_sig_sha256=%s\nissued_utc=%s\nexpires_utc=%s\n' "$REL" "$NAME" "$H" "$V" "$(field VERDICT_ID)" "$(shasum -a 256 "$VS" | cut -d' ' -f1)" "$(fmt "$E")" "$(fmt $((E+7200)))" > "$REL.manifest"
rm -f "$REL.manifest.sig"; ssh-keygen -Y sign -f "$K" -n d007-release "$REL.manifest"
[ -n "${NO_COPY:-}" ] || cp "$REL.manifest" "$REL.manifest.sig" ~/Downloads/
echo "--- signed (valid 2 hours). D009 clearance verified cryptographically: verdict $V ---"
shasum -a 256 "$REL.manifest" "$REL.manifest.sig"; cat "$REL.manifest"
echo "NEXT: upload to the VPS terminal: the release script, these two files, and d007_console_place_n8n_resolver_v5.sh. Then run the place script there."
