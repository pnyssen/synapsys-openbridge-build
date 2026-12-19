#!/usr/bin/env bash
# READ-ONLY D007 T0 collector v2 (supplements v1 ab4ba24e...). Observation only; one report file; no secrets recorded.
# Every command's exit status is recorded; a failed command is a visible FAIL line, never silently skipped.
# Usage: ADDONS_DIR=... DB=synapsys_v20 [PSQL="psql -U u"] [CONTAINER=name] bash t0_collect_v2.sh OUT.md
set -u
OUT="${1:?usage: t0_collect_v2.sh OUT.md}"; : "${ADDONS_DIR:?}"; : "${DB:?}"; PSQL="${PSQL:-psql}"; CONTAINER="${CONTAINER:-}"
FAILS=0
run(){ # run LABEL cmd...
  local l="$1"; shift; echo "### $l"; local o; o=$("$@" 2>&1); local rc=$?
  printf '%s\n' "$o"; echo "[exit=$rc]"; [ $rc -ne 0 ] && { echo "FAIL: $l"; FAILS=$((FAILS+1)); }; return 0; }
q(){ run "sql: $1" $PSQL -d "$DB" -Atc "$2"; }
{
echo "# T0 host collection v2 (read-only) $(date -u +%FT%TZ) host=$(hostname)"
echo "## executor entitlement"; run "whoami" id
echo "## addon source (sha256 sorted; pyc excluded)"
run "addon hashes" bash -c "cd '$ADDONS_DIR' && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print | LC_ALL=C sort | xargs -r sha256sum"
run "addon tree digest" bash -c "cd '$ADDONS_DIR' && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print | LC_ALL=C sort | xargs -r sha256sum | sha256sum"
echo "## mount provenance"
if [ -n "$CONTAINER" ]; then run "container mounts" docker inspect --format '{{json .Mounts}} image={{.Image}} started={{.State.StartedAt}}' "$CONTAINER"; else echo "SKIPPED: CONTAINER not set (mount provenance UNVERIFIED)"; FAILS=$((FAILS+1)); fi
run "addon path realpath/mount" bash -c "readlink -f '$ADDONS_DIR'; df -P '$ADDONS_DIR' | tail -1"
echo "## DB identity"
q uuid "select current_database(), (select value from ir_config_parameter where key='database.uuid');"
echo "## modules"
q modules "select name,state,latest_version from ir_module_module where name like 'synapsys%' order by name;"
echo "## model / action / guard / ACL evidence"
q models "select model,id from ir_model where model like 'synapsys%' or model like 'x_ss%' order by model;"
q actions "select id,name->>'en_US',binding_model_id,state from ir_act_server where model_id in (select id from ir_model where model like 'synapsys%') order by id;"
q rules "select id,name->>'en_US',perm_read,perm_write,perm_create,perm_unlink from ir_rule where model_id in (select id from ir_model where model like 'synapsys%') order by id;"
q acl "select m.model,a.name,a.perm_read,a.perm_write,a.perm_create,a.perm_unlink from ir_model_access a join ir_model m on m.id=a.model_id where m.model like 'synapsys%' order by 1,2;"
echo "## control activation / transaction state"
q params "select key from ir_config_parameter where key like 'synapsys%' order by key;"
q load "select id,state,write_date from synapsys_v19_source_load order by id;"
q counts "select (select count(*) from x_ss_outcome),(select count(*) from x_ss_benefit_register);"
echo "## summary"; echo "FAILS=$FAILS"; [ $FAILS -eq 0 ] && echo "T0_COLLECTION_COMPLETE_NOT_A_PASS" || echo "T0_COLLECTION_INCOMPLETE"
} > "$OUT"
tail -2 "$OUT"; sha256sum "$OUT"
