#!/usr/bin/env bash
# Regression for task277_host_intervention_v2.sh with fake docker + failure injection. Usage: bash run_regression.sh <script> <zip> <collector>
S="$1"; ZIP="$2"; COL="$3"; PASS=0; FAILN=0
HERE=$(cd "$(dirname "$0")" && pwd)
mk(){ T=$(mktemp -d); mkdir -p "$T/bin" "$T/addons/base_x" "$T/w" "$T/fsroot/filestore/synapsys_v20/ab" "$T/fsroot/filestore/synapsys_v20/cd"
  echo a > "$T/fsroot/filestore/synapsys_v20/ab/file1"; echo b > "$T/fsroot/filestore/synapsys_v20/cd/file2"; echo c > "$T/addons/base_x/m.py"
  cp "$HERE/fake_docker.sh" "$T/bin/docker"; chmod +x "$T/bin/docker"; cp "$ZIP" "$T/w/synapsys_v20_cumulative_20261217.zip"; cp "$COL" "$T/w/t0_collect_v2.sh"; }
run(){ # name fail-list expect_exit expect_regex...
  local name="$1" fl="$2" want="$3"; shift 3; mk
  ( cd "$T" && FT="$T" FAKE_FAIL="$fl" PATH="$T/bin:$PATH" bash "$S" "$T/w" > "$T/stdout.txt" 2>&1 ); local rc=$?
  local res; res=$(cat "$T"/w/evidence_*/RESULT.txt 2>/dev/null); local ok=1 why=""
  [ "$rc" = "$want" ] || { ok=0; why="$why exit=$rc want=$want;"; }
  for pat in "$@"; do echo "$res" | grep -qE "$pat" || { ok=0; why="$why missing[$pat];"; }; done
  [ -s "$T/forbidden.log" ] && { ok=0; why="$why FORBIDDEN:$(head -1 "$T/forbidden.log");"; }
  # live containers never removed; only owned scratch resources removed
  grep -E "postgres-1|odoo20-odoo-1" "$T/rm.log" 2>/dev/null | grep -q . && { ok=0; why="$why removed live;"; }
  # no secret in bundle
  if ls "$T"/w/task277_return_bundle_*.tar.gz >/dev/null 2>&1; then
    mkdir -p "$T/x" && tar -xzf "$T"/w/task277_return_bundle_*.tar.gz -C "$T/x"
    grep -rIE 's3cretvalue|quoted pw|abcDEF123|livepw' "$T/x" >/dev/null 2>&1 && { ok=0; why="$why SECRET IN BUNDLE;"; }
    [ -f "$T/w/.t277env_"* ] 2>/dev/null && { ok=0; why="$why env file left;"; }
  fi
  [ $ok = 1 ] && { PASS=$((PASS+1)); echo "PASS  $name"; } || { FAILN=$((FAILN+1)); echo "FAIL  $name :$why"; }
  KEEP="${KEEP:-}"; [ -n "$KEEP" ] || rm -rf "$T"; }
run happy_path ""                 0 'QUALIFICATION_EVIDENCE=PASS' 'G2_RECOVERY=COMPLETE' 'GATE REDACTION=PASS'
run no_filestore_mount "nofs"     4 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED' 'GATE BACKUP_FILESTORE=INCOMPLETE' 'GATE RESTORE_FILESTORE=INCOMPLETE' 'QUALIFICATION_EVIDENCE=INCOMPLETE'
run empty_filestore_dir "nofs_dir" 4 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED'
run filestore_restore_corrupt "fs_corrupt" 3 'GATE RESTORE_FILESTORE=FAIL' 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED' 'QUALIFICATION_EVIDENCE=FAIL'
run restore_fails "restore"       3 'GATE RESTORE_DB=FAIL' 'QUALIFICATION_EVIDENCE=FAIL' 'G2_RECOVERY=NOT_ESTABLISHED' 'GATE UPGRADE=NOT_RUN'
run restore_readback_differs "restore_diff" 3 'GATE RESTORE_DB=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
run upgrade_fails "upgrade"       3 'GATE UPGRADE=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
run tests_fail "tests"            3 'GATE TESTS=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
run rollback_fails "rollback"     3 'GATE ROLLBACK=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
run isolation_breached "isolation" 3 'GATE ISOLATION=FAIL' 'GATE RESTORE_DB=NOT_RUN' 'QUALIFICATION_EVIDENCE=FAIL'
run scratch_name_exists "spg_exists" 3 'QUALIFICATION_EVIDENCE=FAIL' 'GATE ISOLATION=NOT_RUN'
run scratch_not_owned "label_mismatch" 3 'GATE ISOLATION=FAIL'
run credential_leak_in_logs "leak" 0 'GATE REDACTION=PASS' 'QUALIFICATION_EVIDENCE=PASS'
run backup_fails "dump_fail"      3 'GATE BACKUP_DB=FAIL' 'G2_RECOVERY=NOT_ESTABLISHED'
echo "SUMMARY: pass=$PASS fail=$FAILN"; [ $FAILN = 0 ]
