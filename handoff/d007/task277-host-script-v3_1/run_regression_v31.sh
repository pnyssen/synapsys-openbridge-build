#!/usr/bin/env bash
# v3.1 regression: targeted tests for D007 R4 defects C02 C03(sidecar) C04 C05 C06 (run after run_regression_v3.sh; fake docker + host shims) (fake docker + host-tool shims). Usage: bash run_regression_v3.sh <ABSOLUTE script> <zip> <collector>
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
prevd=""; dd=""; for a in "\$@"; do [ "\$prevd" = "-C" ] && dd="\$a"; prevd="\$a"; done
$REAL_TAR "\$@"; rc=\$?
case "\$*" in *addons.tgz*) has addons_restore_differs && case "\$*" in *-xzf*) echo tamper >> "\$dd"/addons/base_x/m.py;; esac;; esac
case "\$*" in *fsrestorerb_*) has rb_fs_tamper && { f=\$(find "\$dd" -type f | head -1); echo t >> "\$f"; };; esac
if has archive_tampered; then prev=""; for a in "\$@"; do if [ "\$prev" = "-czf" ]; then case "\$a" in *task277_return_bundle*) d=\$(mktemp -d); $REAL_TAR -xzf "\$a" -C "\$d" && echo tampered >> "\$d"/evidence_*/run.log && $REAL_TAR -czf "\$a" -C "\$d" . ;; esac; fi; prev="\$a"; done; fi
if has archive_corrupt; then prev=""; for a in "\$@"; do [ "\$prev" = "-czf" ] && case "\$a" in *task277_return_bundle*) head -c 60 "\$a" > "\$a.x" && mv "\$a.x" "\$a";; esac; prev="\$a"; done; fi
exit \$rc
SH
  cat > "$T/bin/sha256sum" <<SH
#!/usr/bin/env bash
has(){ case ",\$FAKE_FAIL," in *",\$1,"*) return 0;; esac; return 1; }
case "\$*" in *task277_return_bundle*) has sidecar_fail && exit 2;; esac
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
  ( cd "$T" && eval "${ENVX:-true}"; FT="$T" FAKE_SCRIPT="$S" FAKE_FAIL="$fl" PATH="$T/bin:$PATH" bash "$S" "$T/w" > "$T/stdout.txt" 2>&1 ); local rc=$?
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
    [ -n "${SECRX:-}" ] && grep -raE "$SECRX" "$T/x" >/dev/null 2>&1 && { ok=0; why="$why SECRET REMAINS IN BUNDLE[$SECRX];"; }
    [ -n "${KEEPRX:-}" ] && { grep -raE "$KEEPRX" "$T/x" >/dev/null 2>&1 || { ok=0; why="$why over-redaction: [$KEEPRX] missing;"; }; }
    ( cd "$T/x"/evidence_* && sha256sum -c SHA256SUMS >/dev/null 2>&1 ) || { ok=0; why="$why bundle manifest invalid;"; }
    [ -f "$T/w/.t277env_"* ] 2>/dev/null && { ok=0; why="$why env file left;"; }
    if [ -n "${BUNDLEPERM:-}" ]; then [ "$(stat -c %a "$T"/w/task277_return_bundle_*.tar.gz)" = 600 ] || { ok=0; why="$why bundle mode;"; }; [ "$(stat -c %a "$T"/w/evidence_*)" = 700 ] || { ok=0; why="$why evidence dir mode;"; }; fi
  fi
  if [ -n "${MOUNTFS:-}" ]; then grep -qE -- '-v [^ ]*fsdata_[0-9]+:/var/lib/odoo' "$T/shell_calls.log" 2>/dev/null || { ok=0; why="$why restored filestore not mounted into scratch odoo;"; }; fi
  if [ -n "${NOLIVEMOUNT:-}" ]; then grep -qF -- "-v $T/addons:" "$T/calls.log" && { ok=0; why="$why LIVE addons dir mounted into a container;"; }; grep -qE -- '-v [^ ]*addonsrestore_[0-9]+/addons:' "$T/shell_calls.log" 2>/dev/null || { ok=0; why="$why restored addons copy not used;"; }; fi
  if [ -n "${MOUNTRB:-}" ]; then grep -qE -- '-v [^ ]*fsdatarb_[0-9]+:/var/lib/odoo .*odoo shell -d [^ ]+_rb' "$T/shell_calls.log" 2>/dev/null || { ok=0; why="$why rollback DB has no own restored filestore mount;"; }; grep -E 'odoo shell -d [^ ]+ ' "$T/shell_calls.log" | grep -v '_rb ' | grep -q fsdatarb_ && { ok=0; why="$why baseline wrongly uses rollback filestore;"; }; fi
  if [ -n "${NEUTMIN:-}" ]; then [ "$(grep -c 'update ir_cron' "$T/neut.log" 2>/dev/null)" -ge "$NEUTMIN" ] || { ok=0; why="$why neutralisation not re-applied before each start;"; }; fi
  [ $ok = 1 ] && { PASS=$((PASS+1)); echo "PASS  $name"; } || { FAILN=$((FAILN+1)); echo "FAIL  $name :$why"; }
  [ -n "${KEEP:-}" ] || rm -rf "$T"; }
r(){ run "$@"; unset ENVX SECRX KEEPRX NOLIVEMOUNT MOUNTRB OUTRX NOSTART NOBUNDLE BUNDLEPERM MOUNTFS NEUTMIN PRE NOLIVEWRITE CLEANED NOPASSCLAIM EXCL; }

predfull(){ cat <<'EOF'
# source: test-fixture-source-identity
P01|modules|synapsys=|^synapsys=20\.0\.2\.10\.0 installed$
P02|modules|synapsys_mesh=|^synapsys_mesh=20\.0\.0\.7\.0 installed$
P03|modules|synapsys_migration_load=|^synapsys_migration_load=.*0\.3\.0 installed$
P04|modules|synapsys_v19_reference=|^synapsys_v19_reference=.*0\.8\.0 installed$
P05|modules|synapsys_base=| uninstalled$
P06|modules|synapsys_platform=| uninstalled$
P07|images|odoo=|^odoo=odoo:20\.0-20261112$
P08|images|postgres=|^postgres=postgres:16$
EOF
}
OVX='export T0_PREDICATES_FILE="$T/pred.txt"'
# --- C02 multiline private keys
SECRX='KEYBODYLINE|BEGIN RSA PRIVATE|END RSA PRIVATE' KEEPRX='after-key-line' r v31_c02_multiline_pem_block_removed "leak3" 0 'GATE REDACTION=PASS' 'QUALIFICATION_EVIDENCE=PASS'
SECRX='KEYBODYTRUNC|BEGIN OPENSSH' r v31_c02_truncated_pem_removed_to_eof "leak4" 0 'GATE REDACTION=PASS'
SECRX='KEYBODYLINE|KEYBODYTRUNC|MIIEowIB|BEGIN RSA PRIVATE|BEGIN OPENSSH' r v31_c02_all_leak_kinds_together "leak,leak2,leak3,leak4" 0 'GATE REDACTION=PASS'
# --- C03 sidecar write failure
OUTRX='SIDECAR_WRITE_FAILED' r v31_c03_sidecar_write_failure_detected "sidecar_fail" 4 'GATE EVIDENCE_BUNDLE=SEALED'
# --- C04 mandatory unique P01-P08 with a source identity
PRE='{ echo "# source: x"; echo "P01|modules|synapsys=|^synapsys=20\.0\.2\.10\.0 installed\$"; } > "$T/pred.txt"' ENVX="$OVX" r v31_c04_incomplete_override_cannot_qualify "" 3 'GATE T0_QUALIFICATION=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
PRE='echo "# source: x" > "$T/pred.txt"' ENVX="$OVX" r v31_c04_empty_override_cannot_qualify "" 3 'GATE T0_QUALIFICATION=FAIL'
PRE='{ predfull; echo "P01|modules|synapsys=|^synapsys=20\.0\.2\.10\.0 installed\$"; } > "$T/pred.txt"' ENVX="$OVX" r v31_c04_duplicate_predicate_id_rejected "" 3 'GATE T0_QUALIFICATION=FAIL'
PRE='predfull | grep -v "^# source" > "$T/pred.txt"' ENVX="$OVX" r v31_c04_override_without_source_identity_rejected "" 3 'GATE T0_QUALIFICATION=FAIL'
PRE='predfull | sed "s/^P07|images|odoo=|.*/P07|images|odoo=|/" > "$T/pred.txt"' ENVX="$OVX" r v31_c04_empty_regex_rejected "" 3 'GATE T0_QUALIFICATION=FAIL'
PRE='predfull | sed "s/^P08|/P09|/" > "$T/pred.txt"' ENVX="$OVX" r v31_c04_unknown_id_and_missing_p08_rejected "" 3 'GATE T0_QUALIFICATION=FAIL'
PRE='predfull > "$T/pred.txt"' ENVX="$OVX" r v31_c04_complete_valid_override_qualifies "" 0 'GATE T0_QUALIFICATION=PASS' 'QUALIFICATION_EVIDENCE=PASS'
r v31_c04_p05_uninstallable_is_not_uninstalled "base_uninstallable" 3 'GATE T0_QUALIFICATION=FAIL'
r v31_c04_p08_postgres_prefix_not_exact "pg_tag" 3 'GATE T0_QUALIFICATION=FAIL'
# --- C05 isolated restored addons baseline; live tree preserved
NOLIVEMOUNT=1 NOLIVEWRITE=1 r v31_c05_live_addons_never_mounted_restored_copy_used "" 0 'QUALIFICATION_EVIDENCE=PASS'
r v31_c05_live_addons_changed_during_run_detected "touch_live" 3 'GATE ISOLATION=FAIL' 'QUALIFICATION_EVIDENCE=FAIL'
NOSTART=1 r v31_c05_restored_addons_copy_differs_from_live "addons_restore_differs" 3 'GATE BACKUP_ADDONS=FAIL'
# --- C06 rollback has its own restored filestore and positive attachment evidence
MOUNTRB=1 r v31_c06_rollback_db_gets_own_restored_filestore "" 0 'GATE ROLLBACK=PASS' 'GATE ROLLBACK_FUNCTIONAL=PASS'
r v31_c06_rollback_filestore_restore_differs "rb_fs_tamper" 3 'GATE ROLLBACK=FAIL' 'GATE ROLLBACK_FUNCTIONAL=FAIL'
r v31_c06_rollback_zero_attachments_sampled_fails "rb_fs_none" 3 'GATE ROLLBACK_FUNCTIONAL=FAIL'
r v31_c06_rollback_bad_attachment_fails "rb_fs_bad" 3 'GATE ROLLBACK_FUNCTIONAL=FAIL'
r v31_c06_rollback_total_differs_from_baseline "rb_fs_total" 3 'GATE ROLLBACK_FUNCTIONAL=FAIL'
r v31_c06_rollback_probe_without_attachment_line_fails "rb_fs_absent" 3 'GATE ROLLBACK_FUNCTIONAL=FAIL'
echo "SUMMARY(v3.1 new): pass=$PASS fail=$FAILN"; [ $FAILN = 0 ]
