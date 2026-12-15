#!/bin/bash
# Run on Phil's Mac ONLY when a verified restore is genuinely needed. Signs ONE short-lived, one-use RECOVERY manifest (namespace d007-recovery) that
# authorises exactly ROLLBACK_SHA (the v7 standalone rollback) for exactly one backup directory, one original release manifest and one host.
# Usage: bash PHIL_MAC_SIGN_N8N_RESOLVER_RECOVERY_20261215_v7.sh BACKUP_DIR ORIGINAL_MANIFEST_SHA256 TARGET_HOST
# This script does not decide that a recovery is needed and does not verify the host; the Steward/D007 custodian does. No key is created here.
set -eu
BD="${1:-}"; OM="${2:-}"; TH="${3:-}"; K="${SIGN_KEY:-$HOME/.ssh/synapsys_release_signing}"; OUTD="${RECOVERY_OUT:-$HOME/Downloads}"
RID=R189-N8N-RESOLVER-20261215-V7-RECOVERY; REL=R189-N8N-RESOLVER-20261215-V7; RB=45e68c450b1ad2ece23d1395f18283a8fab9f62b84f380d460c4b5d133ac5baa
refuse(){ echo "REFUSED: $*" >&2; exit 1; }
case "$BD" in /docker/mcp-src/backups/chg-2027-138-resolver-*) ;; *) refuse "backup dir must be an exact /docker/mcp-src/backups/chg-2027-138-resolver-* path";; esac
printf '%s' "$BD" | grep -qE '^[A-Za-z0-9_./-]+$' || refuse "backup dir has unsafe characters"
printf '%s' "$OM" | grep -qE '^[0-9a-f]{64}$' || refuse "original manifest sha256 must be 64 lowercase hex"
printf '%s' "$TH" | grep -qE '^[A-Za-z0-9.-]+$' || refuse "target host malformed"
[ -f "$K" ] && [ ! -L "$K" ] || refuse "signing key not found at $K"
[ -d "$OUTD" ] && [ ! -L "$OUTD" ] || refuse "output directory missing"
[ ! -e "$OUTD/$RID.manifest" ] && [ ! -e "$OUTD/$RID.manifest.sig" ] || refuse "a recovery manifest already exists in $OUTD; remove it deliberately"
NONCE=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n'); printf '%s' "$NONCE" | grep -qE '^[0-9a-f]{32}$' || refuse "nonce generation failed"
NOW=$(date -u +%s); fmt(){ date -u -d "@$1" +%FT%TZ 2>/dev/null || date -u -r "$1" +%FT%TZ; }
ISS=$(fmt "$NOW"); EXP=$(fmt $((NOW+7200)))
umask 077; M="$OUTD/$RID.manifest"
printf 'recovery_id=%s\nrelease_id=%s\nrollback_sha256=%s\nbackup_dir=%s\noriginal_manifest_sha256=%s\ntarget_host=%s\nnonce=%s\nissued_utc=%s\nexpires_utc=%s\n' "$RID" "$REL" "$RB" "$BD" "$OM" "$TH" "$NONCE" "$ISS" "$EXP" > "$M"
ssh-keygen -Y sign -f "$K" -n d007-recovery "$M" >/dev/null || { rm -f "$M" "$M.sig"; refuse "signing failed"; }
echo "Signed one-use recovery manifest (valid 2 hours) in $OUTD:"; shasum -a 256 "$M" "$M.sig" 2>/dev/null || sha256sum "$M" "$M.sig"; cat "$M"
echo "NEXT: transfer both files to /etc/d007/manifests/ on the host (root:root, mode 0644), then run the exact rollback script with the backup dir."
