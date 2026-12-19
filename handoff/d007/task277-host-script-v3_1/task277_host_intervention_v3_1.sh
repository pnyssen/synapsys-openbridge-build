#!/usr/bin/env bash
# TASK277 HOST QUALIFICATION SCRIPT v3.1 (D007 custodian / Philip Nyssen; run ON the Hostinger VPS 1536619)
# Supersedes v2 (sha b8e9fb38...9e52). Corrects D007 review defects C01-C06. WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001, CHG-2026-795 (no new CR).
# CANDIDATE. Offline-tested against a fake docker only. NOT cleared by D007. Do not run before D007 clearance.
# GUARANTEES (v2 controls retained)
#  * LIVE is only READ: SELECTs, pg_dump, read-only tar/find of files. Nothing on the live cluster is created, dropped or altered.
#  * Scratch is a SEPARATE throwaway Postgres container on a private --internal docker network. Every scratch resource is created
#    by this run, labelled t277.run=<RUN>, name-checked against live, and removed only if owned.
#  * Live credentials are never read or copied. Scratch uses a random password in a 0600 env-file removed on exit.
# v3.1 CORRECTIONS (D007 Chat 2 R4 HOLD, 2026-12-19): C02 complete multiline private-key removal (BEGIN..END, truncated BEGIN..EOF) with a multiline canary;
#  C03 sidecar write failure is detected; C04 exactly P01-P08, each once, valid fields, override must carry '# source:'; P05/P06 'uninstalled' only, P08 exact postgres:16;
#  C05 baseline, upgrade overlay and rollback use an isolated RESTORED addons copy verified against the live tree, and the live tree is re-hashed at the end;
#  C06 rollback DB gets its own independently restored filestore (manifest-checked) and needs positive attachment evidence equal to the baseline.
# v3 CORRECTIONS
#  C01 integration neutralisation is applied AND independently read back (zero active crons, mail servers, fetchmail, queued mail,
#      payment providers) before EVERY scratch Odoo start; incomplete or unverifiable state fails closed (gate NEUTRALISE).
#  C02 evidence is redacted, a canary proves the redactor works, scan errors are failures, the bundle is built from a fresh stage copy,
#      scanned again, and the produced archive is extracted and scanned a third time. Evidence dirs 0700, files and bundle 0600.
#  C03 manifest, packaging and archive-verify failures set gate EVIDENCE_BUNDLE=FAIL and a nonzero exit; an invalid bundle is deleted.
#  C04 T0_COLLECTION (evidence gathered) is separate from T0_QUALIFICATION (explicit predicates). Missing evidence is INCOMPLETE, never PASS.
#  C05 the restored filestore is mounted into the scratch Odoo and attachments are read through the ORM (sha1 vs checksum).
#  C06 rollback is accepted only if a functional probe on the rolled-back DB with the restored addons equals the pre-upgrade baseline
#      and the probe is proven able to tell upgraded from baseline.
# RESULT.txt lists every gate PASS / FAIL / INCOMPLETE / NOT_RUN. Exit 0 only if every gate is PASS (3 FAIL or NOT_RUN, 4 INCOMPLETE only).
# G2 recovery is COMPLETE only with DB + addons + filestore backed up, restore-verified AND functionally read back.
# Usage: bash task277_host_intervention_v3.sh <workdir>   Inputs in <workdir> (sha256-gated):
#   synapsys_v20_cumulative_20261217.zip  ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411
#   t0_collect_v2.sh                      01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413
# Overrides: ODOO_CT PG_CT DB ADDONS_DIR ODOO_IMAGE PG_IMAGE FILESTORE_MAX_FILES (default 200000) T0_PREDICATES_FILE (see PREDICATES)
set -u
umask 077
W="${1:?usage: task277_host_intervention_v3.sh <workdir>}"; mkdir -p "$W" && cd "$W" || exit 2; W=$(pwd)
ZIP=synapsys_v20_cumulative_20261217.zip; ZIPSHA=ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411
COL=t0_collect_v2.sh; COLSHA=01d68776a953cc44a370e56ebbd8942147dd552eab10643d5f4ad5f7c7092413
DB="${DB:-synapsys_v20}"; RUN=$(date -u +%Y%m%d%H%M%S)$RANDOM
NET="t277iso$RUN"; SPG="t277pg$RUN"; SOD="t277odoo$RUN"; SDB="t277_scratch_$RUN"; SDBRB="${SDB}_rb"
OUT="$W/evidence_$RUN"; BK="$W/g2_backup_$RUN"; PK_PARENT="$W/pkg_$RUN"; OV="$W/overlay_$RUN"; FSR="$W/fsrestore_$RUN"; ADR="$W/addonsrestore_$RUN"
FSR2="$W/fsrestorerb_$RUN"; FSDP2="$W/fsdatarb_$RUN"; FSDP="$W/fsdata_$RUN"; STGP="$W/stage_$RUN"; VERP="$W/verify_$RUN"; BUNDLE="$W/task277_return_bundle_$RUN.tar.gz"
ENVF="$W/.t277env_$RUN"; FS_MAX="${FILESTORE_MAX_FILES:-200000}"
for p in "$OUT" "$BK" "$PK_PARENT" "$OV" "$FSR" "$ADR" "$FSR2" "$FSDP2" "$FSDP" "$STGP" "$VERP" "$ENVF" "$BUNDLE"; do [ -e "$p" ] && { echo "refusing: $p already exists"; exit 2; }; done
mkdir -p "$OUT" && chmod 700 "$OUT"; LOG="$OUT/run.log"; : > "$LOG"
GATES="INPUTS PACKAGE T0_COLLECTION T0_QUALIFICATION BACKUP_DB BACKUP_ADDONS BACKUP_FILESTORE ISOLATION RESTORE_DB NEUTRALISE RESTORE_FILESTORE FILESTORE_FUNCTIONAL UPGRADE TESTS ROLLBACK ROLLBACK_FUNCTIONAL REDACTION EVIDENCE_BUNDLE"
declare -A G; for g in $GATES; do G[$g]=NOT_RUN; done
gset(){ G[$1]="$2"; echo "[gate] $1=$2" | tee -a "$LOG" >/dev/null; }
say(){ echo "[$(date -u +%T)] $*" | tee -a "$LOG"; }
OWNED_NET=0; OWNED_PG=0
cleanup_owned(){ # removes ONLY resources this run created and labelled
  if [ "$OWNED_PG" = 1 ] && [ "$(docker inspect -f '{{index .Config.Labels "t277.run"}}' "$SPG" 2>/dev/null)" = "$RUN" ] && [ "$SPG" != "${PG_CT:-}" ]; then docker rm -f "$SPG" >/dev/null 2>&1; fi
  if [ "$OWNED_NET" = 1 ] && [ "$(docker network inspect -f '{{index .Labels "t277.run"}}' "$NET" 2>/dev/null)" = "$RUN" ]; then docker network rm "$NET" >/dev/null 2>&1; fi
  rm -f "$ENVF"; rm -rf "$OV" "$FSR" "$ADR" "$FSR2" "$FSDP2" "$FSDP" "$STGP" "$VERP" 2>/dev/null; }
# ---- C02 sensitive evidence: redact, canary, fail-closed scan ----
SECRET_KV='((password|passwd|pwd|passphrase|secret|api[_-]?key|access[_-]?key|token|authorization|bearer|admin_passwd|db_password)[A-Za-z0-9_]*[[:space:]]*[=:][[:space:]]*["'"'"']?)'
redact_pem(){ # C02: remove COMPLETE private-key blocks (BEGIN..END across lines; a BEGIN with no END is removed to end of file); nonzero on any error
  python3 -I - "$1" <<'PY'
import os, re, sys
root = sys.argv[1]
pem = re.compile(rb'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)', re.S)
ppk = re.compile(rb'PuTTY-User-Key-File-[0-9]+:.*?(?:Private-MAC:[^\r\n]*|\Z)', re.S)
rc = 0
for dp, dn, fn in os.walk(root):
    for n in fn:
        if n == 'SHA256SUMS':
            continue
        p = os.path.join(dp, n)
        try:
            if os.path.islink(p):
                continue
            b = open(p, 'rb').read()
            o = ppk.sub(b'[REDACTED PRIVATE KEY]', pem.sub(b'[REDACTED PRIVATE KEY]', b))
            if o != b:
                open(p, 'wb').write(o)
        except Exception as e:
            print('REDACT_PEM_ERROR', p, e, file=sys.stderr); rc = 1
sys.exit(rc)
PY
}
redact_dir(){ # in-place redaction of every file under $1; nonzero if any file could not be processed
  local d="$1" f rc=0
  redact_pem "$d" || rc=1
  while IFS= read -r -d '' f; do
    [ -n "${SPW:-}" ] && { sed -i "s/$SPW/[REDACTED]/g" "$f" || rc=1; }
    sed -i -E "s/${SECRET_KV}[^[:space:],;\"']+/\\1[REDACTED]/Ig; s#(postgres(ql)?://[^:/@[:space:]]+:)[^@[:space:]]+@#\\1[REDACTED]@#Ig; s/AKIA[0-9A-Z]{16}/[REDACTED]/g; s/eyJ[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]*/[REDACTED]/g; s/-----BEGIN [A-Z ]*PRIVATE KEY-----.*/[REDACTED PRIVATE KEY]/g" "$f" || rc=1
  done < <(find "$d" -type f ! -name SHA256SUMS -print0)
  return $rc; }
scan_dir(){ # 0 clean, 1 sensitive content remains, 2 scan error (fail closed)
  local d="$1" rc
  grep -raEi -e "${SECRET_KV}[^[:space:],;\"'\\[]" -e 'postgres(ql)?://[^:/@[:space:]]+:[^@[:space:]\[]' -e 'AKIA[0-9A-Z]{16}' -e 'eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.' -e 'BEGIN [A-Z0-9 ]*PRIVATE KEY' -e 'END [A-Z0-9 ]*PRIVATE KEY' -e 'PuTTY-User-Key-File' "$d" >/dev/null 2>&1; rc=$?
  [ $rc -eq 0 ] && return 1; [ $rc -gt 1 ] && return 2
  if [ -n "${SPW:-}" ]; then grep -raF "$SPW" "$d" >/dev/null 2>&1; rc=$?; [ $rc -eq 0 ] && return 1; [ $rc -gt 1 ] && return 2; fi
  return 0; }
redact_and_verify(){ # canary proves the redactor works on this host before real evidence is trusted
  local c="$OUT/.redaction_canary"
  printf 'password=CANARY%s\npostgres://u:CANARY%s@h/db\ntoken: CANARY%s\nAKIAABCDEFGHIJKLMNOP\n' "$RUN" "$RUN" "$RUN" > "$c"
  printf -- '-----BEGIN RSA PRIVATE KEY-----\nKEYBODY%sA\nKEYBODY%sB\n-----END RSA PRIVATE KEY-----\ntail-after-key\n-----BEGIN OPENSSH PRIVATE KEY-----\nKEYTRUNC%s\n' "$RUN" "$RUN" "$RUN" >> "$c"
  redact_dir "$OUT" || return 1
  grep -aF "CANARY$RUN" "$c" >/dev/null 2>&1 && return 1
  grep -aF 'AKIAABCDEFGHIJKLMNOP' "$c" >/dev/null 2>&1 && return 1
  grep -aqE "KEYBODY$RUN|KEYTRUNC$RUN|PRIVATE KEY-----" "$c" && return 1
  grep -aqF 'tail-after-key' "$c" || return 1
  [ -s "$c" ] || return 1
  rm -f "$c"
  scan_dir "$OUT"; return $?; }
# ---- C03 packaging: stage copy, manifest, archive, extract-verify; any failure -> EVIDENCE_BUNDLE=FAIL, invalid bundle deleted ----
package_bundle(){
  local n manifest_n
  mkdir -p "$STGP" && cp -a "$OUT" "$STGP/evidence_$RUN" || return 1
  scan_dir "$STGP"; [ $? -eq 0 ] || return 1
  ( set -o pipefail; cd "$STGP/evidence_$RUN" && find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum > SHA256SUMS ) || return 1
  [ -s "$STGP/evidence_$RUN/SHA256SUMS" ] || return 1
  n=$(find "$STGP/evidence_$RUN" -type f ! -name SHA256SUMS | wc -l); manifest_n=$(wc -l < "$STGP/evidence_$RUN/SHA256SUMS")
  [ "$n" = "$manifest_n" ] && [ "$n" -gt 0 ] || return 1
  tar -czf "$BUNDLE.tmp" -C "$STGP" "evidence_$RUN" || { rm -f "$BUNDLE.tmp"; return 1; }
  mkdir -p "$VERP" && tar -xzf "$BUNDLE.tmp" -C "$VERP" || { rm -f "$BUNDLE.tmp"; return 1; }
  ( cd "$VERP/evidence_$RUN" && sha256sum -c SHA256SUMS >/dev/null 2>&1 ) || { rm -f "$BUNDLE.tmp"; return 1; }
  [ "$(find "$VERP/evidence_$RUN" -type f | wc -l)" = "$((n+1))" ] || { rm -f "$BUNDLE.tmp"; return 1; }
  scan_dir "$VERP"; [ $? -eq 0 ] || { rm -f "$BUNDLE.tmp"; return 1; }
  chmod 600 "$BUNDLE.tmp" && mv "$BUNDLE.tmp" "$BUNDLE" || return 1
  return 0; }
finalize(){ # always runs: cleanup, redaction, RESULT.txt, bundle, exit code
  trap - EXIT
  cleanup_owned
  if redact_and_verify; then gset REDACTION PASS; else gset REDACTION FAIL; fi
  local g2="INCOMPLETE" overall=PASS code=0 hasfail=0 hasinc=0 g
  if [ "${G[BACKUP_DB]}" = PASS ] && [ "${G[BACKUP_ADDONS]}" = PASS ] && [ "${G[RESTORE_DB]}" = PASS ]; then
    if [ "${G[BACKUP_FILESTORE]}" = PASS ] && [ "${G[RESTORE_FILESTORE]}" = PASS ] && [ "${G[FILESTORE_FUNCTIONAL]}" = PASS ]; then g2="COMPLETE (DB + addons + filestore backed up, restore-verified and functionally read back through the ORM)"
    else g2="INCOMPLETE_FILESTORE_UNVERIFIED (DB + addons only; filestore backup=${G[BACKUP_FILESTORE]} restore=${G[RESTORE_FILESTORE]} functional=${G[FILESTORE_FUNCTIONAL]})"; fi
  else g2="NOT_ESTABLISHED (db backup=${G[BACKUP_DB]} addons=${G[BACKUP_ADDONS]} db restore=${G[RESTORE_DB]})"; fi
  for g in $GATES; do [ "$g" = EVIDENCE_BUNDLE ] && continue; case "${G[$g]}" in PASS) ;; INCOMPLETE) hasinc=1 ;; *) hasfail=1 ;; esac; done
  if [ "$hasfail" = 1 ]; then overall=FAIL; code=3; elif [ "$hasinc" = 1 ]; then overall=INCOMPLETE; code=4; fi
  { echo "RUN=$RUN host=$(hostname) at=$(date -u +%FT%TZ) script=v3.1"; for g in $GATES; do [ "$g" = EVIDENCE_BUNDLE ] && continue; echo "GATE $g=${G[$g]}"; done
    echo "GATE EVIDENCE_BUNDLE=SEALED_BY_SHA256SUMS (archive verified after creation; see printed line and .result sidecar)"
    echo "G2_RECOVERY=$g2"; echo "QUALIFICATION_EVIDENCE=$overall (evidence only: not release, install or acceptance; D007 releases, D009 judges)"; } > "$OUT/RESULT.txt"
  cat "$OUT/RESULT.txt"
  if [ "${G[REDACTION]}" != PASS ]; then gset EVIDENCE_BUNDLE FAIL; echo "BUNDLE REFUSED: sensitive-content check failed or could not run for $OUT (inspect locally, do not send)"; exit 3; fi
  if package_bundle; then gset EVIDENCE_BUNDLE PASS
    if { cat "$OUT/RESULT.txt"; echo "BUNDLE_VERIFIED_AFTER_CREATION=yes"; sha256sum "$BUNDLE"; } > "$BUNDLE.result.txt" 2>/dev/null && [ -s "$BUNDLE.result.txt" ]; then :
    else rm -f "$BUNDLE.result.txt"; echo "SIDECAR_WRITE_FAILED: $BUNDLE.result.txt not written; the bundle itself was verified; send the bundle path and its sha256 printed below"; [ "$code" = 0 ] && code=4; fi
    echo "RETURN BUNDLE: $BUNDLE"; sha256sum "$BUNDLE"; wc -c < "$BUNDLE"
  else gset EVIDENCE_BUNDLE FAIL; rm -f "$BUNDLE" "$BUNDLE.tmp"; echo "BUNDLE INVALID: manifest, packaging or archive verification failed; no bundle produced; do not send"; [ "$code" = 0 ] && code=3; [ "$code" = 4 ] && code=3; fi
  rm -rf "$STGP" "$VERP"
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
# ---- functional probe run through the Odoo ORM (C05 attachments, C06 behaviour) ----
read -r -d '' PY_PROBE <<'PY'
import hashlib
for m in ('synapsys','synapsys_mesh','synapsys_migration_load','synapsys_v19_reference'):
    r = env['ir.module.module'].search([('name','=',m)], limit=1)
    print('FUNC module %s %s %s' % (m, r.latest_version or '-', r.state or '-'))
print('FUNC model_evolve %s' % ('synapsys.mesh.evolve.event' in env.registry))
print('FUNC count users %d' % env['res.users'].with_context(active_test=False).search_count([]))
print('FUNC count synapsys_models %d' % env['ir.model'].search_count([('model','=like','synapsys%')]))
print('FUNC count synapsys_fields %d' % env['ir.model.fields'].search_count([('model','=like','synapsys%')]))
Att = env['ir.attachment'].sudo()
dom = [('store_fname','!=',False)]
total = Att.search_count(dom)
print('FUNC count attachments %d' % total)
ids = Att.search(dom, order='id', limit=50).ids
ok = bad = miss = 0
for a in Att.browse(ids):
    try:
        raw = a.raw
    except Exception:
        miss += 1
        continue
    if not raw:
        miss += 1
    elif hashlib.sha1(raw).hexdigest() == a.checksum:
        ok += 1
    else:
        bad += 1
print('FS_FUNC total=%d sampled=%d ok=%d bad=%d missing=%d' % (total, len(ids), ok, bad, miss))
print('FUNC_DONE')
PY
say "== PHASE 0: inputs, tools, discovery (read-only) RUN=$RUN =="
for t in docker tar sha256sum python3 unzip sed find grep; do need $t; done
gate_hash "$ZIP" "$ZIPSHA"; gate_hash "$COL" "$COLSHA"; gset INPUTS PASS
FREE_KB=$(df -Pk "$W" | awk 'NR==2{print $4}'); [ "$FREE_KB" -gt 6000000 ] || die "less than 6 GB free in $W"
docker ps --format '{{.Names}} {{.Image}} {{.Status}}' > "$OUT/p0_containers.txt"
ODOO_CT="${ODOO_CT:-$(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /^odoo:/{print $1; exit}')}"
PG_CT="${PG_CT:-$(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /^postgres:/{print $1; exit}')}"
[ -n "$ODOO_CT" ] && [ -n "$PG_CT" ] || die "could not find odoo:* and postgres:* containers (set ODOO_CT / PG_CT)"
ODOO_IMAGE="${ODOO_IMAGE:-$(docker inspect -f '{{.Config.Image}}' "$ODOO_CT")}"; PG_IMAGE="${PG_IMAGE:-$(docker inspect -f '{{.Config.Image}}' "$PG_CT")}"
say "live: odoo=$ODOO_CT pg=$PG_CT db=$DB | scratch: pg=$SPG net=$NET db=$SDB"
# separation guards (v2 defect 1, retained)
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

say "== PHASE 1: package verify + T0 collector v2 (live read-only) + T0 qualification predicates (C04) =="
mkdir -p "$PK_PARENT" && unzip -q "$ZIP" -d "$PK_PARENT" || { gset PACKAGE FAIL; die "unzip failed"; }
PK="$PK_PARENT/synapsys_v20_cumulative_20261217"
( cd "$PK" && python3 -I VERIFY.py ) > "$OUT/p1_verify.txt" 2>&1; cat "$OUT/p1_verify.txt" >> "$LOG"
if grep -q "files 204 mismatch \[\] extra \[\]" "$OUT/p1_verify.txt" && grep -q "synapsys tree 9256d1bb21bb4fdf6eac63fe691563354f7b65069895f6e54f6205038175961e OK" "$OUT/p1_verify.txt"; then gset PACKAGE PASS; else gset PACKAGE FAIL; die "package VERIFY did not report 204 files / tree 9256d1bb OK"; fi
ADDONS_DIR="$ADDONS_DIR" DB="$DB" PSQL="docker exec -i $PG_CT psql -U $PGUSER" CONTAINER="$ODOO_CT" bash "$COL" "$OUT/p1_t0_collect_v2.md" >> "$LOG" 2>&1
if grep -q "T0_COLLECTION_COMPLETE_NOT_A_PASS" "$OUT/p1_t0_collect_v2.md" 2>/dev/null; then gset T0_COLLECTION PASS; else gset T0_COLLECTION INCOMPLETE; say "T0 collection INCOMPLETE (see FAIL lines in p1_t0_collect_v2.md)"; fi
MODQ="select name||'='||coalesce(latest_version,'-')||' '||state from ir_module_module where name like 'synapsys%' order by name"
lpg -d "$DB" -Atc "$MODQ" > "$OUT/p1_prestate_modules.txt" || die "prestate module read failed"
[ -s "$OUT/p1_prestate_modules.txt" ] || die "prestate module list empty"
# PREDICATES: ID|SOURCE|KEY|REGEX. A predicate with no evidence line for KEY is UNRESOLVED (never PASS). Defaults follow the D007 prestate
# supplement as recorded by the producer; D007 may replace them via T0_PREDICATES_FILE (its sha256 is recorded in evidence).
T0Q="select name||'='||coalesce(latest_version,'-')||' '||state from ir_module_module where name in ('synapsys','synapsys_mesh','synapsys_migration_load','synapsys_v19_reference','synapsys_base','synapsys_platform') order by name"
lpg -d "$DB" -Atc "$T0Q" > "$OUT/p1_t0_modules.txt" 2>>"$LOG" || : > "$OUT/p1_t0_modules.txt"
printf 'odoo=%s\npostgres=%s\n' "$ODOO_IMAGE" "$PG_IMAGE" > "$OUT/p1_t0_images.txt"
PRED="$OUT/p1_t0_predicates_used.txt"
if [ -n "${T0_PREDICATES_FILE:-}" ] && [ -f "$T0_PREDICATES_FILE" ]; then cp "$T0_PREDICATES_FILE" "$PRED"; echo "# override file sha256 $(sha256sum "$T0_PREDICATES_FILE" | cut -d' ' -f1)" >> "$LOG"
else cat > "$PRED" <<'EOP'
# source: producer default from the D007 prestate supplement as recorded by the producer; not independently reconciled
P01|modules|synapsys=|^synapsys=20\.0\.2\.10\.0 installed$
P02|modules|synapsys_mesh=|^synapsys_mesh=20\.0\.0\.7\.0 installed$
P03|modules|synapsys_migration_load=|^synapsys_migration_load=.*0\.3\.0 installed$
P04|modules|synapsys_v19_reference=|^synapsys_v19_reference=.*0\.8\.0 installed$
P05|modules|synapsys_base=| uninstalled$
P06|modules|synapsys_platform=| uninstalled$
P07|images|odoo=|^odoo=odoo:20\.0-20261112$
P08|images|postgres=|^postgres=postgres:16$
EOP
fi
T0PF=0; T0PU=0; : > "$OUT/p1_t0_predicate_results.txt"
# C04: exactly P01-P08, each once, valid source/key/regex; an override must name its source. Anything else FAILS qualification.
PRED_ERR=0; PRED_SEEN=" "; PRED_SRC=""
while IFS='|' read -r pid psrc pkey prx; do
  case "$pid" in '') continue;; '# source:'*) PRED_SRC="${pid#'# source:'}"; PRED_SRC="${PRED_SRC# }"; continue;; '#'*) continue;; esac
  if ! [[ "$pid" =~ ^P0[1-8]$ ]] || { [ "$psrc" != modules ] && [ "$psrc" != images ]; } || [ -z "$pkey" ] || [ -z "$prx" ] || [[ "$PRED_SEEN" == *" $pid "* ]]; then PRED_ERR=1; echo "INVALID_OR_DUPLICATE predicate line id=$pid source=$psrc" >> "$OUT/p1_t0_predicate_results.txt"; else PRED_SEEN="$PRED_SEEN$pid "; fi
done < "$PRED"
for need in P01 P02 P03 P04 P05 P06 P07 P08; do [[ "$PRED_SEEN" == *" $need "* ]] || { PRED_ERR=1; echo "MISSING_PREDICATE $need" >> "$OUT/p1_t0_predicate_results.txt"; }; done
[ -n "$PRED_SRC" ] || { PRED_ERR=1; echo "NO_SOURCE_IDENTITY (predicate file needs a '# source: <identity>' line)" >> "$OUT/p1_t0_predicate_results.txt"; }
echo "predicates_sha256=$(sha256sum "$PRED" | cut -d' ' -f1) source=${PRED_SRC:-none} valid_set=$([ $PRED_ERR = 0 ] && echo yes || echo NO)" >> "$OUT/p1_t0_predicate_results.txt"
while IFS='|' read -r pid psrc pkey prx; do
  case "$pid" in ''|\#*) continue;; esac
  pf="$OUT/p1_t0_${psrc}.txt"; r=UNRESOLVED
  if [ -s "$pf" ] && grep -Eq "^$pkey" "$pf"; then if grep -E "^$pkey" "$pf" | grep -Eq -e "$prx"; then r=PASS; else r=FAIL; fi; fi
  [ "$r" = FAIL ] && T0PF=1; [ "$r" = UNRESOLVED ] && T0PU=1
  echo "$pid $r source=$psrc key=$pkey" >> "$OUT/p1_t0_predicate_results.txt"
done < "$PRED"
if [ "$PRED_ERR" = 1 ] || [ "$T0PF" = 1 ]; then gset T0_QUALIFICATION FAIL
elif [ "$T0PU" = 1 ] || [ "${G[T0_COLLECTION]}" != PASS ]; then gset T0_QUALIFICATION INCOMPLETE
else gset T0_QUALIFICATION PASS; fi
say "T0 qualification=${G[T0_QUALIFICATION]} (collection=${G[T0_COLLECTION]}; see p1_t0_predicate_results.txt)"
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

say "== PHASE 3: isolated scratch (separate Postgres on an --internal network) =="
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

# ---- C01 neutralisation: apply, then read back; every scratch Odoo start is preceded by neut() ----
tbl_exists(){ local r; r=$(spg -d "$1" -Atc "select to_regclass('$2') is not null" 2>>"$LOG" | tr -d '[:space:]'); case "$r" in t|f) echo "$r";; *) echo "?";; esac; }
neut_apply_verify(){ # $1 scratch db. Returns 0 only when every integration is verifiably neutralised.
  local d="$1" ex n spec t cond
  spg -d "$d" -Atc "update ir_cron set active=false" >>"$LOG" 2>&1 || return 1
  spg -d "$d" -Atc "update ir_mail_server set active=false" >>"$LOG" 2>&1 || return 1
  ex=$(tbl_exists "$d" fetchmail_server); case "$ex" in t) spg -d "$d" -Atc "update fetchmail_server set active=false" >>"$LOG" 2>&1 || return 1;; f) ;; *) return 1;; esac
  ex=$(tbl_exists "$d" mail_mail); case "$ex" in t) spg -d "$d" -Atc "update mail_mail set state='cancel' where state='outgoing'" >>"$LOG" 2>&1 || return 1;; f) ;; *) return 1;; esac
  ex=$(tbl_exists "$d" payment_provider); case "$ex" in
    t) n=$(spg -d "$d" -Atc "select count(*) from information_schema.columns where table_name='payment_provider' and column_name='state'" 2>>"$LOG" | tr -d '[:space:]'); [ "$n" = 1 ] || return 1
       spg -d "$d" -Atc "update payment_provider set state='disabled' where state<>'disabled'" >>"$LOG" 2>&1 || return 1;;
    f) ;; *) return 1;; esac
  for spec in "ir_cron|active|must" "ir_mail_server|active|must" "fetchmail_server|active|may" "mail_mail|state='outgoing'|may" "payment_provider|state<>'disabled'|may"; do
    IFS='|' read -r t cond req <<< "$spec"
    ex=$(tbl_exists "$d" "$t")
    case "$ex" in
      t) n=$(spg -d "$d" -Atc "select count(*) from $t where $cond" 2>>"$LOG" | tr -d '[:space:]'); [[ "$n" =~ ^[0-9]+$ ]] || return 1; echo "$d $t where $cond remaining=$n" >> "$OUT/p4_neutralise_readback.txt"; [ "$n" = 0 ] || return 1;;
      f) [ "$req" = must ] && return 1; echo "$d $t absent" >> "$OUT/p4_neutralise_readback.txt";;
      *) return 1;;
    esac
  done
  return 0; }
neut(){ if neut_apply_verify "$1"; then [ "${G[NEUTRALISE]}" = FAIL ] || gset NEUTRALISE PASS; return 0; else gset NEUTRALISE FAIL; say "NEUTRALISATION incomplete or unverifiable for $1; scratch Odoo will NOT start"; return 1; fi; }
FSDATA=""   # host dir mounted at /var/lib/odoo of scratch Odoo, only when a restored filestore exists
HL(){ ( cd "$1" && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1 ); }
RADD=""; mkdir -p "$ADR" && tar -xzf "$BK/addons.tgz" -C "$ADR" 2>>"$LOG" && RADD="$ADR/$(basename "$ADDONS_DIR")"
LIVE_HL0=$(HL "$ADDONS_DIR")
if [ -z "$RADD" ] || [ ! -d "$RADD" ] || [ "$(HL "$RADD")" != "$LIVE_HL0" ]; then gset BACKUP_ADDONS FAIL; die "restored addons copy missing or differs from the live addons tree"; fi
say "isolated restored addons copy verified against the live tree (live is never mounted into scratch Odoo): $RADD"
ADDONS_DEST=$(jget "$OUT/p0_odoo_mounts.json" dest "$ADDONS_DIR"); ADDONS_DEST="${ADDONS_DEST:-/mnt/extra-addons}"
odoo_run(){ # odoo_run <stdin-file-or-/dev/null> <addons-host-dir> <odoo args...>; ALWAYS on the isolated network, cron and workers off
  local sin="$1" ad="$2"; shift 2
  local fsm=(); [ -n "$FSDATA" ] && fsm=(-v "$FSDATA":/var/lib/odoo)
  docker run --rm -i --name "$SOD" --label "t277.run=$RUN" --network "$NET" --memory 3g --security-opt no-new-privileges --env-file "$ENVF" -v "$ad":"$ADDONS_DEST" "${fsm[@]}" "$ODOO_IMAGE" odoo "$@" < "$sin"; }
runodoo(){ local ad="$1"; shift; odoo_run /dev/null "$ad" -d "$SDB" --workers=0 --max-cron-threads=0 --http-port=18069 --stop-after-init "$@"; }
probe(){ # probe <db> <addons-dir> <outfile>; stdin is the python probe; nonzero if shell failed or no FUNC_DONE
  local db="$1" ad="$2" of="$3" rc pf; pf="$of.in"
  printf '%s\n' "$PY_PROBE" > "$pf"
  odoo_run "$pf" "$ad" shell -d "$db" --max-cron-threads=0 > "$of.log" 2>&1; rc=$?
  grep -aE '^(FUNC |FS_FUNC |FUNC_DONE)' "$of.log" > "$of" 2>/dev/null
  rm -f "$pf"
  [ $rc -eq 0 ] && grep -aq '^FUNC_DONE' "$of"; }
fsnum(){ sed -nE "s/^FS_FUNC .*$2=([0-9]+).*/\\1/p" "$1" | head -1; }

say "== PHASE 4: restore into scratch + neutralise + verify + functional baseline =="
spg -d postgres -c "create database $SDB" >>"$LOG" 2>&1 || { gset RESTORE_DB FAIL; die "create scratch db failed"; }
docker exec -i "$SPG" pg_restore -U odoo -d "$SDB" --no-owner < "$BK/$DB.dump" > "$OUT/p4_restore.log" 2>&1; RC=$?
if [ $RC -ne 0 ]; then gset RESTORE_DB FAIL; say "pg_restore exit=$RC (counted as FAIL; see p4_restore.log)"; die "restore failed"; fi
spg -d "$SDB" -Atc "$MODQ" > "$OUT/p4_modules_restored.txt" 2>>"$LOG"
if cmp -s "$OUT/p4_modules_restored.txt" "$OUT/p1_prestate_modules.txt"; then gset RESTORE_DB PASS; else gset RESTORE_DB FAIL; die "restored module versions differ from live prestate"; fi
neut "$SDB" || die "neutralisation not verified"
if [ "${G[BACKUP_FILESTORE]}" = PASS ]; then
  mkdir -p "$FSR" && tar -xf "$BK/filestore.tar" -C "$FSR" 2>"$OUT/p4_fs_extract.err" && ( cd "$FSR/filestore/$DB" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum ) > "$OUT/p4_filestore_manifest_restored.sha256" 2>>"$OUT/p4_fs_extract.err"
  if LC_ALL=C sort -k2 "$OUT/p2_filestore_manifest_live.sha256" | cmp -s - <(LC_ALL=C sort -k2 "$OUT/p4_filestore_manifest_restored.sha256"); then gset RESTORE_FILESTORE PASS
    # C05: bind the RESTORED copy (never the live volume) to the scratch Odoo as data_dir/filestore/<scratch db>
    mkdir -p "$FSDP/filestore" && cp -a "$FSR/filestore/$DB" "$FSDP/filestore/$SDB" && chmod -R a+rwX "$FSDP" && FSDATA="$FSDP" || { gset RESTORE_FILESTORE FAIL; say "could not bind restored filestore"; }
  else gset RESTORE_FILESTORE FAIL; say "filestore restore manifest differs"; fi
else gset RESTORE_FILESTORE INCOMPLETE; fi
if probe "$SDB" "$RADD" "$OUT/p4_func_baseline.txt"; then say "baseline probe ok"; BASE_OK=1; else say "baseline probe FAILED (see p4_func_baseline.txt.log)"; BASE_OK=0; fi
if [ "${G[RESTORE_FILESTORE]}" = PASS ] && [ "${G[BACKUP_FILESTORE]}" = PASS ]; then
  XT=$(fsnum "$OUT/p4_func_baseline.txt" total); XS=$(fsnum "$OUT/p4_func_baseline.txt" sampled); XO=$(fsnum "$OUT/p4_func_baseline.txt" ok); XB=$(fsnum "$OUT/p4_func_baseline.txt" bad); XM=$(fsnum "$OUT/p4_func_baseline.txt" missing)
  if [ "$BASE_OK" != 1 ] || [ -z "$XT" ]; then gset FILESTORE_FUNCTIONAL FAIL
  elif [ "$XT" = 0 ]; then gset FILESTORE_FUNCTIONAL INCOMPLETE; say "FILESTORE functional: no filestore attachments exist, so attachment recovery cannot be demonstrated"
  elif [ "$XS" -gt 0 ] && [ "$XO" = "$XS" ] && [ "$XB" = 0 ] && [ "$XM" = 0 ]; then gset FILESTORE_FUNCTIONAL PASS; say "FILESTORE functional: $XO of $XS sampled attachments read back through the ORM (total $XT)"
  else gset FILESTORE_FUNCTIONAL FAIL; say "FILESTORE functional FAIL: ok=$XO bad=$XB missing=$XM of sampled=$XS"; fi
elif [ "${G[BACKUP_FILESTORE]}" != PASS ]; then gset FILESTORE_FUNCTIONAL INCOMPLETE; fi
say "PHASE 4 done"

say "== PHASE 5: package upgrade on scratch (no network, scratch cluster only) =="
mkdir -p "$OV" && cp -a "$RADD/." "$OV/" && rm -rf "$OV/synapsys" "$OV/synapsys_mesh" && cp -a "$PK/addons/synapsys" "$OV/synapsys" && cp -a "$PK/addons/synapsys_mesh" "$OV/synapsys_mesh" || { gset UPGRADE FAIL; die "overlay build failed"; }
neut "$SDB" || die "neutralisation not verified before upgrade"
runodoo "$OV" -u synapsys_mesh,synapsys > "$OUT/p5_upgrade.log" 2>&1; RC=$?
NERR=$(grep -cE " (ERROR|CRITICAL) " "$OUT/p5_upgrade.log"); say "upgrade exit=$RC error/critical lines=$NERR"
spg -d "$SDB" -Atc "$MODQ" > "$OUT/p5_modules_after.txt" 2>>"$LOG"; spg -d "$SDB" -Atc "select model from ir_model where model='synapsys.mesh.evolve.event'" > "$OUT/p5_evolve_model.txt" 2>>"$LOG"
if [ $RC -eq 0 ] && [ "$NERR" = 0 ] && grep -q "^synapsys=20.0.2.11.7 installed" "$OUT/p5_modules_after.txt" && grep -q "^synapsys_mesh=20.0.0.7.0 installed" "$OUT/p5_modules_after.txt" && [ -s "$OUT/p5_evolve_model.txt" ]; then gset UPGRADE PASS; else gset UPGRADE FAIL; say "UPGRADE FAIL (exit/errors/readback)"; fi

say "== PHASE 6: native tests on scratch =="
neut "$SDB" || die "neutralisation not verified before native tests"
runodoo "$OV" -u synapsys_mesh,synapsys --test-enable --test-tags /synapsys,/synapsys_mesh > "$OUT/p6_native_tests.log" 2>&1; RC=$?
SUMLINE=$(grep -E "[0-9]+ failed, [0-9]+ error\(s\) of [0-9]+ tests" "$OUT/p6_native_tests.log" | tail -1); echo "$SUMLINE" > "$OUT/p6_test_summary.txt"
TF=$(echo "$SUMLINE" | sed -nE 's/.*[^0-9]([0-9]+) failed, ([0-9]+) error\(s\) of ([0-9]+) tests.*/\1/p'); TE=$(echo "$SUMLINE" | sed -nE 's/.*[^0-9]([0-9]+) failed, ([0-9]+) error\(s\) of ([0-9]+) tests.*/\2/p'); TN=$(echo "$SUMLINE" | sed -nE 's/.*[^0-9]([0-9]+) failed, ([0-9]+) error\(s\) of ([0-9]+) tests.*/\3/p')
say "tests exit=$RC failed=${TF:-?} errors=${TE:-?} of ${TN:-?}"
if [ $RC -eq 0 ] && [ "${TF:-x}" = 0 ] && [ "${TE:-x}" = 0 ] && [ "${TN:-0}" -gt 0 ] 2>/dev/null; then gset TESTS PASS; else gset TESTS FAIL; fi
UPG_PROBE_OK=0
if [ "${G[UPGRADE]}" = PASS ]; then neut "$SDB" || die "neutralisation not verified before upgraded probe"; probe "$SDB" "$OV" "$OUT/p6_func_upgraded.txt" && UPG_PROBE_OK=1; fi

say "== PHASE 7: rollback proof (scratch cluster; live untouched) + functional recovery (C06) =="
RBOK=1
spg -d postgres -c "create database $SDBRB" >>"$LOG" 2>&1 || RBOK=0
docker exec -i "$SPG" pg_restore -U odoo -d "$SDBRB" --no-owner < "$BK/$DB.dump" > "$OUT/p7_restore.log" 2>&1 || RBOK=0
spg -d "$SDBRB" -Atc "$MODQ" > "$OUT/p7_modules_rolledback.txt" 2>>"$LOG"; cmp -s "$OUT/p7_modules_rolledback.txt" "$OUT/p1_prestate_modules.txt" || RBOK=0
[ "$(HL "$RADD")" = "$LIVE_HL0" ] || { RBOK=0; say "restored addons copy != live addons tree"; }
# C06: the rollback database gets its OWN independently restored filestore, manifest-checked against the live manifest
if [ "${G[BACKUP_FILESTORE]}" = PASS ]; then
  RBFS=0
  if mkdir -p "$FSR2" && tar -xf "$BK/filestore.tar" -C "$FSR2" 2>>"$LOG" && ( cd "$FSR2/filestore/$DB" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum ) > "$OUT/p7_filestore_manifest_rollback.sha256" 2>>"$LOG" \
     && LC_ALL=C sort -k2 "$OUT/p2_filestore_manifest_live.sha256" | cmp -s - <(LC_ALL=C sort -k2 "$OUT/p7_filestore_manifest_rollback.sha256") \
     && mkdir -p "$FSDP2/filestore" && cp -a "$FSR2/filestore/$DB" "$FSDP2/filestore/$SDBRB" && chmod -R a+rwX "$FSDP2"; then RBFS=1; FSDATA="$FSDP2"
  else RBOK=0; say "rollback filestore restore failed or differs from the live manifest"; fi
fi
rb_fs_ok(){ local f="$OUT/p7_func_rolledback.txt" b="$OUT/p4_func_baseline.txt" k v w
  for k in total sampled ok bad missing; do v=$(fsnum "$f" $k); w=$(fsnum "$b" $k); [[ "$v" =~ ^[0-9]+$ ]] && [[ "$w" =~ ^[0-9]+$ ]] || return 1; done
  [ "$(fsnum "$f" sampled)" -gt 0 ] && [ "$(fsnum "$f" ok)" = "$(fsnum "$f" sampled)" ] && [ "$(fsnum "$f" bad)" = 0 ] && [ "$(fsnum "$f" missing)" = 0 ] \
    && [ "$(fsnum "$f" total)" = "$(fsnum "$b" total)" ] && [ "$(fsnum "$f" sampled)" = "$(fsnum "$b" sampled)" ]; }
[ $RBOK = 1 ] && gset ROLLBACK PASS || gset ROLLBACK FAIL
if [ "$RBOK" = 1 ] && [ "$BASE_OK" = 1 ]; then
  if neut "$SDBRB"; then
    probe "$SDBRB" "$RADD" "$OUT/p7_func_rolledback.txt"; PRC=$?
    RBERR=$(grep -acE " (ERROR|CRITICAL) " "$OUT/p7_func_rolledback.txt.log" 2>/dev/null)
    if [ $PRC -ne 0 ] || [ "${RBERR:-1}" != 0 ]; then gset ROLLBACK_FUNCTIONAL FAIL; say "rolled-back application did not start cleanly (exit/errors=$RBERR)"
    elif ! diff <(grep -a '^FUNC ' "$OUT/p4_func_baseline.txt") <(grep -a '^FUNC ' "$OUT/p7_func_rolledback.txt") > "$OUT/p7_func_diff.txt"; then gset ROLLBACK_FUNCTIONAL FAIL; say "rolled-back behaviour differs from pre-upgrade baseline (p7_func_diff.txt)"
    elif [ "${G[FILESTORE_FUNCTIONAL]}" = PASS ] && ! rb_fs_ok; then gset ROLLBACK_FUNCTIONAL FAIL; say "attachment recovery after rollback not demonstrated: need sampled>0, all ok, none bad or missing, totals equal to the baseline"
    elif [ "$UPG_PROBE_OK" != 1 ]; then gset ROLLBACK_FUNCTIONAL INCOMPLETE; say "probe sensitivity unproven: upgraded state could not be probed"
    elif diff <(grep -a '^FUNC ' "$OUT/p4_func_baseline.txt") <(grep -a '^FUNC ' "$OUT/p6_func_upgraded.txt") >/dev/null; then gset ROLLBACK_FUNCTIONAL INCOMPLETE; say "probe is blind: upgraded and baseline probes are identical, so rollback equality proves nothing"
    else gset ROLLBACK_FUNCTIONAL PASS; fi
  else die "neutralisation not verified for rollback database"; fi
else gset ROLLBACK_FUNCTIONAL FAIL; say "functional rollback not demonstrable (structural rollback or baseline probe failed)"; fi
[ "$(HL "$ADDONS_DIR")" = "$LIVE_HL0" ] || { gset ISOLATION FAIL; say "LIVE addons tree CHANGED during the run (prestate not preserved)"; }
say "done; scratch resources removed by finalize (owned only). LIVE was only read."
finalize
