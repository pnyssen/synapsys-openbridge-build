#!/usr/bin/env bash
# v6 (candidate): validates backup compose hash record and a non-empty prestate inventory BEFORE any copy; empty inventories never compare equal.
# D007 ROLLBACK v5 for the n8n MCP resolver release. Usage: ss_rollback...v5.sh BACKUP_DIR. Restores from the EXACT named backup of release R189-N8N-RESOLVER-20261214-V5 (not a mutable pointer), under the same lock as the release, and ASSERTS restoration only after verification.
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
if mode == "SAME" and (not bl or not bp or not as_ or not ap): sys.exit(1)
if mode == "SAME": sys.exit(0 if (sorted(as_) == sorted(bl) and ap == bp) else 1)
sys.exit(0 if (sorted(as_) == sorted(bl + ["service_resolver_read"]) and ap == sorted(bp + [NEW])) else 1)
CMPEOF
}

# Strict restore. Returns 0 ONLY if every step and every verification passed. Each step is checked; no step result is ignored.
restore_all(){
  local ok=1 bsrc bcomp
  bsrc="$BK/n8n_mcp.py"; bcomp="$BK/docker-compose.yml"
  [ "$(shaf "$bsrc")" = "$LIVE_SHA_EXPECT" ] || { say "RB: backup source hash is not the expected pre-release hash"; return 1; }
  [ -f "$bcomp" ] && [ -f "$BK/compose.sha256" ] || { say "RB: backup compose or hash record missing"; return 1; }
  local crec; crec=$(cut -d' ' -f1 "$BK/compose.sha256" 2>/dev/null)
  printf '%s' "$crec" | grep -qE '^[a-f0-9]{64}$' || { say "RB: compose hash record malformed; nothing copied"; return 1; }
  [ "$(shaf "$bcomp")" = "$crec" ] || { say "RB: backup compose does not match its recorded hash; nothing copied"; return 1; }
  [ -s "$BK/inventory_before.txt" ] && cmp_inventory "$BK/inventory_before.txt" "$BK/inventory_before.txt" SAME || { say "RB: prestate inventory missing, empty or invalid; nothing copied"; return 1; }
  cp -p "$bsrc" "$SRC" || { say "RB: step failed: restore source"; ok=0; }
  cp -p "$bcomp" "$COMPOSE" || { say "RB: step failed: restore compose"; ok=0; }
  if [ -e "$NEWENV" ]; then mv "$NEWENV" "$NEWENV.disabled.$TS" || { say "RB: step failed: disable env file"; ok=0; }; fi
  [ "$(shaf "$SRC")" = "$LIVE_SHA_EXPECT" ] || { say "RB: host source hash not restored"; ok=0; }
  [ "$(shaf "$COMPOSE")" = "$(cut -d' ' -f1 "$BK/compose.sha256")" ] || { say "RB: compose hash not restored"; ok=0; }
  [ ! -e "$NEWENV" ] || { say "RB: env file still active"; ok=0; }
  dc config >/dev/null 2>&1 || { say "RB: restored compose config invalid"; ok=0; }
  local PREIMG SVCIMG PINNED; PINNED=0; PREIMG=$(cut -d' ' -f1 "$BK/image_tag.txt" 2>/dev/null); SVCIMG=$(dc config --images 2>/dev/null | grep -E '(^|/)mcp-vps-n8n-mcp(:|$)' | head -1)
  if [ -n "$PREIMG" ] && [ -n "$SVCIMG" ] && docker image inspect "$PREIMG" >/dev/null 2>&1 && docker tag "$PREIMG" "$SVCIMG" && dc up -d --no-deps --no-build n8n-mcp >/dev/null 2>&1; then PINNED=1; say "RB: restored from pinned prestate image $PREIMG"
  else say "RB: pinned prestate image path unavailable; rebuilding from restored source"; dc up -d --build --no-deps n8n-mcp >/dev/null 2>&1 || { say "RB: step failed: rebuild/restart"; ok=0; }; fi
  local C2 i; C2=""; for i in 1 2 3 4 5 6 7 8 9 10 11 12; do sleep 5; C2=$(cname); [ -n "$C2" ] && [ "$(docker inspect -f '{{.State.Running}}' "$C2" 2>/dev/null)" = true ] && docker exec -w /app "$C2" python3 -c 'import n8n_mcp' >/dev/null 2>&1 && break; C2=""; done
  [ -n "$C2" ] || { say "RB: container not healthy after rollback"; ok=0; }
  if [ -n "$C2" ]; then
    [ "$(docker exec "$C2" sha256sum /app/n8n_mcp.py 2>/dev/null | cut -d' ' -f1)" = "$LIVE_SHA_EXPECT" ] || { say "RB: container source hash not restored"; ok=0; }
    if [ "$PINNED" = 1 ]; then [ "$(docker inspect -f '{{.Image}}' "$C2" 2>/dev/null)" = "$PREIMG" ] || { say "RB: running image is not the recorded prestate image"; ok=0; }; fi
    if [ -s "$BK/inventory_before.txt" ]; then inv "$C2" > "$BK/inventory_rollback.txt" 2>/dev/null && cmp_inventory "$BK/inventory_before.txt" "$BK/inventory_rollback.txt" SAME || { say "RB: profile inventory differs from prestate"; ok=0; }; else say "RB: no prestate inventory to compare"; ok=0; fi
  fi
  [ "$ok" = 1 ] && return 0 || return 1
}

exec 9>/var/lock/ss-n8n-mcp-resolver-release.lock || { say "ABORT cannot open shared lock"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
flock -n 9 || { say "ABORT release or another rollback holds the shared lock"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
BK="${1:-}"
case "$BK" in "$BKROOT"/chg-2027-138-resolver-*) ;; *) say "ABORT backup dir must be named and under $BKROOT"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1;; esac
[ -d "$BK" ] && [ ! -L "$BK" ] || { say "ABORT backup dir missing or a symlink"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
[ "$(cat "$BK/release.id" 2>/dev/null)" = "R189-N8N-RESOLVER-20261214-V5" ] || { say "ABORT backup is not from release R189-N8N-RESOLVER-20261214-V5"; say "RESULT: ROLLBACK_NOT_STARTED"; exit 1; }
say "using exact backup $BK (pointer says: $(cat "$BKROOT/chg-2027-138-resolver.LATEST" 2>/dev/null))"
if restore_all; then say "ROLLBACK_RESTORED_VERIFIED"; say "RESULT: ROLLED_BACK_VERIFIED"; exit 0
else say "ROLLBACK_FAILED_MANUAL_INTERVENTION_REQUIRED backup=$BK"; say "RESULT: ROLLBACK_NOT_VERIFIED"; exit 30; fi
