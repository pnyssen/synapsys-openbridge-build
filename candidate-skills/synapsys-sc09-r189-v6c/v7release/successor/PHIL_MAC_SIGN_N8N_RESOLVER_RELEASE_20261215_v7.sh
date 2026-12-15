#!/bin/bash
# Run on Phil's Mac. Usage: bash ~/Downloads/PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_v7.sh VERDICT_FILE VERDICT_SIG_FILE PRESTATE_RECEIPT_FILE
# v5: D009 clearance is verified CRYPTOGRAPHICALLY (detached OpenSSH signature over the exact verdict bytes, namespace d009-release-clearance,
# principal d009-independent, key from the registered allowed-signers file, revocation list honoured) BEFORE the Steward manifest is signed.
# Filename or matching text is never proof. Verdict fields must be unique and exactly bind release, script hash, task and expiry.
# Trust anchors (registered by D007 custody, NOT supplied by D009 or the builder): D009_ALLOWED_SIGNERS (default ~/.d009/allowed_signers), D009_REVOKED (default ~/.d009/revoked_keys).
set -eu
VF="${1:-}"; VS="${2:-}"; PR="${3:-}"; K="${SIGN_KEY:-$HOME/.ssh/synapsys_release_signing}"
AS="${D009_ALLOWED_SIGNERS:-$HOME/.d009/allowed_signers}"; RV="${D009_REVOKED:-$HOME/.d009/revoked_keys}"
S="${RELEASE_SCRIPT:-$HOME/Downloads/ss_release_n8n_mcp_resolver_20261215_v7.sh}"
PIN=8c3737bd5ae6adcd9c3c2c22f7e181857d61c658f206b427910b87c6f46574e3
REL=R189-N8N-RESOLVER-20261215-V7; NAME=ss_release_n8n_mcp_resolver_20261215_v7.sh; TASK=270
refuse(){ echo "REFUSED: $1"; exit 2; }
[ -f "$VF" ] && [ -f "$VS" ] || refuse "give the D009 verdict file and its detached signature file as arguments 1 and 2"
[ -f "$AS" ] || refuse "registered D009 allowed-signers file not found at $AS"
[ -f "$RV" ] || refuse "revocation list not found at $RV (create an empty file if nothing is revoked)"
# Snapshot exact untrusted inputs into a private directory before verification.
# Keep all relative paths stable when creating the output directory.
absolute(){ case "$1" in /*) printf '%s\n' "$1";; *) printf '%s/%s\n' "$PWD" "$1";; esac; }
[ -f "$PR" ] || refuse "prestate receipt required"
VF=$(absolute "$VF"); VS=$(absolute "$VS"); PR=$(absolute "$PR")
K=$(absolute "$K"); S=$(absolute "$S"); AS=$(absolute "$AS"); RV=$(absolute "$RV")
SELF=$(absolute "$0")
umask 077
SNAP=$(mktemp -d "${TMPDIR:-/tmp}/d007-review.XXXXXXXX")
trap 'rm -rf -- "$SNAP"' EXIT
cp -- "$VF" "$SNAP/verdict"
cp -- "$VS" "$SNAP/signature"
cp -- "$PR" "$SNAP/prestate"
VF="$SNAP/verdict"; VS="$SNAP/signature"; PR="$SNAP/prestate"
# 1. cryptographic identity first: exact bytes, namespace, registered principal, not revoked
ssh-keygen -Y verify -f "$AS" -I d009-independent -n d009-release-clearance -r "$RV" -s "$VS" < "$VF" >/dev/null 2>&1 || refuse "verdict signature is not a valid registered, unrevoked d009-independent signature over these exact bytes"
# 2. structured, unique fields
field(){ awk -v k="$1" 'index($0, k": ")==1 {n++; v=substr($0, length(k)+3)} END {if (n!=1) exit 1; print v}' "$VF"; }
for k in FINAL_POSITION SIGNING_CLEARANCE RELEASE_ID RELEASE_SCRIPT_SHA256 TASK VERDICT_ID EXPIRES_UTC PRESTATE_RECEIPT_SHA256 PRESTATE_COMPOSE_SHA256 PRESTATE_IMAGE_ID PRESTATE_ENV_SHA256 PRESTATE_INVENTORY_SHA256 TARGET_HOST ROLLBACK_SHA256 PLACER_SHA256 INVOCATION_SHA256 SIGNER_SHA256; do field "$k" >/dev/null || refuse "verdict field $k missing or duplicated"; done
[ "$(field FINAL_POSITION)" = PASS ] && [ "$(field SIGNING_CLEARANCE)" = YES ] || refuse "verdict is not FINAL_POSITION: PASS with SIGNING_CLEARANCE: YES"
! grep -qE '^(FINAL_POSITION: (HOLD|FAIL)|SIGNING_CLEARANCE: NO)' "$VF" || refuse "verdict also carries a HOLD/FAIL/NO line"
[ "$(field RELEASE_ID)" = "$REL" ] || refuse "verdict is scoped to a different release id"
[ "$(field RELEASE_SCRIPT_SHA256)" = "$PIN" ] || refuse "verdict does not name the pinned release script hash"
[ "$(field TASK)" = "$TASK" ] || refuse "verdict is scoped to a different task"
# V6 candidate: require independently signed exact component and host prestate bindings.
[ -f "$PR" ] || refuse "prestate receipt file required"
hex(){ printf '%s\n' "$1" | LC_ALL=C grep -qxE '[0-9a-f]{64}'; }
for k in PRESTATE_RECEIPT_SHA256 PRESTATE_COMPOSE_SHA256 PRESTATE_ENV_SHA256 PRESTATE_INVENTORY_SHA256; do hex "$(field "$k")" || refuse "invalid $k"; done
printf '%s\n' "$(field PRESTATE_IMAGE_ID)" | LC_ALL=C grep -qxE 'sha256:[0-9a-f]{64}' || refuse "invalid prestate image id"
printf '%s\n' "$(field TARGET_HOST)" | LC_ALL=C grep -qxE 'srv1536619([.][A-Za-z0-9-]+)*' || refuse "target host outside scope"
[ "$(shasum -a 256 "$PR" | cut -d' ' -f1)" = "$(field PRESTATE_RECEIPT_SHA256)" ] || refuse "prestate receipt hash mismatch"
[ "$(field ROLLBACK_SHA256)" = 45e68c450b1ad2ece23d1395f18283a8fab9f62b84f380d460c4b5d133ac5baa ] || refuse "rollback identity mismatch"
[ "$(field PLACER_SHA256)" = 64c2ccc80898cfca04a18d1f7f7a1d8e764b8c1d8d8473a5827940724850fb36 ] || refuse "placer identity mismatch"
[ "$(field INVOCATION_SHA256)" = 4f93e80449b23c657fe4f4740dd3f4e357da9749cfce8f3cc56cba8c31e1f749 ] || refuse "invocation identity mismatch"
[ "$(field SIGNER_SHA256)" = "$(shasum -a 256 "$SELF" | cut -d' ' -f1)" ] || refuse "signer identity mismatch"
# Strict UTC round-trip: refuse invalid calendar values on BSD or GNU date.
fmt(){ LC_ALL=C date -u -r "$1" +%FT%TZ 2>/dev/null || LC_ALL=C date -u -d "@$1" +%FT%TZ; }
parse_utc(){
    local raw="$1" epoch roundtrip
    printf '%s' "$raw" | LC_ALL=C grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$' || return 1
    epoch=$(LC_ALL=C date -u -j -f '%Y-%m-%dT%H:%M:%SZ' "$raw" +%s 2>/dev/null) || epoch=$(LC_ALL=C date -u -d "$raw" +%s 2>/dev/null) || return 1
    printf '%s' "$epoch" | LC_ALL=C grep -qE '^[0-9]+$' || return 1
    roundtrip=$(fmt "$epoch") || return 1
    [ "$roundtrip" = "$raw" ] || return 1
    printf '%s\n' "$epoch"
}
EXP=$(field EXPIRES_UTC)
EXP_EPOCH=$(parse_utc "$EXP") || refuse "verdict expiry malformed"
NOW_EPOCH=$(date -u +%s) || refuse "trusted clock unavailable"
[ "$NOW_EPOCH" -lt "$EXP_EPOCH" ] || refuse "verdict expired at $EXP"
V=$(shasum -a 256 "$VF" | cut -d' ' -f1)
# 3. release script and Steward key
[ -f "$K" ] || refuse "signing key not found at $K"
[ -f "$S" ] || refuse "release script not found at $S"
H=$(shasum -a 256 "$S" | cut -d' ' -f1)
[ "$H" = "$PIN" ] || refuse "script hash $H differs from pinned $PIN"
umask 077
D=${MANIFEST_DIR:-~/d007_manifests}; mkdir -p "$D"; D=$(mktemp -d "$D/$REL.XXXXXXXX"); cd "$D"
E=$(date -u +%s) || refuse "trusted clock unavailable"
[ "$E" -ge "$NOW_EPOCH" ] && [ "$E" -lt "$EXP_EPOCH" ] || refuse "clock reversed or verdict expired before manifest issuance"
END=$((E+7200))
[ "$END" -le "$EXP_EPOCH" ] || END=$EXP_EPOCH
printf 'release_id=%s\nscript=%s\nscript_sha256=%s\nd009_verdict_sha256=%s\nd009_verdict_id=%s\nd009_verdict_sig_sha256=%s\nissued_utc=%s\nexpires_utc=%s\n' "$REL" "$NAME" "$H" "$V" "$(field VERDICT_ID)" "$(shasum -a 256 "$VS" | cut -d' ' -f1)" "$(fmt "$E")" "$(fmt "$END")" > "$REL.manifest"
printf 'prestate_receipt_sha256=%s\nprestate_compose_sha256=%s\nprestate_image_id=%s\nprestate_env_sha256=%s\nprestate_inventory_sha256=%s\ntarget_host=%s\nrollback_sha256=%s\nplacer_sha256=%s\ninvocation_sha256=%s\nsigner_sha256=%s\n' "$(field PRESTATE_RECEIPT_SHA256)" "$(field PRESTATE_COMPOSE_SHA256)" "$(field PRESTATE_IMAGE_ID)" "$(field PRESTATE_ENV_SHA256)" "$(field PRESTATE_INVENTORY_SHA256)" "$(field TARGET_HOST)" "$(field ROLLBACK_SHA256)" "$(field PLACER_SHA256)" "$(field INVOCATION_SHA256)" "$(field SIGNER_SHA256)" >> "$REL.manifest"
ssh-keygen -Y sign -f "$K" -n d007-release "$REL.manifest"
echo "Manifest and signature retained in private directory $D; transfer only under the applicable release."
echo "--- signed (valid until the earlier of 2 hours or verdict expiry). D009 clearance verified cryptographically: verdict $V ---"
shasum -a 256 "$REL.manifest" "$REL.manifest.sig"; cat "$REL.manifest"
echo "NEXT: upload to the VPS terminal: the release script, these two files, and d007_console_place_n8n_resolver_v7_createonly_v1.sh. Use its three explicit arguments after independent clearance and scoped release."
