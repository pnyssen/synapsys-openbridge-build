#!/usr/bin/env bash
# D007 ROLLBACK v7 SUCCESSOR CANDIDATE (v6 selfbound f63c17bd...fee4 + interrupted-recovery tail 57b212d2...cd5b). Standalone recovery needs a SEPARATE Steward-signed one-use recovery manifest (namespace d007-recovery). For the n8n MCP resolver release. Usage: ss_rollback...v5.sh BACKUP_DIR. Restores from the EXACT named backup of release R189-N8N-RESOLVER-20261215-V7 (not a mutable pointer), under the same lock as the release, and ASSERTS restoration only after verification.
set -u -o pipefail
umask 077
TS=$(date -u +%Y%m%dT%H%M%SZ)

LIVE_SHA_EXPECT=82304e518a90632e1fa6c70594896ff862ab9e9e3c055a99d68da3714c75a813
SRC=/docker/mcp-src/mcp-servers/n8n_mcp.py
DEP=/docker/mcp-src/deploy/mcp-vps
COMPOSE=$DEP/docker-compose.yml
NEWENV=$DEP/.chg-2027-138-resolver-read.env
BKROOT=/docker/mcp-src/backups
say(){ echo "[$(date -u +%H:%M:%SZ)] $*"; }
cname(){ docker ps --format '{{.Names}}' | grep -E '(^|-)n8n-mcp(-|$)' | head -1; }
dc(){ docker compose -p mcp-vps --project-directory "$DEP" -f "$COMPOSE" "$@"; }
shaf(){ sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
others(){ local me="$1" id; for id in $(docker ps -q --no-trunc); do [ "$id" = "$me" ] && continue; docker inspect --format '{{.Name}} {{.Id}} {{.RestartCount}} {{.State.StartedAt}}' "$id"; done | sort; }
INVPY='
import sys, os
sys.path.insert(0, "/app")
import n8n_mcp as m
profs = sorted({p.strip() for p in os.environ.get("N8N_WEBHOOK_AUTH_PROFILES", "").split(",") if p.strip()})
print("PROFILES_ENV " + ",".join(profs))
for p in sorted(m._SS_WEBHOOK_PROFILES):
    prefix, paths = m._SS_WEBHOOK_PROFILES[p]
    print("PROFILE %s enabled=%d header=%s value_present=%d paths_env_ok=%d paths=%s" % (p, int(p in profs), os.environ.get(prefix + "HEADER", ""), int(bool(os.environ.get(prefix + "VALUE"))), int({x.strip() for x in os.environ.get(prefix + "PATHS", "").split(",") if x.strip()} == set(paths)), ",".join(sorted(paths))))
'
inv(){ docker exec -i -w /app "$1" python3 -c "$INVPY"; }
cmp_inventory(){ # $1 before, $2 after, $3 mode: ADDED or SAME. exit 0 only if exactly as expected
python3 -I - "$1" "$2" "$3" <<'CMPEOF'
import sys
b, a, mode = open(sys.argv[1]).read().splitlines(), open(sys.argv[2]).read().splitlines(), sys.argv[3]
NEW = "PROFILE service_resolver_read enabled=1 header=X-Resolver-Read value_present=1 paths_env_ok=1 paths=synapsys-universal-service-execution-resolver-v2"
def split(x): return [l for l in x if l.startswith("PROFILES_ENV ")], sorted(l for l in x if l.startswith("PROFILE "))
be, bp = split(b); ae, ap = split(a)
if len(be) != 1 or len(ae) != 1: sys.exit(1)
bs = set(filter(None, be[0].split(" ", 1)[1].split(","))); as_ = ae[0].split(" ", 1)[1].split(",") if ae[0].split(" ", 1)[1] else []
bl = [x for x in be[0].split(" ", 1)[1].split(",") if x]
if len(as_) != len(set(as_)) or len(bl) != len(set(bl)) or len(bp) != len(set(bp)) or len(ap) != len(set(ap)): sys.exit(1)
if mode == "SAME": sys.exit(0 if (sorted(as_) == sorted(bl) and ap == bp) else 1)
sys.exit(0 if (sorted(as_) == sorted(bl + ["service_resolver_read"]) and ap == sorted(bp + [NEW])) else 1)
CMPEOF
}

# Strict restore. Returns 0 ONLY if every step and every verification passed. Each step is checked; no step result is ignored.
# V6 candidate: trusted prestate is carried in the signed existing release manifest.
# Actual prestate values and independent verdict must be obtained by the entitled custodian.
RELEASE_V7=R189-N8N-RESOLVER-20261215-V7
PAYLOAD_V7=ss_release_n8n_mcp_resolver_20261215_v7.sh
MF_V7=/etc/d007/manifests/$RELEASE_V7.manifest
safe_root_file(){ local m; [ -f "$1" ] && [ ! -L "$1" ] && [ "$(stat -c '%U:%h' -- "$1")" = root:1 ] || return 1; m=$(stat -c %a -- "$1") || return 1; [ $((8#$m & 8#022)) -eq 0 ]; }
safe_root_dir(){ local m; [ -d "$1" ] && [ ! -L "$1" ] && [ "$(stat -c %U -- "$1")" = root ] || return 1; m=$(stat -c %a -- "$1") || return 1; [ $((8#$m & 8#022)) -eq 0 ]; }
mf_field(){ awk -v k="$1" 'index($0,k"=")==1 {n++; v=substr($0,length(k)+2)} END{if(n!=1)exit 1;print v}' "$MF_V7"; }
load_prestate(){
  local p v
  for p in /etc/d007 /etc/d007/manifests /docker /docker/mcp-src "$BKROOT" "$DEP"; do safe_root_dir "$p" || return 1; done
  for p in "$MF_V7" "$MF_V7.sig" /etc/d007/allowed_signers; do safe_root_file "$p" || return 1; done
  ssh-keygen -Y verify -f /etc/d007/allowed_signers -I phil-steward -n d007-release -s "$MF_V7.sig" < "$MF_V7" >/dev/null 2>&1 || return 1
  [ "$(mf_field release_id)" = "$RELEASE_V7" ] && [ "$(mf_field script)" = "$PAYLOAD_V7" ] || return 1
  [ "$(mf_field script_sha256)" = "$(shaf "/usr/local/libexec/d007/$PAYLOAD_V7")" ] || return 1
  TRUSTED_COMPOSE_SHA=$(mf_field prestate_compose_sha256) || return 1
  TRUSTED_PREIMAGE=$(mf_field prestate_image_id) || return 1
  TRUSTED_ENV_SHA=$(mf_field prestate_env_sha256) || return 1
  TRUSTED_INV_SHA=$(mf_field prestate_inventory_sha256) || return 1
  TRUSTED_MANIFEST_SHA=$(shaf "$MF_V7") || return 1
  for v in "$TRUSTED_COMPOSE_SHA" "$TRUSTED_ENV_SHA" "$TRUSTED_INV_SHA" "$TRUSTED_MANIFEST_SHA" "$(mf_field prestate_receipt_sha256)" "$(mf_field d009_verdict_sha256)"; do [[ "$v" =~ ^[0-9a-f]{64}$ ]] || return 1; done
  [[ "$TRUSTED_PREIMAGE" =~ ^sha256:[0-9a-f]{64}$ ]] || return 1
  [ "$(mf_field target_host)" = "$(hostname -f)" ] || return 1
  return 0
}
# Candidate common guard for internal and standalone rollback.
# Invoke under the existing exclusive release lock, before any restore write.
# TRUSTED_COMPOSE_SHA and TRUSTED_PREIMAGE must come from independently bound
# release/prestate evidence, not from the backup directory or caller assertions.
rollback_preflight(){
  local root canon f actual expected img
  root=$(realpath -e -- "$BKROOT") || return 1
  canon=$(realpath -e -- "$BK") || return 1
  [ "$BK" = "$canon" ] && [ "$BKROOT" = "$root" ] && [ ! -L "$BK" ] || return 1
  [ "$(dirname -- "$canon")" = "$root" ] || return 1
  case "$(basename -- "$canon")" in chg-2027-138-resolver-*) ;; *) return 1;; esac
  [ "$(stat -c '%U:%a' -- "$canon")" = root:700 ] || return 1
  for f in n8n_mcp.py docker-compose.yml compose.sha256 image_tag.txt inventory_before.txt release.id env.before manifest.sha256; do
    [ -f "$canon/$f" ] && [ ! -L "$canon/$f" ] && [ -s "$canon/$f" ] || return 1
    [ "$(stat -c '%h' -- "$canon/$f")" = 1 ] || return 1
    [ "$(stat -c '%U' -- "$canon/$f")" = root ] || return 1
    local mode; mode=$(stat -c '%a' -- "$canon/$f") || return 1
    [ $((8#$mode & 8#022)) -eq 0 ] || return 1
  done
  [ "$(cat "$canon/release.id")" = R189-N8N-RESOLVER-20261215-V7 ] || return 1
  printf '%s\n' "$TRUSTED_COMPOSE_SHA" | grep -qxE '[0-9a-f]{64}' || return 1
  printf '%s\n' "$TRUSTED_PREIMAGE" | grep -qxE 'sha256:[0-9a-f]{64}' || return 1
  expected=$(cut -d ' ' -f1 "$canon/compose.sha256") || return 1
  [ "$expected" = "$TRUSTED_COMPOSE_SHA" ] || return 1
  actual=$(sha256sum -- "$canon/docker-compose.yml") || return 1
  [ "${actual%% *}" = "$TRUSTED_COMPOSE_SHA" ] || return 1
  actual=$(sha256sum -- "$canon/n8n_mcp.py") || return 1
  [ "${actual%% *}" = "$LIVE_SHA_EXPECT" ] || return 1
  img=$(cut -d ' ' -f1 "$canon/image_tag.txt") || return 1
  [ "$img" = "$TRUSTED_PREIMAGE" ] || return 1
  [ "$(docker image inspect --format '{{.Id}}' "$img" 2>/dev/null)" = "$TRUSTED_PREIMAGE" ] || return 1
  [ "$(cat "$canon/manifest.sha256")" = "$TRUSTED_MANIFEST_SHA" ] || return 1
  [ "$(shaf "$canon/env.before")" = "$TRUSTED_ENV_SHA" ] || return 1
  [ "$(stat -c '%U:%a' "$canon/env.before")" = root:600 ] || return 1
  [ "$(shaf "$canon/inventory_before.txt")" = "$TRUSTED_INV_SHA" ] || return 1
  return 0
}

restore_all(){
  local C2 SVCIMG i
  load_prestate && rollback_preflight || { say "RB: trusted prestate or backup refused before restore"; return 1; }
  for p in "$SRC" "$COMPOSE" "$NEWENV"; do safe_root_file "$p" || return 1; done
  cp -p -- "$BK/n8n_mcp.py" "$SRC" || return 1
  cp -p -- "$BK/docker-compose.yml" "$COMPOSE" || return 1
  cp -p -- "$BK/env.before" "$NEWENV" || return 1
  [ "$(shaf "$SRC")" = "$LIVE_SHA_EXPECT" ] && [ "$(shaf "$COMPOSE")" = "$TRUSTED_COMPOSE_SHA" ] && [ "$(shaf "$NEWENV")" = "$TRUSTED_ENV_SHA" ] || return 1
  dc config >/dev/null 2>&1 || return 1
  SVCIMG=$(dc config --images 2>/dev/null | grep -E '(^|/)mcp-vps-n8n-mcp(:|$)') || return 1
  [ -n "$SVCIMG" ] && [ "$(printf '%s\n' "$SVCIMG" | wc -l)" = 1 ] || return 1
  docker tag "$TRUSTED_PREIMAGE" "$SVCIMG" && dc up -d --no-deps --no-build n8n-mcp >/dev/null 2>&1 || return 1
  C2=""
  for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 5
    C2=$(docker ps -q --no-trunc --filter label=com.docker.compose.project=mcp-vps --filter label=com.docker.compose.service=n8n-mcp) || return 1
    if [ -n "$C2" ] && [ "$(printf '%s\n' "$C2" | wc -l)" = 1 ] && [ "$(docker inspect -f '{{.State.Running}}' "$C2" 2>/dev/null)" = true ] && docker exec -w /app "$C2" python3 -c 'import n8n_mcp' >/dev/null 2>&1; then break; fi
    C2=""
  done
  [ -n "$C2" ] && [ "$(docker inspect -f '{{.Image}}' "$C2" 2>/dev/null)" = "$TRUSTED_PREIMAGE" ] || return 1
  [ "$(docker exec "$C2" sha256sum /app/n8n_mcp.py 2>/dev/null | cut -d' ' -f1)" = "$LIVE_SHA_EXPECT" ] || return 1
  local rb_inv; rb_inv=$(mktemp "$BK/inventory_rollback.XXXXXX") || return 1
  inv "$C2" > "$rb_inv" 2>/dev/null && cmp_inventory "$BK/inventory_before.txt" "$rb_inv" SAME || return 1
  return 0
}

exec 9>/var/lock/ss-n8n-mcp-resolver-release.lock || { say "ABORT cannot open shared lock"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
flock -n 9 || { say "ABORT release or another rollback holds the shared lock"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
BK="${1:-}"
case "$BK" in "$BKROOT"/chg-2027-138-resolver-*) ;; *) say "ABORT backup dir must be named and under $BKROOT"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1;; esac
[ -d "$BK" ] && [ ! -L "$BK" ] || { say "ABORT backup dir missing or a symlink"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
[ "$(cat "$BK/release.id" 2>/dev/null)" = "R189-N8N-RESOLVER-20261215-V7" ] || { say "ABORT backup is not from release R189-N8N-RESOLVER-20261215-V7"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
say "using exact backup $BK (pointer says: $(cat "$BKROOT/chg-2027-138-resolver.LATEST" 2>/dev/null))"
# Standalone recovery: requires a SEPARATE, signed, one-use recovery manifest (namespace d007-recovery) that binds this exact script,
# the exact backup directory, the original release manifest and a short expiry. The original deployment manifest is never a recovery release.
RECOVERY_ID=R189-N8N-RESOLVER-20261215-V7-RECOVERY
RMF=/etc/d007/manifests/$RECOVERY_ID.manifest
rmf_field(){ awk -v k="$1" 'index($0,k"=")==1 {n++; v=substr($0,length(k)+2)} END{if(n!=1)exit 1;print v}' "$RMF"; }
utc_epoch(){ local raw="$1" e rt; printf '%s' "$raw" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$' || return 1; e=$(LC_ALL=C date -u -d "$raw" +%s 2>/dev/null) || return 1; rt=$(LC_ALL=C date -u -d "@$e" +%FT%TZ) || return 1; [ "$rt" = "$raw" ] || return 1; printf '%s\n' "$e"; }
load_recovery(){
  local p now iss exp
  for p in "$RMF" "$RMF.sig"; do safe_root_file "$p" || return 1; done
  ssh-keygen -Y verify -f /etc/d007/allowed_signers -I phil-steward -n d007-recovery -s "$RMF.sig" < "$RMF" >/dev/null 2>&1 || return 1
  [ "$(rmf_field recovery_id)" = "$RECOVERY_ID" ] && [ "$(rmf_field release_id)" = "$RELEASE_V7" ] || return 1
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
