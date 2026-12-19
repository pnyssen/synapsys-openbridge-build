#!/usr/bin/env bash
# v3 regression: new coverage for corrections C01-C06 (fake docker + host-tool shims). Usage: bash run_regression_v3.sh <ABSOLUTE script> <zip> <collector>
# The original 14-scenario runner (run_regression.sh, byte-identical to v2) is replayed separately by run_all.sh.
S="$1"; ZIP="$2"; COL="$3"; PASS=0; FAILN=0
HERE=$(cd "$(dirname "$0")" && pwd)
REAL_TAR=$(PATH=/usr/bin:/bin type -P tar); REAL_SHA=$(PATH=/usr/bin:/bin type -P sha256sum); REAL_SED=$(PATH=/usr/bin:/bin type -P sed); REAL_GREP=$(PATH=/usr/bin:/bin type -P grep)
mk(){ T=$(mktemp -d); mkdir -p "$T/bin" "$T/addons/base_x" "$T/w" "$T/fsroot/filestore/synapsys_v20/ab" "$T/fsroot/filestore/synapsys_v20/cd"
  echo a > "$T/fsroot/filestore/synapsys_v20/ab/file1"; echo b > "$T/fsroot/filestore/synapsys_v20/cd/file2"; echo c > "$T/addons/base_x/m.py"
  cp "$HERE/fake_docker.sh" "$T/bin/docker"; chmod +x "$T/bin/docker"; cp "$ZIP" "$T/w/synapsys_v20_cumulative_20261217.zip"; cp "$COL" "$T/w/t0_collect_v2.sh"
  cat > "$T/bin/tar" <<SH
#!/usr/bin/env bash
has(){ case ",\$FAKE_FAIL," in *",\$1,"*) return 0;; esac; return 1; }
case "\$*" in *task277_return_bundle*) has tar_fail && exit 2;; esac
$REAL_TAR "\$@"; rc=\$?
if has archive_tampered; then prev=""; for a in "\$@"; do if [ "\$prev" = "-czf" ]; then case "\$a" in *task277_return_bundle*) d=\$(mktemp -d); $REAL_TAR -xzf "\$a" -C "\$d" && echo tampered >> "\$d"/evidence_*/run.log && $REAL_TAR -czf "\$a" -C "\$d" . ;; esac; fi; prev="\$a"; done; fi
if has archive_corrupt; then prev=""; for a in "\$@"; do [ "\$prev" = "-czf" ] && case "\$a" in *task277_return_bundle*) head -c 60 "\$a" > "\$a.x" && mv "\$a.x" "\$a";; esac; prev="\$a"; done; fi
exit \$rc
SH
  cat > "$T/bin/sha256sum" <<SH
#!/usr/bin/env bash
has(){ case ",\$FAKE_FAIL," in *",\$1,"*) return 0;; esac; return 1; }
case "\$PWD" in *stage_*) case "\$*" in *-c*) ;; *) has manifest_fail && exit 2; has manifest_empty && exit 0;; esac;; esac
exec $REAL_SHA "\$@"
SH
  cat > "$T/bin/sed" <<SH
#!/usr/bin/env bash
has(){ case ",\$FAKE_FAIL," in *",\$1,"*) return 0;; esac; return 1; }
case "\$*" in *-i*) has sed_fail && exit 2; has canary_survives && exit 0;; esac
exec $REAL_SED "\$@"
SH
  cat > "$T/bin/grep" <<SH
#!/usr/bin/env bash
has(){ case ",\$FAKE_FAIL," in *",\$1,"*) return 0;; esac; return 1; }
case "\$1" in -raEi) has scan_error && exit 2;; esac
exec $REAL_GREP "\$@"
SH
  chmod +x "$T/bin/tar" "$T/bin/sha256sum" "$T/bin/sed" "$T/bin/grep"; }
run(){ # name fail-list expect_exit expect_regex... ; options via env: OUTRX NOSTART NOBUNDLE BUNDLEPERM MOUNTFS NEUTMIN
  local name="$1" fl="$2" want="$3"; shift 3; mk
  [ -n "${PRE:-}" ] && eval "$PRE"
  ( cd "$T" && FT="$T" FAKE_SCRIPT="$S" FAKE_FAIL="$fl" PATH="$T/bin:$PATH" bash "$S" "$T/w" > "$T/stdout.txt" 2>&1 ); local rc=$?
  local res; res=$(cat "$T"/w/evidence_*/RESULT.txt 2>/dev/null); local ok=1 why=""
  if [ "$want" = "!0" ]; then [ "$rc" != 0 ] || { ok=0; why="$why exit=0 want nonzero;"; }; else [ "$rc" = "$want" ] || { ok=0; why="$why exit=$rc want=$want;"; }; fi
  for pat in "$@"; do echo "$res" | grep -qE "$pat" || { ok=0; why="$why missing[$pat];"; }; done
  [ -n "${OUTRX:-}" ] && { grep -qE "$OUTRX" "$T/stdout.txt" || { ok=0; why="$why stdout-missing[$OUTRX];"; }; }
  [ -s "$T/forbidden.log" ] && { ok=0; why="$why FORBIDDEN:$(head -1 "$T/forbidden.log");"; }
  grep -E "postgres-1|odoo20-odoo-1" "$T/rm.log" 2>/dev/null | grep -q . && { ok=0; why="$why removed live;"; }
  if [ -n "${NOSTART:-}" ]; then grep -qE 'odoo:[^ ]+ odoo (-d|shell) ' "$T/calls.log" && { ok=0; why="$why scratch odoo STARTED;"; }; fi
  if [ -n "${NOLIVEWRITE:-}" ]; then
    grep -E "^(stop|restart|kill|pause|rename|volume (rm|create)|network disconnect) " "$T/calls.log" 2>/dev/null | grep -qE "odoo20-odoo-1|postgres-1|odoo-data" && { ok=0; why="$why live container/volume mutated;"; }
    grep -E "^exec" "$T/calls.log" 2>/dev/null | grep -E "postgres-1" | grep -qiE "(drop|alter|insert|update|delete|truncate|create (database|table|role))" && { ok=0; why="$why live DB write;"; }
    grep -E "^cp |^run " "$T/calls.log" 2>/dev/null | grep -E "odoo20-odoo-1:" | grep -qE ":[^ ]* [^ ]*$" && grep -qE "^cp [^ ]+ odoo20-odoo-1:" "$T/calls.log" && { ok=0; why="$why copy INTO live container;"; }
  fi
  if [ -n "${CLEANED:-}" ]; then grep -q "t277" "$T/rm.log" 2>/dev/null || { ok=0; why="$why owned scratch not cleaned after interruption;"; }; fi
  if [ -n "${NOPASSCLAIM:-}" ]; then echo "$res" | grep -q 'QUALIFICATION_EVIDENCE=PASS' && { ok=0; why="$why PASS claimed;"; }; fi
  local nb; nb=$(ls "$T"/w/task277_return_bundle_*.tar.gz 2>/dev/null | wc -l)
  if [ -n "${NOBUNDLE:-}" ]; then { [ "$nb" = 0 ] && ! ls "$T"/w/task277_return_bundle_* >/dev/null 2>&1; } || { ok=0; why="$why bundle left behind;"; }; fi
  if [ "$nb" -gt 0 ]; then
    [ "$want" = 0 ] || [ "$want" = 4 ] || [ "$want" = 3 ] ; 
    mkdir -p "$T/x" && tar -xzf "$T"/w/task277_return_bundle_*.tar.gz -C "$T/x"
    [ -n "${EXCL:-}" ] && grep -raE "$EXCL" "$T/x" >/dev/null 2>&1 && { ok=0; why="$why foreign context evidence in bundle;"; }
    grep -raE 's3cretvalue|quoted pw|abcDEF123|livepw|AKIAABCDEFGH|eyJhbGciOiJ|BEGIN RSA PRIVATE|MIIEowIB' "$T/x" >/dev/null 2>&1 && { ok=0; why="$why SECRET IN BUNDLE;"; }
    ( cd "$T/x"/evidence_* && sha256sum -c SHA256SUMS >/dev/null 2>&1 ) || { ok=0; why="$why bundle manifest invalid;"; }
    [ -f "$T/w/.t277env_"* ] 2>/dev/null && { ok=0; why="$why env file left;"; }
    if [ -n "${BUNDLEPERM:-}" ]; then [ "$(stat -c %a "$T"/w/task277_return_bundle_*.tar.gz)" = 600 ] || { ok=0; why="$why bundle mode;"; }; [ "$(stat -c %a "$T"/w/evidence_*)" = 700 ] || { ok=0; why="$why evidence dir mode;"; }; fi
  fi
  if [ -n "${MOUNTFS:-}" ]; then grep -qE -- '-v [^ ]*fsdata_[0-9]+:/var/lib/odoo' "$T/shell_calls.log" 2>/dev/null || { ok=0; why="$why restored filestore not mounted into scratch odoo;"; }; fi
  if [ -n "${NEUTMIN:-}" ]; then [ "$(grep -c 'update ir_cron' "$T/neut.log" 2>/dev/null)" -ge "$NEUTMIN" ] || { ok=0; why="$why neutralisation not re-applied before each start;"; }; fi
  [ $ok = 1 ] && { PASS=$((PASS+1)); echo "PASS  $name"; } || { FAILN=$((FAILN+1)); echo "FAIL  $name :$why"; }
  [ -n "${KEEP:-}" ] || rm -rf "$T"; }
r(){ run "$@"; unset OUTRX NOSTART NOBUNDLE BUNDLEPERM MOUNTFS NEUTMIN PRE NOLIVEWRITE CLEANED NOPASSCLAIM EXCL; }
# --- positive: every gate PASS, controls visible (all corrections)
BUNDLEPERM=1 MOUNTFS=1 NEUTMIN=5 r v3_happy_all_gates_pass "" 0 'GATE T0_COLLECTION=PASS' 'GATE T0_QUALIFICATION=PASS' 'GATE NEUTRALISE=PASS' 'GATE FILESTORE_FUNCTIONAL=PASS' 'GATE ROLLBACK=PASS' 'GATE ROLLBACK_FUNCTIONAL=PASS' 'GATE REDACTION=PASS' 'G2_RECOVERY=COMPLETE' 'QUALIFICATION_EVIDENCE=PASS'
r v3_c01_payment_provider_neutralised "pp_present" 0 'GATE NEUTRALISE=PASS' 'QUALIFICATION_EVIDENCE=PASS'
# --- C01 neutralisation fails closed, scratch Odoo never starts
NOSTART=1 NOBUNDLE= r v3_c01_neutralise_update_fails "neut_fail" 3 'GATE NEUTRALISE=FAIL' 'GATE UPGRADE=NOT_RUN' 'QUALIFICATION_EVIDENCE=FAIL'
NOSTART=1 r v3_c01_residual_active_integration "neut_residual" 3 'GATE NEUTRALISE=FAIL' 'GATE UPGRADE=NOT_RUN'
NOSTART=1 r v3_c01_readback_unverifiable "neut_unverified" 3 'GATE NEUTRALISE=FAIL' 'GATE UPGRADE=NOT_RUN'
NOSTART=1 r v3_c01_payment_provider_residual "pp_present,pp_residual" 3 'GATE NEUTRALISE=FAIL'
# --- C02 sensitive evidence
r v3_c02_pem_jwt_aws_redacted "leak2,leak" 0 'GATE REDACTION=PASS' 'QUALIFICATION_EVIDENCE=PASS'
OUTRX='BUNDLE REFUSED' NOBUNDLE=1 r v3_c02_redactor_error_blocks_bundle "sed_fail" 3 'GATE REDACTION=FAIL'
OUTRX='BUNDLE REFUSED' NOBUNDLE=1 r v3_c02_canary_survives_blocks_bundle "canary_survives,leak" 3 'GATE REDACTION=FAIL'
OUTRX='BUNDLE REFUSED' NOBUNDLE=1 r v3_c02_scanner_error_fails_closed "scan_error" 3 'GATE REDACTION=FAIL'
# --- C03 evidence integrity and exit status (every other gate PASS, exit must still be nonzero)
OUTRX='BUNDLE INVALID' NOBUNDLE=1 r v3_c03_manifest_generation_fails "manifest_fail" 3 'QUALIFICATION_EVIDENCE=PASS'
OUTRX='BUNDLE INVALID' NOBUNDLE=1 r v3_c03_manifest_silently_empty "manifest_empty" 3 'QUALIFICATION_EVIDENCE=PASS'
OUTRX='BUNDLE INVALID' NOBUNDLE=1 r v3_c03_archive_creation_fails "tar_fail" 3 'QUALIFICATION_EVIDENCE=PASS'
OUTRX='BUNDLE INVALID' NOBUNDLE=1 r v3_c03_archive_corrupt_detected "archive_corrupt" 3 'QUALIFICATION_EVIDENCE=PASS'
OUTRX='BUNDLE INVALID' NOBUNDLE=1 r v3_c03_archive_content_tampered "archive_tampered" 3 'QUALIFICATION_EVIDENCE=PASS'
# --- C04 T0 qualification semantics
r v3_c04_predicate_mismatch "t0_mismatch" 3 'GATE T0_COLLECTION=PASS' 'GATE T0_QUALIFICATION=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
r v3_c04_missing_evidence_unresolved "t0_missing" 4 'GATE T0_COLLECTION=PASS' 'GATE T0_QUALIFICATION=INCOMPLETE' 'QUALIFICATION_EVIDENCE=INCOMPLETE'
r v3_c04_no_module_evidence_unresolved "t0_empty" 4 'GATE T0_QUALIFICATION=INCOMPLETE' 'QUALIFICATION_EVIDENCE=INCOMPLETE'
r v3_c04_collection_incomplete "t0_collect" 4 'GATE T0_COLLECTION=INCOMPLETE' 'GATE T0_QUALIFICATION=INCOMPLETE' 'QUALIFICATION_EVIDENCE=INCOMPLETE'
# --- C05 functional filestore recovery
r v3_c05_attachments_unreadable_bad "fs_func_bad" 3 'GATE RESTORE_FILESTORE=PASS' 'GATE FILESTORE_FUNCTIONAL=FAIL' 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED'
r v3_c05_attachments_missing "fs_func_missing" 3 'GATE RESTORE_FILESTORE=PASS' 'GATE FILESTORE_FUNCTIONAL=FAIL' 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED'
r v3_c05_no_attachments_cannot_demonstrate "fs_func_none" 4 'GATE RESTORE_FILESTORE=PASS' 'GATE FILESTORE_FUNCTIONAL=INCOMPLETE' 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED'
r v3_c05_orm_probe_fails "shell_fail" 3 'GATE FILESTORE_FUNCTIONAL=FAIL' 'GATE ROLLBACK_FUNCTIONAL=FAIL' 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED'
r v3_c05_no_filestore_functional_incomplete "nofs" 4 'GATE FILESTORE_FUNCTIONAL=INCOMPLETE' 'G2_RECOVERY=INCOMPLETE_FILESTORE_UNVERIFIED'
# --- C06 functional rollback: structure passes, behaviour must too
r v3_c06_structural_ok_functional_differs "rb_func_differs" 3 'GATE ROLLBACK=PASS' 'GATE ROLLBACK_FUNCTIONAL=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
r v3_c06_probe_blind_not_accepted "probe_blind" 4 'GATE ROLLBACK=PASS' 'GATE ROLLBACK_FUNCTIONAL=INCOMPLETE' 'QUALIFICATION_EVIDENCE=INCOMPLETE'
r v3_c06_rolledback_app_will_not_start "rb_shell_fail" 3 'GATE ROLLBACK=PASS' 'GATE ROLLBACK_FUNCTIONAL=FAIL'
r v3_c06_rolledback_app_logs_errors "rb_errors" 3 'GATE ROLLBACK=PASS' 'GATE ROLLBACK_FUNCTIONAL=FAIL'
r v3_c06_structural_rollback_fails "rollback" 3 'GATE ROLLBACK=FAIL' 'GATE ROLLBACK_FUNCTIONAL=FAIL'
# --- D009 acceptance conditions A01-A12 (D009 partial return, 2026-12-19): script-scope mapping. A03/A04/A06/A07/A10/A12 are Worker/sensor/native surfaces, not this script.
# A02 prestate preservation: live containers/volume/DB never mutated, on success and on failure paths
NOLIVEWRITE=1 r v3_a02_live_untouched_success "" 0 'QUALIFICATION_EVIDENCE=PASS'
NOLIVEWRITE=1 NOSTART=1 r v3_a02_live_untouched_neutralise_fail "neut_fail" 3 'GATE NEUTRALISE=FAIL'
NOLIVEWRITE=1 r v3_a02_live_untouched_functional_fail "rb_func_differs" 3 'GATE ROLLBACK_FUNCTIONAL=FAIL'
# A01 source integrity: altered cumulative package or collector is rejected before any scratch resource exists
PRE='echo tamper >> "$T/w/synapsys_v20_cumulative_20261217.zip"' NOSTART=1 r v3_a01_package_hash_mismatch_rejected "" '!0'
PRE='echo tamper >> "$T/w/t0_collect_v2.sh"' NOSTART=1 r v3_a01_collector_hash_mismatch_rejected "" '!0'
# A08 context isolation: foreign evidence left in the workdir never enters this run's bundle
PRE='mkdir -p "$T/w/evidence_20200101000000999" && echo FOREIGNCTX_OTHER_WORK_OBJECT > "$T/w/evidence_20200101000000999/x.txt"' EXCL='FOREIGNCTX_OTHER_WORK_OBJECT' r v3_a08_foreign_evidence_not_bundled "" 0 'QUALIFICATION_EVIDENCE=PASS'
# A09 recovery: interruption cleans only owned scratch, claims nothing, touches no live resource
CLEANED=1 NOPASSCLAIM=1 NOLIVEWRITE=1 r v3_a09_interrupt_cleans_owned_no_pass_claim "interrupt_shell" '!0'
echo "SUMMARY(v3 new): pass=$PASS fail=$FAILN"; [ $FAILN = 0 ]
