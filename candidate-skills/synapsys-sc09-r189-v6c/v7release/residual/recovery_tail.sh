# Standalone recovery: requires a SEPARATE, signed, one-use recovery manifest (namespace d007-recovery) that binds this exact script,
# the exact backup directory, the original release manifest and a short expiry. The original deployment manifest is never a recovery release.
RECOVERY_ID=R189-N8N-RESOLVER-20261215-V6-RECOVERY
RMF=/etc/d007/manifests/$RECOVERY_ID.manifest
rmf_field(){ awk -v k="$1" 'index($0,k"=")==1 {n++; v=substr($0,length(k)+2)} END{if(n!=1)exit 1;print v}' "$RMF"; }
utc_epoch(){ local raw="$1" e rt; printf '%s' "$raw" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$' || return 1; e=$(LC_ALL=C date -u -d "$raw" +%s 2>/dev/null) || return 1; rt=$(LC_ALL=C date -u -d "@$e" +%FT%TZ) || return 1; [ "$rt" = "$raw" ] || return 1; printf '%s\n' "$e"; }
load_recovery(){
  local p now iss exp
  for p in "$RMF" "$RMF.sig"; do safe_root_file "$p" || return 1; done
  ssh-keygen -Y verify -f /etc/d007/allowed_signers -I phil-steward -n d007-recovery -s "$RMF.sig" < "$RMF" >/dev/null 2>&1 || return 1
  [ "$(rmf_field recovery_id)" = "$RECOVERY_ID" ] && [ "$(rmf_field release_id)" = "$RELEASE_V6" ] || return 1
  [ "$(rmf_field rollback_sha256)" = "$(shaf "$0")" ] || return 1
  [ "$(rmf_field backup_dir)" = "$BK" ] || return 1
  [ "$(rmf_field original_manifest_sha256)" = "$TRUSTED_MANIFEST_SHA" ] || return 1
  [ "$(rmf_field target_host)" = "$(hostname -f)" ] || return 1
  RNONCE=$(rmf_field nonce) || return 1; [[ "$RNONCE" =~ ^[0-9a-f]{32,64}$ ]] || return 1
  iss=$(utc_epoch "$(rmf_field issued_utc)") || return 1; exp=$(utc_epoch "$(rmf_field expires_utc)") || return 1; now=$(date -u +%s) || return 1
  [ "$iss" -le "$now" ] && [ "$now" -lt "$exp" ] && [ $((exp-iss)) -le 7200 ] || return 1
  RMF_SHA=$(shaf "$RMF"); return 0
}
load_prestate || { say "ROLLBACK_NOT_STARTED: original manifest invalid"; exit 1; }
[ "$(mf_field rollback_sha256)" = "$(shaf "$0")" ] || { say "ROLLBACK_NOT_STARTED: rollback component mismatch"; exit 1; }
load_recovery || { say "ROLLBACK_NOT_STARTED: recovery manifest missing, invalid, expired or not bound to this script and backup"; exit 1; }
JD="$BK/recovery.$RNONCE"
if [ -e "$JD.done" ]; then say "ROLLBACK_NOT_STARTED: recovery manifest already used to completion"; exit 1; fi
if [ -e "$JD.started" ]; then
  [ "$(cat "$JD.started")" = "$RMF_SHA" ] || { say "ROLLBACK_NOT_STARTED: interrupted recovery belongs to a different manifest"; exit 1; }
  say "RESUMING_INTERRUPTED_RECOVERY nonce=$RNONCE"
else
  ( set -C; printf '%s\n' "$RMF_SHA" > "$JD.started" ) 2>/dev/null || { say "ROLLBACK_NOT_STARTED: cannot create recovery journal"; exit 1; }
fi
if restore_all; then ( set -C; printf '%s\n' "$RMF_SHA" > "$JD.done" ) 2>/dev/null; say "ROLLBACK_RESTORED_VERIFIED"; say "RESULT: ROLLED_BACK_VERIFIED"; exit 0
else say "ROLLBACK_FAILED_MANUAL_INTERVENTION_REQUIRED backup=$BK; re-run with the same recovery manifest to resume (idempotent)"; say "RESULT: ROLLBACK_NOT_VERIFIED"; exit 30; fi
