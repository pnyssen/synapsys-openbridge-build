#!/usr/bin/env bash
# Release 2 upgrade dry-run ON A COPY of synapsys_v20. For the release lane (sole host writer) to run under its own CHG/D007 lock.
# Never touches the live database: every Odoo and SQL command below names $COPY. Set the variables to the real host values first.
set -euo pipefail
: "${LIVE_DB:=synapsys_v20}"            # live database: never opened by this script; the copy comes from $DUMP
: "${COPY:=synapsys_v20_r2dry}"         # throwaway copy; dropped at the end unless KEEP=1
: "${ODOO_CMD:?set ODOO_CMD to the odoo-bin invocation on the host}"
: "${PSQL:?set PSQL to a psql invocation that can reach the cluster}"
: "${DUMP:?set DUMP to the fresh pre-release backup of LIVE_DB (pg_dump -Fc file, e.g. the R1 backup of the release)}"
: "${PG_RESTORE:?set PG_RESTORE to a pg_restore invocation that reads the dump on stdin}"
: "${ADDONS_PATH:?full addons path as the Odoo process sees it, with the Release 2 synapsys addon first}"

count() {  # $1 = model; counts synapsys-owned records via ir_model_data
  $PSQL -d "$COPY" -Atc "select count(*) from ir_model_data where module='synapsys' and model='$1'"
}
snap() {
  echo "menus=$(count ir.ui.menu) act_window=$(count ir.actions.act_window) client=$(count ir.actions.client) views=$(count ir.ui.view)" \
       "acl=$(count ir.access) version=$($PSQL -d "$COPY" -Atc "select latest_version from ir_module_module where name='synapsys'")"
}

# Copy from the backup file, not CREATE DATABASE ... TEMPLATE: a template copy needs every live session closed (an outage).
$PSQL -d postgres -c "create database \"$COPY\""
$PG_RESTORE --no-owner -d "$COPY" < "$DUMP"
echo "BEFORE $(snap)"
$ODOO_CMD -d "$COPY" --addons-path="$ADDONS_PATH" -u synapsys --stop-after-init --no-http 2>&1 | tee r2dry_upgrade.log
grep -c " ERROR " r2dry_upgrade.log && { echo "ERROR lines found"; exit 1; } || true
echo "AFTER  $(snap)"
# Compare AFTER - BEFORE with review/r2_release/RELEASE_DELTA_vs_caa54be.json (by_kind deltas; ACL delta 0; removed xmlids gone).
for x in menu_arch_fractal_evidence menu_stage_flow_assets_gate_decisions action_op_workflow_gates; do
  echo "$x present: $($PSQL -d "$COPY" -Atc "select count(*) from ir_model_data where module='synapsys' and name='$x'")"
done
[ "${KEEP:-0}" = 1 ] || $PSQL -d postgres -c "drop database \"$COPY\""
