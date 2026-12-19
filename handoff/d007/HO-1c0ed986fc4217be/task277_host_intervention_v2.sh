#!/usr/bin/env bash
# TASK277 CONSOLIDATED HOST INTERVENTION v2 (D007 custodian / Philip Nyssen; run ON the Hostinger VPS 1536619)
# Supersedes v1 (sha 1c51a6c1...dc89). Corrects D007 defects 1-5. WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001, CHG-2026-795 (no new CR).
# GUARANTEES
#  * LIVE is only READ: SELECTs, pg_dump, read-only tar of files. Nothing on the live cluster is created, dropped or altered.
#  * Scratch is a SEPARATE throwaway Postgres container on a private --internal docker network (no internet, no route to live).
#    Every scratch resource is created by this run, labelled t277.run=<RUN>, name-checked against live, and removed only if owned.
#  * Live credentials are never read or copied (no live env-file, no live odoo.conf, no live command line). Scratch uses a random password.
#  * Evidence is redacted, then re-scanned; the bundle is refused if any credential-shaped value remains.
#  * RESULT.txt lists every gate as PASS / FAIL / INCOMPLETE / NOT_RUN. Exit 0 only if every gate is PASS (exit 3 FAIL, 4 INCOMPLETE).
#  * G2 recovery is COMPLETE only with DB + addons + FILESTORE all backed up and restore-verified.
# Usage: bash task277_host_intervention_v2.sh <workdir>   Inputs in <workdir> (sha256-gated):
#   synapsys_v20_cumulative_20261217.zip  ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411
#   t0_collect_v2.sh                      01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413
# Overrides: ODOO_CT PG_CT DB ADDONS_DIR ODOO_IMAGE PG_IMAGE FILESTORE_MAX_FILES (default 200000)
set -u
W="${1:?usage: task277_host_intervention_v2.sh <workdir>}"; mkdir -p "$W" && cd "$W" || exit 2; W=$(pwd)
ZIP=synapsys_v20_cumulative_20261217.zip; ZIPSHA=ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411
COL=t0_collect_v2.sh; COLSHA=01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413
DB="${DB:-synapsys_v20}"; RUN=$(date -u +%Y%m%d%H%M%S)$RANDOM
NET="t277iso$RUN"; SPG="t277pg$RUN"; SOD="t277odoo$RUN"; SDB="t277_scratch_$RUN"; SDBRB="${SDB}_rb"
OUT="$W/evidence_$RUN"; BK="$W/g2_backup_$RUN"; PK_PARENT="$W/pkg_$RUN"; OV="$W/overlay_$RUN"; FSR="$W/fsrestore_$RUN"; ADR="$W/addonsrestore_$RUN"
ENVF="$W/.t277env_$RUN"; FS_MAX="${FILESTORE_MAX_FILES:-200000}"
for p in "$OUT" "$BK" "$PK_PARENT" "$OV" "$FSR" "$ADR" "$ENVF"; do [ -e "$p" ] && { echo "refusing: $p already exists"; exit 2; }; done
mkdir -p "$OUT"; LOG="$OUT/run.log"; : > "$LOG"
declare -A G; for g in INPUTS PACKAGE T0 BACKUP_DB BACKUP_ADDONS BACKUP_FILESTORE ISOLATION RESTORE_DB RESTORE_FILESTORE UPGRADE TESTS ROLLBACK REDACTION; do G[$g]=NOT_RUN; done
gset(){ G[$1]="$2"; echo "[gate] $1=$2" | tee -a "$LOG" >/dev/null; }
say(){ echo "[$(date -u +%T)] $*" | tee -a "$LOG"; }
OWNED_NET=0; OWNED_PG=0
cleanup_owned(){ # removes ONLY resources this run created and labelled
  if [ "$OWNED_PG" = 1 ] && [ "$(docker inspect -f '{{index .Config.Labels "t277.run"}}' "$SPG" 2>/dev/null)" = "$RUN" ] && [ "$SPG" != "${PG_CT:-}" ]; then docker rm -f "$SPG" >/dev/null 2>&1; fi
  if [ "$OWNED_NET" = 1 ] && [ "$(docker network inspect -f '{{index .Labels "t277.run"}}' "$NET" 2>/dev/null)" = "$RUN" ]; then docker network rm "$NET" >/dev/null 2>&1; fi
  rm -f "$ENVF"; rm -rf "$OV" "$FSR" "$ADR" 2>/dev/null; }
redact(){ # in-place redaction of every evidence file, then fail-closed rescan
  local f
  while IFS= read -r -d '' f; do
    [ -n "${SPW:-}" ] && sed -i "s/$SPW/[REDACTED]/g" "$f"
    sed -i -E 's/((password|passwd|pwd|passphrase|secret|api[_-]?key|access[_-]?key|token|authorization|bearer|admin_passwd|db_password)[A-Za-z0-9_]*[[:space:]]*[=:][[:space:]]*["'"'"']?)[^[:space:],;"'"'"']+/\1[REDACTED]/Ig; s#(postgres(ql)?://[^:/@[:space:]]+:)[^@[:space:]]+@#\1[REDACTED]@#Ig' "$f"
  done < <(find "$OUT" -type f ! -name SHA256SUMS -print0)
  if grep -rIEi '((password|passwd|pwd|passphrase|secret|api[_-]?key|access[_-]?key|token|authorization|bearer|admin_passwd|db_password)[A-Za-z0-9_]*[[:space:]]*[=:][[:space:]]*["'"'"']?)[^[:space:],;"'"'"'\[]' "$OUT" >/dev/null 2>&1 || { [ -n "${SPW:-}" ] && grep -rIF "$SPW" "$OUT" >/dev/null 2>&1; }; then return 1; fi; return 0; }
finalize(){ # always runs: cleanup, redaction, RESULT.txt, bundle, exit code
  cleanup_owned
  if redact; then gset REDACTION PASS; else gset REDACTION FAIL; fi
  local g2="INCOMPLETE" overall=PASS code=0 hasfail=0 hasinc=0
  if [ "${G[BACKUP_DB]}" = PASS ] && [ "${G[BACKUP_ADDONS]}" = PASS ] && [ "${G[RESTORE_DB]}" = PASS ]; then
    if [ "${G[BACKUP_FILESTORE]}" = PASS ] && [ "${G[RESTORE_FILESTORE]}" = PASS ]; then g2="COMPLETE (DB + addons + filestore backed up and restore-verified)"
    else g2="INCOMPLETE_FILESTORE_UNVERIFIED (DB + addons only; filestore backup=${G[BACKUP_FILESTORE]} restore=${G[RESTORE_FILESTORE]})"; fi
  else g2="NOT_ESTABLISHED (db backup=${G[BACKUP_DB]} addons=${G[BACKUP_ADDONS]} db restore=${G[RESTORE_DB]})"; fi
  for g in "${!G[@]}"; do case "${G[$g]}" in PASS) ;; INCOMPLETE) hasinc=1 ;; *) hasfail=1 ;; esac; done
  if [ "$hasfail" = 1 ]; then overall=FAIL; code=3; elif [ "$hasinc" = 1 ]; then overall=INCOMPLETE; code=4; fi
  { echo "RUN=$RUN host=$(hostname) at=$(date -u +%FT%TZ) script=v2"; for g in INPUTS PACKAGE T0 BACKUP_DB BACKUP_ADDONS BACKUP_FILESTORE ISOLATION RESTORE_DB RESTORE_FILESTORE UPGRADE TESTS ROLLBACK REDACTION; do echo "GATE $g=${G[$g]}"; done; echo "G2_RECOVERY=$g2"; echo "QUALIFICATION_EVIDENCE=$overall (evidence only: not release, install or acceptance; D007 releases, D009 judges)"; } > "$OUT/RESULT.txt"
  cat "$OUT/RESULT.txt"
  if [ "${G[REDACTION]}" != PASS ]; then echo "BUNDLE REFUSED: credential-shaped content remains in $OUT (inspect, do not send)"; exit 3; fi
  ( cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum > SHA256SUMS )
  tar -czf "$W/task277_return_bundle_$RUN.tar.gz" -C "$W" "evidence_$RUN" && { echo "RETURN BUNDLE: $W/task277_return_bundle_$RUN.tar.gz"; sha256sum "$W/task277_return_bundle_$RUN.tar.gz"; wc -c < "$W/task277_return_bundle_$RUN.tar.gz"; }
  exit $code; }
trap 'cleanup_owned' EXIT
die(){ say "STOP: $*"; finalize; }
need(){ command -v "$1" >/dev/null 2>&1 || die "tool missing: $1"; }
gate_hash(){ local f="$1" want="$2" got; [ -f "$f" ] || { gset INPUTS FAIL; die "missing input $f"; }; got=$(sha256sum "$f" | cut -d' ' -f1); [ "$got" = "$want" ] || { gset INPUTS FAIL; die "$f sha256 $got != expected $want"; }; say "OK hash $f"; }
jget(){ python3 - "$@" <<'PY'
import json,sys
m=json.load(open(sys.argv[1])); kind=sys.argv[2]; arg=sys.argv[3] if len(sys.argv)>3 else ''
if kind=='addons':
    c=[x for x in m if 'addons' in x['Destination'] and x['Type']=='bind']; print(c[0]['Source'] if c else '')
elif kind=='dest':
    c=[x for x in m if x.get('Source')==arg]; print(c[0]['Destination'] if c else '')
elif kind=='fs':
    c=[x for x in m if x['Destination'].startswith('/var/lib/odoo')]
    print((c[0].get('Name') or c[0].get('Source') or '') if c else '')
PY
}

say "== PHASE 0: inputs, tools, discovery (read-only) RUN=$RUN =="
for t in docker tar sha256sum python3 unzip sed find; do need $t; done
gate_hash "$ZIP" "$ZIPSHA"; gate_hash "$COL" "$COLSHA"; gset INPUTS PASS
FREE_KB=$(df -Pk "$W" | awk 'NR==2{print $4}'); [ "$FREE_KB" -gt 6000000 ] || die "less than 6 GB free in $W"
docker ps --format '{{.Names}} {{.Image}} {{.Status}}' > "$OUT/p0_containers.txt"
ODOO_CT="${ODOO_CT:-$(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /^odoo:/{print $1; exit}')}"
PG_CT="${PG_CT:-$(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /^postgres:/{print $1; exit}')}"
[ -n "$ODOO_CT" ] && [ -n "$PG_CT" ] || die "could not find odoo:* and postgres:* containers (set ODOO_CT / PG_CT)"
ODOO_IMAGE="${ODOO_IMAGE:-$(docker inspect -f '{{.Config.Image}}' "$ODOO_CT")}"; PG_IMAGE="${PG_IMAGE:-$(docker inspect -f '{{.Config.Image}}' "$PG_CT")}"
say "live: odoo=$ODOO_CT pg=$PG_CT db=$DB | scratch: pg=$SPG net=$NET db=$SDB"
# separation guards (defect 1)
[ "$SDB" != "$DB" ] && [ "$SPG" != "$PG_CT" ] && [ "$SOD" != "$ODOO_CT" ] && [ "$NET" != "$(docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$ODOO_CT")" ] || die "scratch names collide with live"
case "$SDB" in t277_scratch_*) ;; *) die "scratch db name not in t277_scratch_ namespace";; esac
docker inspect "$SPG" >/dev/null 2>&1 && die "scratch container name already exists"
docker network inspect "$NET" >/dev/null 2>&1 && die "scratch network name already exists"
docker inspect -f '{{json .Mounts}}' "$ODOO_CT" > "$OUT/p0_odoo_mounts.json"
PGUSER=$(docker exec "$PG_CT" printenv POSTGRES_USER 2>/dev/null); PGUSER="${PGUSER:-postgres}"
lpg(){ docker exec -i "$PG_CT" psql -U "$PGUSER" -v ON_ERROR_STOP=1 "$@"; }   # LIVE: SELECT-only use
ADDONS_DIR="${ADDONS_DIR:-$(jget "$OUT/p0_odoo_mounts.json" addons)}"
[ -n "$ADDONS_DIR" ] && [ -d "$ADDONS_DIR" ] || die "addons bind mount not found; set ADDONS_DIR (see p0_odoo_mounts.json)"
lpg -d "$DB" -Atc "select 1" >/dev/null || die "cannot query $DB as $PGUSER inside $PG_CT"
say "PHASE 0 PASS"

say "== PHASE 1: package verify + T0 collector v2 (live read-only) =="
mkdir -p "$PK_PARENT" && unzip -q "$ZIP" -d "$PK_PARENT" || { gset PACKAGE FAIL; die "unzip failed"; }
PK="$PK_PARENT/synapsys_v20_cumulative_20261217"
( cd "$PK" && python3 -I VERIFY.py ) > "$OUT/p1_verify.txt" 2>&1; cat "$OUT/p1_verify.txt" >> "$LOG"
if grep -q "files 204 mismatch \[\] extra \[\]" "$OUT/p1_verify.txt" && grep -q "synapsys tree 9256d1bb21bb4fdf6eac63fe691563354f7b65069895f6e54f6205038175961e OK" "$OUT/p1_verify.txt"; then gset PACKAGE PASS; else gset PACKAGE FAIL; die "package VERIFY did not report 204 files / tree 9256d1bb OK"; fi
ADDONS_DIR="$ADDONS_DIR" DB="$DB" PSQL="docker exec -i $PG_CT psql -U $PGUSER" CONTAINER="$ODOO_CT" bash "$COL" "$OUT/p1_t0_collect_v2.md" >> "$LOG" 2>&1
if grep -q "T0_COLLECTION_COMPLETE_NOT_A_PASS" "$OUT/p1_t0_collect_v2.md" 2>/dev/null; then gset T0 PASS; else gset T0 INCOMPLETE; say "T0 collection INCOMPLETE (see FAIL lines in p1_t0_collect_v2.md)"; fi
MODQ="select name||'='||coalesce(latest_version,'-')||' '||state from ir_module_module where name like 'synapsys%' order by name"
lpg -d "$DB" -Atc "$MODQ" > "$OUT/p1_prestate_modules.txt" || die "prestate module read failed"
[ -s "$OUT/p1_prestate_modules.txt" ] || die "prestate module list empty"
say "PHASE 1 done"

say "== PHASE 2: G2 backup of LIVE (read-only on live) =="
mkdir -p "$BK"
if docker exec "$PG_CT" pg_dump -U "$PGUSER" -Fc "$DB" > "$BK/$DB.dump" 2>"$OUT/p2_pg_dump.err" && [ -s "$BK/$DB.dump" ]; then gset BACKUP_DB PASS; else gset BACKUP_DB FAIL; die "pg_dump failed or empty"; fi
if tar -C "$(dirname "$ADDONS_DIR")" -czf "$BK/addons.tgz" "$(basename "$ADDONS_DIR")" 2>>"$OUT/p2_tar.err"; then gset BACKUP_ADDONS PASS; else gset BACKUP_ADDONS FAIL; die "addons tar failed"; fi
FS_SPEC=$(jget "$OUT/p0_odoo_mounts.json" fs)
if [ -z "$FS_SPEC" ]; then gset BACKUP_FILESTORE INCOMPLETE; say "FILESTORE: no /var/lib/odoo mount found in $ODOO_CT (data_dir elsewhere?); filestore NOT backed up"
else
  FSRUN(){ docker run --rm --network none --entrypoint "$1" -v "$FS_SPEC":/data:ro "$ODOO_IMAGE" "${@:2}"; }
  FS_N=$(FSRUN sh -c "find /data/filestore/$DB -type f 2>/dev/null | wc -l" 2>/dev/null | tr -d '[:space:]')
  if [ -z "$FS_N" ] || [ "$FS_N" = 0 ]; then gset BACKUP_FILESTORE INCOMPLETE; say "FILESTORE: /data/filestore/$DB empty or missing in mount '$FS_SPEC' (count='$FS_N'); NOT verified"
  elif [ "$FS_N" -gt "$FS_MAX" ]; then gset BACKUP_FILESTORE INCOMPLETE; say "FILESTORE: $FS_N files exceeds FILESTORE_MAX_FILES=$FS_MAX; NOT verified (raise the limit to include)"
  else
    if FSRUN tar -C /data -cf - "filestore/$DB" > "$BK/filestore.tar" 2>"$OUT/p2_fs_tar.err" && [ -s "$BK/filestore.tar" ] \
       && FSRUN sh -c "cd /data/filestore/$DB && find . -type f -print0 | sort -z | xargs -0 sha256sum" > "$OUT/p2_filestore_manifest_live.sha256" 2>>"$OUT/p2_fs_tar.err" \
       && [ "$(wc -l < "$OUT/p2_filestore_manifest_live.sha256")" = "$FS_N" ]; then gset BACKUP_FILESTORE PASS; say "FILESTORE backed up: $FS_N files"; else gset BACKUP_FILESTORE FAIL; say "FILESTORE backup FAILED"; fi
  fi
fi
( cd "$BK" && sha256sum * ) > "$OUT/p2_backup_sha256.txt"
say "PHASE 2 done: backup in $BK (stays on host)"

say "== PHASE 3: isolated scratch (separate Postgres on an --internal network; defect 2) =="
SPW=$(python3 -c "import secrets;print(secrets.token_hex(16))")
( umask 077; printf 'HOST=%s\nUSER=odoo\nPASSWORD=%s\n' "$SPG" "$SPW" > "$ENVF" )
docker network create --internal --label "t277.run=$RUN" "$NET" >/dev/null 2>&1 && OWNED_NET=1 || { gset ISOLATION FAIL; die "cannot create internal network"; }
docker run -d --name "$SPG" --label "t277.run=$RUN" --network "$NET" --memory 2g --security-opt no-new-privileges -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD="$SPW" -e POSTGRES_DB=postgres "$PG_IMAGE" >/dev/null 2>&1 && OWNED_PG=1 || { gset ISOLATION FAIL; die "cannot start scratch postgres"; }
for i in $(seq 1 60); do docker exec "$SPG" pg_isready -U odoo >/dev/null 2>&1 && break; sleep 1; done
docker exec "$SPG" pg_isready -U odoo >/dev/null 2>&1 || { gset ISOLATION FAIL; die "scratch postgres not ready"; }
spg(){ docker exec -i "$SPG" psql -U odoo -v ON_ERROR_STOP=1 "$@"; }
[ "$(docker inspect -f '{{index .Config.Labels "t277.run"}}' "$SPG")" = "$RUN" ] || { gset ISOLATION FAIL; die "scratch container not owned by this run"; }
ISO_PY='import socket,sys
t=sys.argv[1]; h,p=t.rsplit(":",1)
try:
    socket.create_connection((h,int(p)),3); print("REACHED",t); sys.exit(1)
except Exception as e:
    print("BLOCKED",t); sys.exit(0)'
ISO_OK=1
for tgt in "1.1.1.1:443" "$PG_CT:5432" "$ODOO_CT:8069"; do
  docker run --rm --network "$NET" --entrypoint python3 "$ODOO_IMAGE" -c "$ISO_PY" "$tgt" >> "$OUT/p3_isolation.txt" 2>&1 || ISO_OK=0
done
docker run --rm --network "$NET" --entrypoint python3 "$ODOO_IMAGE" -c "import socket,sys
try:
    socket.create_connection(('$SPG',5432),3); print('SCRATCH_PG_REACHABLE')
except Exception: print('SCRATCH_PG_UNREACHABLE'); sys.exit(1)" >> "$OUT/p3_isolation.txt" 2>&1 || ISO_OK=0
[ "$ISO_OK" = 1 ] && gset ISOLATION PASS || { gset ISOLATION FAIL; die "isolation probes failed: internet or live containers reachable from scratch network (see p3_isolation.txt)"; }
say "PHASE 3 PASS"

say "== PHASE 4: restore into scratch + neutralise integrations + readback =="
spg -d postgres -c "create database $SDB" >>"$LOG" 2>&1 || { gset RESTORE_DB FAIL; die "create scratch db failed"; }
docker exec -i "$SPG" pg_restore -U odoo -d "$SDB" --no-owner < "$BK/$DB.dump" > "$OUT/p4_restore.log" 2>&1; RC=$?
if [ $RC -ne 0 ]; then gset RESTORE_DB FAIL; say "pg_restore exit=$RC (counted as FAIL; see p4_restore.log)"; die "restore failed"; fi
spg -d "$SDB" -Atc "update ir_cron set active=false" >>"$LOG" 2>&1; spg -d "$SDB" -Atc "update ir_mail_server set active=false" >>"$LOG" 2>&1
spg -d "$SDB" -Atc "do \$\$ begin if to_regclass('fetchmail_server') is not null then execute 'update fetchmail_server set active=false'; end if; end \$\$" >>"$LOG" 2>&1
spg -d "$SDB" -Atc "$MODQ" > "$OUT/p4_modules_restored.txt" 2>>"$LOG"
if cmp -s "$OUT/p4_modules_restored.txt" "$OUT/p1_prestate_modules.txt"; then gset RESTORE_DB PASS; else gset RESTORE_DB FAIL; die "restored module versions differ from live prestate"; fi
if [ "${G[BACKUP_FILESTORE]}" = PASS ]; then
  mkdir -p "$FSR" && tar -xf "$BK/filestore.tar" -C "$FSR" 2>"$OUT/p4_fs_extract.err" && ( cd "$FSR/filestore/$DB" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum ) > "$OUT/p4_filestore_manifest_restored.sha256" 2>>"$OUT/p4_fs_extract.err"
  if LC_ALL=C sort -k2 "$OUT/p2_filestore_manifest_live.sha256" | cmp -s - <(LC_ALL=C sort -k2 "$OUT/p4_filestore_manifest_restored.sha256"); then gset RESTORE_FILESTORE PASS; else gset RESTORE_FILESTORE FAIL; say "filestore restore manifest differs"; fi
else gset RESTORE_FILESTORE INCOMPLETE; fi
say "PHASE 4 done"

say "== PHASE 5: package upgrade on scratch (no network, scratch cluster only) =="
mkdir -p "$OV" && cp -a "$ADDONS_DIR/." "$OV/" && rm -rf "$OV/synapsys" "$OV/synapsys_mesh" && cp -a "$PK/addons/synapsys" "$OV/synapsys" && cp -a "$PK/addons/synapsys_mesh" "$OV/synapsys_mesh" || { gset UPGRADE FAIL; die "overlay build failed"; }
ADDONS_DEST=$(jget "$OUT/p0_odoo_mounts.json" dest "$ADDONS_DIR"); ADDONS_DEST="${ADDONS_DEST:-/mnt/extra-addons}"
runodoo(){ docker run --rm --name "$SOD" --label "t277.run=$RUN" --network "$NET" --memory 3g --security-opt no-new-privileges --env-file "$ENVF" -v "$OV":"$ADDONS_DEST" "$ODOO_IMAGE" odoo -d "$SDB" --workers=0 --max-cron-threads=0 --http-port=18069 --stop-after-init "$@"; }
runodoo -u synapsys_mesh,synapsys > "$OUT/p5_upgrade.log" 2>&1; RC=$?
NERR=$(grep -cE " (ERROR|CRITICAL) " "$OUT/p5_upgrade.log"); say "upgrade exit=$RC error/critical lines=$NERR"
spg -d "$SDB" -Atc "$MODQ" > "$OUT/p5_modules_after.txt" 2>>"$LOG"; spg -d "$SDB" -Atc "select model from ir_model where model='synapsys.mesh.evolve.event'" > "$OUT/p5_evolve_model.txt" 2>>"$LOG"
if [ $RC -eq 0 ] && [ "$NERR" = 0 ] && grep -q "^synapsys=20.0.2.11.7 installed" "$OUT/p5_modules_after.txt" && grep -q "^synapsys_mesh=20.0.0.7.0 installed" "$OUT/p5_modules_after.txt" && [ -s "$OUT/p5_evolve_model.txt" ]; then gset UPGRADE PASS; else gset UPGRADE FAIL; say "UPGRADE FAIL (exit/errors/readback)"; fi

say "== PHASE 6: native tests on scratch =="
runodoo -u synapsys_mesh,synapsys --test-enable --test-tags /synapsys,/synapsys_mesh > "$OUT/p6_native_tests.log" 2>&1; RC=$?
SUMLINE=$(grep -E "[0-9]+ failed, [0-9]+ error\(s\) of [0-9]+ tests" "$OUT/p6_native_tests.log" | tail -1); echo "$SUMLINE" > "$OUT/p6_test_summary.txt"
TF=$(echo "$SUMLINE" | sed -nE 's/.*[^0-9]([0-9]+) failed, ([0-9]+) error\(s\) of ([0-9]+) tests.*/\1/p'); TE=$(echo "$SUMLINE" | sed -nE 's/.*[^0-9]([0-9]+) failed, ([0-9]+) error\(s\) of ([0-9]+) tests.*/\2/p'); TN=$(echo "$SUMLINE" | sed -nE 's/.*[^0-9]([0-9]+) failed, ([0-9]+) error\(s\) of ([0-9]+) tests.*/\3/p')
say "tests exit=$RC failed=${TF:-?} errors=${TE:-?} of ${TN:-?}"
if [ $RC -eq 0 ] && [ "${TF:-x}" = 0 ] && [ "${TE:-x}" = 0 ] && [ "${TN:-0}" -gt 0 ] 2>/dev/null; then gset TESTS PASS; else gset TESTS FAIL; fi

say "== PHASE 7: rollback proof (scratch cluster; live untouched) =="
RBOK=1
spg -d postgres -c "create database $SDBRB" >>"$LOG" 2>&1 || RBOK=0
docker exec -i "$SPG" pg_restore -U odoo -d "$SDBRB" --no-owner < "$BK/$DB.dump" > "$OUT/p7_restore.log" 2>&1 || RBOK=0
spg -d "$SDBRB" -Atc "$MODQ" > "$OUT/p7_modules_rolledback.txt" 2>>"$LOG"; cmp -s "$OUT/p7_modules_rolledback.txt" "$OUT/p1_prestate_modules.txt" || RBOK=0
mkdir -p "$ADR" && tar -xzf "$BK/addons.tgz" -C "$ADR" 2>>"$LOG" || RBOK=0
HL(){ ( cd "$1" && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1 ); }
[ "$(HL "$ADR/$(basename "$ADDONS_DIR")")" = "$(HL "$ADDONS_DIR")" ] || { RBOK=0; say "addons backup tree != live addons tree"; }
[ $RBOK = 1 ] && gset ROLLBACK PASS || gset ROLLBACK FAIL
say "done; scratch resources removed by finalize (owned only). LIVE was only read."
finalize
