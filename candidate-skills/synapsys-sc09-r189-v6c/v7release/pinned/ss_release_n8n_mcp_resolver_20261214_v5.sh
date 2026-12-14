#!/usr/bin/env bash
# D007 RELEASE v5 (runs as root via d007-run). CHG-2027-138 parent, CHG-2027-088 profile lineage, Release 189.
# v5 integrates D007 authority-binding candidate (v5: duplicate-key refusal, strict backend identity) 5c76da7b...59a2 (server-held authority_reference, strict result scope) and a pinned-image rollback. Successor to v3 (D007 contract contradiction) and v2 (D009 HOLD 14 Dec: R01-R06 residuals, verdict f2d2bbc2...3587 + supplement) and v1 (HOLD e6a3caa1...59d8). Effect: add read-only tool resolve_service_diagnostic + profile
# service_resolver_read to the LIVE n8n_mcp.py; restart ONLY the n8n-mcp container. Prints no secret and no raw response.
# Precondition: Steward-created env file with HEADER and VALUE only. Fails closed; rollback is asserted only after verification.
set -u -o pipefail
umask 077
ADAPTER_SHA_EXPECT=5c76da7b20f5cfdb287194370ee0739138c9b3eb94be7488d494a7da959659a2
PATCHED_SHA_EXPECT=""
ANCHOR='/docker/mcp-src/deploy/mcp-vps/.chg-2027-138-validator-canary.env'
TS=$(date -u +%Y%m%dT%H%M%SZ)
APPLIED=0; BK=""; D=""; C=""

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
restore_all(){
  local ok=1 bsrc bcomp
  bsrc="$BK/n8n_mcp.py"; bcomp="$BK/docker-compose.yml"
  [ "$(shaf "$bsrc")" = "$LIVE_SHA_EXPECT" ] || { say "RB: backup source hash is not the expected pre-release hash"; return 1; }
  [ -f "$bcomp" ] && [ -f "$BK/compose.sha256" ] || { say "RB: backup compose or hash record missing"; return 1; }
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

cleanup(){ [ -n "$D" ] && rm -rf "$D"; }
finish_failed(){ # $1 reason
  say "FAIL: $1"
  trap '' INT TERM HUP
  if [ "$APPLIED" = 1 ] && [ -n "$BK" ]; then
    if restore_all; then say "ROLLBACK_RESTORED_VERIFIED"; cleanup; say "RESULT: FAILED_ROLLED_BACK_VERIFIED"; exit 1
    else say "ROLLBACK_FAILED_MANUAL_INTERVENTION_REQUIRED backup=$BK"; cleanup; say "RESULT: FAILED_ROLLBACK_NOT_VERIFIED"; exit 30; fi
  fi
  cleanup; say "RESULT: FAILED_NOTHING_APPLIED"; exit 1
}
trap 'finish_failed "interrupted by signal"' INT TERM HUP
abort(){ say "ABORT: $1"; cleanup; say "RESULT: NOT_STARTED"; exit 1; }
exec 9>/var/lock/ss-n8n-mcp-resolver-release.lock || abort "cannot open lock"
flock -n 9 || abort "another release run holds the lock"

say "== 1 preconditions (nothing modified yet)"
C=$(cname); [ -n "$C" ] || abort "no n8n-mcp container"
CID=$(docker inspect --format '{{.Id}}' "$C") || abort "inspect failed"
NSVC=$(docker ps -q --no-trunc --filter label=com.docker.compose.project=mcp-vps --filter label=com.docker.compose.service=n8n-mcp | wc -l)
[ "$NSVC" = 1 ] && [ "$(docker ps -q --no-trunc --filter label=com.docker.compose.service=n8n-mcp --filter label=com.docker.compose.project=mcp-vps)" = "$CID" ] || abort "compose service n8n-mcp is not exactly one container"
[ "$(shaf "$SRC")" = "$LIVE_SHA_EXPECT" ] || abort "live source hash differs from expected"
[ "$(docker exec "$C" sha256sum /app/n8n_mcp.py | cut -d' ' -f1)" = "$LIVE_SHA_EXPECT" ] || abort "container source differs"
[ -f "$NEWENV" ] && [ ! -L "$NEWENV" ] || abort "env file missing or a symlink"
[ "$(stat -c '%U:%a' "$NEWENV")" = "root:600" ] || abort "env file must be root:600"
[ "$(grep -c '' "$NEWENV")" = 2 ] || abort "env file must have exactly two lines"
[ "$(grep -c "^N8N_WEBHOOK_AUTH_SERVICE_RESOLVER_READ_HEADER='X-Resolver-Read'$" "$NEWENV")" = 1 ] || abort "env HEADER line is not exactly the expected single line"
[ "$(grep -cE "^N8N_WEBHOOK_AUTH_SERVICE_RESOLVER_READ_VALUE='[^'[:space:]]{32,}'$" "$NEWENV")" = 1 ] || abort "env VALUE line is not exactly one plausible value"
[ "$(grep -c "$ANCHOR" "$COMPOSE")" = 1 ] || abort "compose anchor not unique"
COMPOSE_SHA=$(shaf "$COMPOSE"); [ -n "$COMPOSE_SHA" ] || abort "cannot hash compose"
dc config >/dev/null 2>&1 || abort "compose config invalid before change"
mkdir -p "$BKROOT" && BK=$(mktemp -d "$BKROOT/chg-2027-138-resolver-$TS.XXXXXX") || abort "cannot create unique backup dir"
inv "$C" > "$BK/inventory_before.txt" || abort "cannot read profile inventory before change"
grep -q "^PROFILE " "$BK/inventory_before.txt" || abort "empty profile inventory"
[ "$(grep -c "enabled=1" "$BK/inventory_before.txt")" -ge 5 ] || abort "fewer than five enabled profiles before change"
grep -q "^PROFILE service_resolver_read" "$BK/inventory_before.txt" && abort "resolver profile already present"
others "$CID" > "$BK/others_before.txt"
( cd "$DEP" && git status --short 2>&1 ) > "$BK/dirty_tree_before.txt" 2>&1 || true
say "prestate: container=$C compose_sha=$COMPOSE_SHA profiles_enabled=$(grep -c 'enabled=1' "$BK/inventory_before.txt") other_containers=$(wc -l < "$BK/others_before.txt")"
say "dirty-tree exception recorded: the checkout is already dirty (n8n_mcp.py, docker-compose.yml); the pull deployer refuses it; this release adds no new tracked-file state beyond the same two files"

say "== 2 backup (unique, verified)"
cp -p "$SRC" "$BK/n8n_mcp.py" && cp -p "$COMPOSE" "$BK/docker-compose.yml" || abort "backup copy failed"
[ "$(shaf "$BK/n8n_mcp.py")" = "$LIVE_SHA_EXPECT" ] && [ "$(shaf "$BK/docker-compose.yml")" = "$COMPOSE_SHA" ] || abort "backup hash mismatch"
echo "$COMPOSE_SHA  docker-compose.yml" > "$BK/compose.sha256"
IMG=$(docker inspect --format '{{.Image}}' "$C") && docker tag "$IMG" "mcp-vps-n8n-mcp:ss-prev-$TS" || abort "image tag failed"
echo "$IMG mcp-vps-n8n-mcp:ss-prev-$TS" > "$BK/image_tag.txt"
echo "$BK" > "$BKROOT/chg-2027-138-resolver.LATEST" || abort "cannot write latest pointer"
echo "R189-N8N-RESOLVER-20261214-V5" > "$BK/release.id" || abort "cannot write release id"
( cd "$BK" && sha256sum n8n_mcp.py docker-compose.yml )

say "== 3 build patched source in scratch; verify before install"
D=$(mktemp -d /tmp/ss-rel.XXXXXX) || abort "mktemp failed"
cat > "$D/adapter.py" <<'ADAPTER_EOF'
# Additive scoped resolver adapted to the LIVE n8n_mcp.py helpers (source 82304e51...a813).
# Insert once, before the module's main/_configure_http_kwargs section. Adds one tool, one profile entry; changes nothing else.
# Reuses live _ss_webhook_auth_headers (exact path + profile-enabled checks), _request(send_api_key=False, redact_response=True), _secret_values.
_RESOLVER_PATH = 'synapsys-universal-service-execution-resolver-v2'
_RESOLVER_PROFILE = 'service_resolver_read'
_RESOLVER_BINDINGS_ENV = 'N8N_SERVICE_RESOLVER_READ_BINDINGS'
_SS_WEBHOOK_PROFILES = {**_SS_WEBHOOK_PROFILES, _RESOLVER_PROFILE: ("N8N_WEBHOOK_AUTH_SERVICE_RESOLVER_READ_", frozenset({_RESOLVER_PATH}))}


def _resolver_unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('RESOLVER_DUPLICATE_CONFIG_KEY')
        out[key] = value
    return out


def _resolver_read_body(binding_id):
    if not isinstance(binding_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', binding_id):
        raise ValueError('RESOLVER_BINDING_INVALID')
    try:
        raw = os.environ.get(_RESOLVER_BINDINGS_ENV, '')
        if not raw or len(raw) > 65536:
            raise ValueError()
        bindings = json.loads(raw, object_pairs_hook=_resolver_unique_object)
        if not isinstance(bindings, dict):
            raise ValueError()
        b = bindings[binding_id]
    except (ValueError, KeyError, TypeError):
        raise ValueError('RESOLVER_BINDING_UNAVAILABLE') from None
    required = {'service_code', 'context_id', 'expected_method_id', 'work_object_id', 'goal_anchor', 'critical_path_stage', 'expected_outcome', 'authority_reference'}
    if not isinstance(b, dict) or set(b) != required:
        raise ValueError('RESOLVER_BINDING_INVALID')
    for k in ('context_id', 'expected_method_id'):
        if type(b[k]) is not int or b[k] <= 0:
            raise ValueError('RESOLVER_BINDING_INVALID')
    for k in required - {'context_id', 'expected_method_id'}:
        if not isinstance(b[k], str) or not b[k].strip() or len(b[k]) > 2048 or any(c in b[k] for c in '\r\n\0'):
            raise ValueError('RESOLVER_BINDING_INVALID')
    return {**b, 'enforcement_class': 'E1', 'effect_class': 'read_only', 'evidence_ceiling': 'READ_ONLY_DIAGNOSTIC'}


@mcp.tool()
def resolve_service_diagnostic(binding_id: str) -> dict:
    """Resolve one server-registered read-only Service demand. No dispatch.

    Diagnostic only, never release authority. Requires the D007 exact release and
    the host-held service_resolver_read profile; this function grants neither.
    """
    body = _resolver_read_body(binding_id)
    if any(v in binding_id for v in _secret_values()):
        raise ValueError('RESOLVER_BINDING_INVALID')
    headers = _ss_webhook_auth_headers(_RESOLVER_PROFILE, _RESOLVER_PATH)
    result = _request('POST', f'/webhook/{_RESOLVER_PATH}', body, headers=headers, redact_response=True, send_api_key=False)
    if not isinstance(result, dict):
        raise ValueError('RESOLVER_RESULT_INVALID')
    if ('dispatch_permitted' in result and result['dispatch_permitted'] is not False) or ('diagnostic_only' in result and result['diagnostic_only'] is not True):
        raise ValueError('RESOLVER_RESULT_SCOPE_CONTRADICTION')
    service, gate = result.get('service'), result.get('context_gate')
    status = result.get('status')
    if not isinstance(service, dict) or service.get('code') != body['service_code'] or not isinstance(gate, dict):
        raise ValueError('RESOLVER_RESULT_IDENTITY_INVALID')
    if type(gate.get('context_id')) is not int or gate['context_id'] != body['context_id'] or not isinstance(gate.get('faults'), list):
        raise ValueError('RESOLVER_RESULT_CONTEXT_INVALID')
    if status == 'EXECUTION_PROFILE_RESOLVED':
        if gate.get('faults') or gate.get('activation_status') != 'active' or gate.get('method_state') != 'BOUND' or type(gate.get('activation_id')) is not int or gate['activation_id'] <= 0 or type(gate.get('effective_method_id')) is not int or gate['effective_method_id'] != body['expected_method_id']:
            raise ValueError('RESOLVER_RESULT_BINDING_INVALID')
    elif status == 'SERVICE_CONTEXT_GATE_HOLD':
        if not gate['faults'] or result.get('next_state') != 'HELD':
            raise ValueError('RESOLVER_RESULT_HOLD_INVALID')
    else:
        raise ValueError('RESOLVER_RESULT_STATUS_INVALID')
    return {'diagnostic_only': True, 'dispatch_permitted': False, 'result': result}
ADAPTER_EOF
[ "$(shaf "$D/adapter.py")" = "$ADAPTER_SHA_EXPECT" ] || abort "adapter hash mismatch"
cp "$SRC" "$D/live.py" || abort "copy live source"
[ "$(shaf "$D/live.py")" = "$LIVE_SHA_EXPECT" ] || abort "live copy hash mismatch"
python3 -I - "$D" <<'PYEOF' || abort "patch build failed"
import sys,ast
d=sys.argv[1]; s=open(d+'/live.py').read(); a=open(d+'/adapter.py').read()
assert 'resolve_service_diagnostic' not in s
m=s.rfind('\nif __name__'); assert m>0
out=s[:m]+'\n\n'+a+'\n'+s[m:]
ast.parse(out); open(d+'/patched.py','w').write(out)
assert all(l in out for l in s.splitlines())
PYEOF
python3 -m py_compile "$D/patched.py" || abort "py_compile failed"
PATCHED_SHA_EXPECT=$(shaf "$D/patched.py"); [ -n "$PATCHED_SHA_EXPECT" ] || abort "cannot hash patched source"
say "patched source is a pure function of live $LIVE_SHA_EXPECT and adapter $ADAPTER_SHA_EXPECT; patched sha256 $PATCHED_SHA_EXPECT"
[ "$(shaf "$COMPOSE")" = "$COMPOSE_SHA" ] || abort "compose changed since preflight"

say "== 4 apply"
APPLIED=1
cp "$D/patched.py" "$SRC" || finish_failed "install source"
[ "$(shaf "$SRC")" = "$PATCHED_SHA_EXPECT" ] || finish_failed "installed source hash"
python3 -I - "$NEWENV" "$C" <<'ENVEOF' || finish_failed "env append"
import sys, json, subprocess
path, c = sys.argv[1], sys.argv[2]
old = subprocess.run(["docker", "exec", c, "printenv", "N8N_WEBHOOK_AUTH_PROFILES"], capture_output=True, text=True, check=True).stdout.strip()
profs = [p.strip() for p in old.split(",") if p.strip()]
assert profs and "service_resolver_read" not in profs and all(p.replace("_", "").isalnum() for p in profs)
base = {"service_code": "SC-09", "context_id": 1, "expected_method_id": 11, "work_object_id": "WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001", "goal_anchor": "Autonomous goal portfolio control under CHG-2027-138", "critical_path_stage": "SC-09 unattended cycle readiness diagnostic", "expected_outcome": "Resolver confirms CTX-SS to SC-09 activation with method 11, read-only diagnostic", "authority_reference": "RETURN_D001_SC09_COMMON_GATE_RUNTIME_ELIGIBILITY_DECISION_V1 / RELEASE_D007_SC09_COMMON_GATE_RUNTIME_ELIGIBILITY_V1"}
b = {"ctxss-sc09-diag": base, "ctxss-sc09-mismatch": dict(base, expected_method_id=12), "ctxss-sc09-noctx": dict(base, context_id=999999)}
lines = ["N8N_WEBHOOK_AUTH_PROFILES='" + ",".join(profs + ["service_resolver_read"]) + "'",
         "N8N_WEBHOOK_AUTH_SERVICE_RESOLVER_READ_PATHS='synapsys-universal-service-execution-resolver-v2'",
         "N8N_SERVICE_RESOLVER_READ_BINDINGS='" + json.dumps(b, separators=(",", ":")) + "'"]
with open(path, "a") as f: f.write("\n".join(lines) + "\n")
ENVEOF
chmod 600 "$NEWENV" && [ "$(stat -c '%U:%a' "$NEWENV")" = "root:600" ] || finish_failed "env file mode after append"
sed -i "\#- $ANCHOR#a\\      - /docker/mcp-src/deploy/mcp-vps/.chg-2027-138-resolver-read.env" "$COMPOSE" || finish_failed "compose edit"
[ "$(grep -c "chg-2027-138-resolver-read.env" "$COMPOSE")" = 1 ] || finish_failed "compose edit count"
dc config >/dev/null 2>&1 || finish_failed "compose config invalid after edit"
say "compose diff vs backup:"; diff "$BK/docker-compose.yml" "$COMPOSE"

say "== 5 container-only restart"
dc up -d --build --no-deps n8n-mcp >/dev/null 2>&1 || finish_failed "compose up"
C=""; for i in 1 2 3 4 5 6 7 8 9 10 11 12; do sleep 5; C=$(cname); [ -n "$C" ] && [ "$(docker inspect -f '{{.State.Running}}' "$C" 2>/dev/null)" = true ] && docker exec -w /app "$C" python3 -c 'import n8n_mcp' >/dev/null 2>&1 && break; C=""; done
[ -n "$C" ] || finish_failed "container not healthy after restart"
docker ps --format '{{.Names}} {{.Status}}' | grep "$C"
NCID=$(docker inspect --format '{{.Id}}' "$C") || finish_failed "inspect after restart"
[ "$(docker exec "$C" sha256sum /app/n8n_mcp.py | cut -d' ' -f1)" = "$PATCHED_SHA_EXPECT" ] || finish_failed "container source hash"
others "$NCID" > "$BK/others_after.txt"
cmp -s "$BK/others_before.txt" "$BK/others_after.txt" && say "other containers: ids, restart counts and start times unchanged ($(wc -l < "$BK/others_after.txt"))" || finish_failed "another container changed (id, restart count or start time)"

say "== 6 inventory and native tests (booleans only)"
inv "$C" > "$BK/inventory_after.txt" || finish_failed "inventory after"
cmp_inventory "$BK/inventory_before.txt" "$BK/inventory_after.txt" ADDED || finish_failed "profile inventory is not exactly before plus resolver"
awk '/^PROFILE / && !/service_resolver_read/ && !d {sub(/enabled=1/,"enabled=0"); d=1} {print}' "$BK/inventory_after.txt" > "$D/mut1.txt"
cmp -s "$D/mut1.txt" "$BK/inventory_after.txt" && finish_failed "comparator self-test fixture unchanged"
cmp_inventory "$BK/inventory_before.txt" "$D/mut1.txt" ADDED && finish_failed "comparator self-test: a disabled profile was not detected"
grep -v "^PROFILE w15_dispatch" "$BK/inventory_after.txt" > "$D/mut2.txt"
cmp_inventory "$BK/inventory_before.txt" "$D/mut2.txt" ADDED && finish_failed "comparator self-test: a removed profile was not detected"
awk '/^PROFILE / && !d {print; d=1} {print}' "$BK/inventory_after.txt" > "$D/mut3.txt"
cmp -s "$D/mut3.txt" "$BK/inventory_after.txt" && finish_failed "comparator self-test fixture 3 unchanged"
cmp_inventory "$BK/inventory_before.txt" "$D/mut3.txt" ADDED && finish_failed "comparator self-test: a duplicated profile line was not detected"
say "inventory: exactly the prior profile set plus service_resolver_read; comparator self-tests detect removal and override"
docker exec -i -w /app "$C" python3 - > "$D/test.out" 2>&1 <<'TESTEOF'
import sys, os, json
sys.path.insert(0, '/app')
import n8n_mcp as m
f = getattr(m.resolve_service_diagnostic, 'fn', m.resolve_service_diagnostic)
ok = True
VAL = os.environ.get('N8N_WEBHOOK_AUTH_SERVICE_RESOLVER_READ_VALUE', '')
def chk(name, cond):
    global ok; ok = ok and bool(cond); print(('PASS ' if cond else 'FAIL ') + name)
def err(fn, *a):
    try: fn(*a); return None
    except Exception as e: return str(e)
profs = {p.strip() for p in os.environ.get('N8N_WEBHOOK_AUTH_PROFILES','').split(',') if p.strip()}
chk('T0 resolver secret present in container env and not logged here', len(VAL) >= 32)
n_ok = 0; n_ref = 0; n_bad = 0
for p, (prefix, paths) in sorted(m._SS_WEBHOOK_PROFILES.items()):
    if p not in profs: continue
    for path in sorted(paths):
        try:
            h = m._ss_webhook_auth_headers(p, path)
            if isinstance(h, dict) and len(h) >= 1 and all(isinstance(v, str) and v for v in h.values()): n_ok += 1
            else: n_bad += 1
        except Exception: n_bad += 1
    for q, (_, qpaths) in m._SS_WEBHOOK_PROFILES.items():
        if q == p: continue
        for qp in sorted(set(qpaths) - set(paths)):
            e = err(m._ss_webhook_auth_headers, p, qp)
            if e is not None and e.startswith('AUTH_'): n_ref += 1
            else: n_bad += 1
chk('P1 every enabled profile resolves each approved path (%d) and refuses every other profile path (%d); failures=%d' % (n_ok, n_ref, n_bad), n_bad == 0 and n_ok >= 8 and n_ref >= 8)
chk('N2 bad binding id refused', err(m._resolver_read_body, 'bad id!') == 'RESOLVER_BINDING_INVALID')
chk('N3 unknown binding refused', err(m._resolver_read_body, 'nope') == 'RESOLVER_BINDING_UNAVAILABLE')
chk('N4 resolver profile refuses a path of another profile', (err(m._ss_webhook_auth_headers, 'service_resolver_read', 'dispatch-submit') or '').startswith('AUTH_PATH_NOT_ALLOWED'))
chk('N5 other profile refuses the resolver path', (err(m._ss_webhook_auth_headers, 'w15_dispatch', 'synapsys-universal-service-execution-resolver-v2') or '').startswith('AUTH_PATH_NOT_ALLOWED'))
try:
    m._request('POST', '/webhook/synapsys-universal-service-execution-resolver-v2', {}, headers=None, redact_response=True, send_api_key=False); e6 = 'ACCEPTED'
except Exception as ex: e6 = str(ex)
chk('N6 unauthenticated call to the resolver webhook is rejected with a redacted error', e6 in ('AUTH_WEBHOOK_HTTP_ERROR status=401', 'AUTH_WEBHOOK_HTTP_ERROR status=403') and VAL not in e6)
def call(b):
    try: return f(b), None
    except Exception as ex: return None, str(ex)
def gate(r):
    res = (r or {}).get('result') if isinstance(r, dict) else None
    cg = res.get('context_gate') if isinstance(res, dict) else None
    return res, cg
r, e = call('ctxss-sc09-diag'); res, cg = gate(r)
good = (r is not None and r.get('diagnostic_only') is True and r.get('dispatch_permitted') is False and isinstance(res, dict) and res.get('dispatch_permitted') is not True and res.get('diagnostic_only') is not False and isinstance(cg, dict)
        and res.get('status') == 'EXECUTION_PROFILE_RESOLVED' and isinstance(res.get('service'), dict) and res['service'].get('code') == 'SC-09'
        and cg.get('context_id') == 1 and cg.get('activation_status') == 'active' and cg.get('effective_method_id') == 11 and cg.get('method_state') == 'BOUND' and cg.get('faults') == [])
chk('T1 positive: resolver returns EXECUTION_PROFILE_RESOLVED for SC-09, context 1, method 11 BOUND, no faults', good)
r2, e2 = call('ctxss-sc09-mismatch'); res2, cg2 = gate(r2)
chk('T2 contradiction: wrong expected method is HELD with EFFECTIVE_METHOD_MISMATCH', isinstance(res2, dict) and r2.get('dispatch_permitted') is False and res2.get('dispatch_permitted') is not True and res2.get('diagnostic_only') is not False and res2.get('status') == 'SERVICE_CONTEXT_GATE_HOLD' and isinstance(cg2, dict) and 'EFFECTIVE_METHOD_MISMATCH' in (cg2.get('faults') or []))
r3, e3 = call('ctxss-sc09-noctx'); res3, cg3 = gate(r3)
chk('T3 denial: unknown context is HELD with CONTEXT_SERVICE_ACTIVATION_MISSING_OR_NOT_ACTIVE', isinstance(res3, dict) and r3.get('dispatch_permitted') is False and res3.get('dispatch_permitted') is not True and res3.get('diagnostic_only') is not False and res3.get('status') == 'SERVICE_CONTEXT_GATE_HOLD' and isinstance(cg3, dict) and 'CONTEXT_SERVICE_ACTIVATION_MISSING_OR_NOT_ACTIVE' in (cg3.get('faults') or []))
def withb(js):
    old = os.environ.get('N8N_SERVICE_RESOLVER_READ_BINDINGS')
    os.environ['N8N_SERVICE_RESOLVER_READ_BINDINGS'] = js
    try: return err(m._resolver_read_body, 'x1')
    finally:
        if old is None: os.environ.pop('N8N_SERVICE_RESOLVER_READ_BINDINGS', None)
        else: os.environ['N8N_SERVICE_RESOLVER_READ_BINDINGS'] = old
okb = {"service_code": "SC-09", "context_id": 1, "expected_method_id": 11, "work_object_id": "W", "goal_anchor": "g", "critical_path_stage": "s", "expected_outcome": "o", "authority_reference": "REF"}
chk('N7 binding without authority_reference refused', withb(json.dumps({k: v for k, v in okb.items() if k != 'authority_reference'}).join(['{"x1":', '}'])) == 'RESOLVER_BINDING_INVALID')
chk('N8 binding with empty authority_reference refused', withb('{"x1":' + json.dumps(dict(okb, authority_reference='  ')) + '}') == 'RESOLVER_BINDING_INVALID')
chk('N9 binding with foreign extra key refused', withb('{"x1":' + json.dumps(dict(okb, extra='x')) + '}') == 'RESOLVER_BINDING_INVALID')
chk('N10 well-formed binding accepted', withb('{"x1":' + json.dumps(okb) + '}') is None)
chk('N11 duplicate binding key refused (strict unique configuration)', withb('{"x1":' + json.dumps(okb) + ',"x1":' + json.dumps(dict(okb, authority_reference='OTHER')) + '}') == 'RESOLVER_BINDING_UNAVAILABLE')
blob = json.dumps([r, r2, r3, e, e2, e3, e6], default=str)
chk('T4 the secret value is absent from every returned payload and error', VAL not in blob)
print('ALL_PASS' if ok else 'SOME_FAIL')
sys.exit(0 if ok else 1)
TESTEOF
TRC=$?
grep -E '^(PASS|FAIL) [A-Z][0-9]|^(ALL_PASS|SOME_FAIL)$' "$D/test.out" | cut -c1-200 | sed -E 's/[^[:print:]]//g'
[ "$TRC" = 0 ] && grep -q '^ALL_PASS$' "$D/test.out" || finish_failed "container native tests"
say "== 7 leak check (secret never on argv; file patterns; log retrieval errors fail)"
PF=$(mktemp "$D/pat.XXXXXX"); sed -nE "s/^N8N_WEBHOOK_AUTH_SERVICE_RESOLVER_READ_VALUE='(.*)'$/\1/p" "$NEWENV" > "$PF"
[ "$(grep -c '' "$PF")" = 1 ] && [ -s "$PF" ] || finish_failed "leak pattern construction"
docker logs "$C" > "$D/logs.txt" 2>&1 || finish_failed "log retrieval failed"
[ -s "$D/logs.txt" ] || say "note: container logs empty"
for F in "$D/logs.txt" "$D/test.out" "$BK/inventory_after.txt" "$BK/inventory_before.txt"; do grep -F -f "$PF" "$F" >/dev/null 2>&1; R=$?; [ "$R" = 1 ] || finish_failed "secret value found in or unreadable: $(basename "$F") (grep rc=$R)"; done
rm -f "$PF"
say "N7 PASS secret absent from container logs, test output and inventories"
[ "$(stat -c '%U:%a' "$NEWENV")" = "root:600" ] && [ -d "$BK" ] && [ "$(stat -c '%a' "$BK")" = 700 ] || finish_failed "env or backup permissions"
say "== DONE"
say "installed source sha256: $(shaf "$SRC")"
say "evidence dir: $BK (inventory_before/after, others_before/after, compose diff basis, image tag)"
cleanup
say "RESULT: APPLIED_AND_VERIFIED (not accepted; D009 retest, independent backend no-effect check and Steward acceptance pending)"
