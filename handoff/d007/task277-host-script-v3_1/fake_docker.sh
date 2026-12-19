#!/usr/bin/env bash
# Fake docker for regression of task277_host_intervention_v2.sh. State in $FT. Failure injection via $FAKE_FAIL (comma list).
FT="${FT:?}"; ODOO=odoo20-odoo-1; PGL=postgres-1; echo "$*" >> "$FT/calls.log"
has(){ case ",$FAKE_FAIL," in *",$1,"*) return 0;; esac; return 1; }
MODS_PRE=$'synapsys=20.0.2.10.0 installed\nsynapsys_mesh=20.0.0.7.0 installed'
MODS_POST=$'synapsys=20.0.2.11.7 installed\nsynapsys_mesh=20.0.0.7.0 installed'
case "$1" in
 ps) printf '%s odoo:20.0-20261112 Up\n%s postgres:16 Up\n' $ODOO $PGL;;
 inspect)
  shift; case "$*" in
   *"range .Config.Env"*|*"Config.Cmd"*) echo "FORBIDDEN: $*" >> "$FT/forbidden.log"; echo "PASSWORD=livepw";;
   *"Config.Image"*) case "$*" in *$PGL*) has pg_tag && echo postgres:16.4 || echo postgres:16;; *) echo odoo:20.0-20261112;; esac;;
   *"NetworkSettings.Networks"*) echo "prodnet ";;
   *"json .Mounts"*)
      case "$*" in *image=*) has t0_collect && exit 1;; esac
      if has nofs; then echo "[{\"Type\":\"bind\",\"Source\":\"$FT/addons\",\"Destination\":\"/mnt/extra-addons\"}] image=x started=y"
      else echo "[{\"Type\":\"bind\",\"Source\":\"$FT/addons\",\"Destination\":\"/mnt/extra-addons\"},{\"Type\":\"volume\",\"Name\":\"odoo-data\",\"Source\":\"/var/lib/docker/volumes/odoo-data/_data\",\"Destination\":\"/var/lib/odoo\"}] image=x started=y"; fi | sed 's/ image=x started=y//' ;;
   *"index .Config.Labels"*) if has label_mismatch; then echo other; else cat "$FT/run_label" 2>/dev/null; fi;;
   *"index .Labels"*) cat "$FT/run_label" 2>/dev/null;;
   *) # plain existence / --format mounts for collector
      case "$*" in *t277pg*) if has spg_exists || [ -f "$FT/spg_created" ]; then exit 0; else exit 1; fi;; *) exit 0;; esac;;
  esac;;
 network) shift; case "$1" in
   create) shift; for a in "$@"; do case "$a" in t277.run=*) echo "${a#t277.run=}" > "$FT/run_label";; esac; done; echo net > "$FT/net_created"; echo id;;
   inspect) case "$*" in *index*) cat "$FT/run_label";; *) [ -f "$FT/net_created" ] && exit 0 || exit 1;; esac;;
   rm) echo "$2" >> "$FT/rm.log";; esac;;
 rm) echo "$*" >> "$FT/rm.log";;
 exec)
  shift; [ "$1" = "-i" ] && shift; CT="$1"; shift
  case "$CT" in
   $PGL) case "$1" in
       printenv) echo odoo;;
       pg_dump) has dump_fail && exit 1; echo "PGDMP-live-dump-bytes";;
       psql) args="$*"
          if echo "$args" | grep -qiE 'create |drop |alter |update |insert |delete |truncate'; then echo "MUTATION on live: $args" >> "$FT/forbidden.log"; fi
          case "$args" in
            *"name in ('synapsys'"*) has t0_empty && exit 0; printf '%s\n' "$MODS_PRE"
                if has t0_mismatch; then echo "synapsys_v19_reference=20.0.0.7.0 installed"; elif has t0_missing; then :; else echo "synapsys_v19_reference=20.0.0.8.0 installed"; fi
                echo "synapsys_migration_load=20.0.0.3.0 installed"; if has base_uninstallable; then echo "synapsys_base=20.0.0.1.0 uninstallable"; else echo "synapsys_base=20.0.0.1.0 uninstalled"; fi; echo "synapsys_platform=20.0.0.1.0 uninstalled";;
            *"like 'synapsys%'"*) printf '%s\n' "$MODS_PRE";; *) echo "1";; esac;;
     esac;;
   t277pg*) case "$1" in
       pg_isready) exit 0;;
       pg_restore) cat > /dev/null; has restore && exit 1; touch "$FT/restored"; exit 0;;
       psql) args="$*"
          case "$args" in
            *"create database"*) exit 0;;
            *"like 'synapsys%'"*) case "$args" in
                *_rb*) if has rollback; then printf 'synapsys=20.0.2.9.9 installed\n'; else printf '%s\n' "$MODS_PRE"; fi;;
                *) if [ -f "$FT/upgraded" ] && ! has upgrade; then printf '%s\n' "$MODS_POST"; elif has restore_diff; then echo "synapsys=0 uninstalled"; else printf '%s\n' "$MODS_PRE"; fi;; esac;;
            *"update ir_cron"*) has neut_fail && exit 1; echo "$args" >> "$FT/neut.log"; exit 0;;
            *"to_regclass("*) tb=$(echo "$args" | sed -nE "s/.*to_regclass\('([a-z_]+)'\).*/\1/p")
                case "$tb" in ir_cron|ir_mail_server|mail_mail|fetchmail_server) echo t;; payment_provider) has pp_present && echo t || echo f;; *) echo f;; esac;;
            *"information_schema.columns"*) echo 1;;
            *"select count(*) from"*) tb=$(echo "$args" | sed -nE "s/.*select count\(\*\) from ([a-z_]+) .*/\1/p")
                if has neut_unverified; then echo ""; elif has neut_residual && [ "$tb" = ir_mail_server ]; then echo 1; elif has pp_residual && [ "$tb" = payment_provider ]; then echo 2; else echo 0; fi;;
            *"synapsys.mesh.evolve.event"*) [ -f "$FT/upgraded" ] && ! has upgrade && echo synapsys.mesh.evolve.event;;
            *) exit 0;; esac;;
     esac;;
  esac;;
 run)
  shift; args="$*"
  case "$args" in
   *"-d --name t277pg"*|*"--name t277pg"*) touch "$FT/spg_created"; echo cid;;
   *"--entrypoint python3"*) case "$args" in
        *SCRATCH_PG*) echo SCRATCH_PG_REACHABLE;;
        *1.1.1.1*) if has isolation; then echo "REACHED 1.1.1.1:443"; exit 1; else echo "BLOCKED 1.1.1.1:443"; fi;;
        *) echo "BLOCKED target";; esac;;
   *"--entrypoint sh"*|*"--entrypoint tar"*)
        case "$args" in *"--network none"*) ;; *) echo "FORBIDDEN fs access with network: $args" >> "$FT/forbidden.log";; esac
        ROOT="$FT/fsroot"
        case "$args" in
         *"wc -l"*) if has nofs_dir; then echo 0; else find "$ROOT/filestore/synapsys_v20" -type f | wc -l; fi;;
         *"xargs -0 sha256sum"*) ( cd "$ROOT/filestore/synapsys_v20" && find . -type f -print0 | sort -z | xargs -0 sha256sum );;
         *"-cf -"*) if has fs_corrupt; then t=$(mktemp -d); cp -a "$ROOT/filestore" "$t/"; echo tampered > "$t/filestore/synapsys_v20/ab/file1"; tar -C "$t" -cf - filestore/synapsys_v20; else tar -C "$ROOT" -cf - filestore/synapsys_v20; fi;;
        esac;;
   *" odoo shell "*)
        cat > /dev/null
        case "$args" in *"--network t277iso"*) ;; *) echo "FORBIDDEN odoo shell not on isolated network" >> "$FT/forbidden.log";; esac
        case "$args" in *"odoo-data"*|*"/var/lib/docker/volumes"*) echo "FORBIDDEN live filestore mounted into scratch odoo" >> "$FT/forbidden.log";; esac
        echo "$args" >> "$FT/shell_calls.log"
        has touch_live && echo changed >> "$FT/addons/base_x/m.py"
        db=$(echo "$args" | sed -nE 's/.*odoo shell -d ([^ ]+).*/\1/p')
        if has interrupt_shell; then q=$$; while [ "$q" -gt 1 ]; do q=$(ps -o ppid= -p "$q" | tr -d ' '); [ -n "$q" ] && tr '\0' ' ' < /proc/$q/cmdline 2>/dev/null | grep -F "bash" | grep -vq run_regression && tr '\0' ' ' < /proc/$q/cmdline | grep -qF "${FAKE_SCRIPT:-task277_host_intervention}" && { kill -TERM "$q"; break; }; done; sleep 2; exit 143; fi
        has shell_fail && { echo "2026 ERROR shell boom"; exit 1; }
        case "$db" in *_rb) has rb_shell_fail && { echo "boom"; exit 1; }; has rb_errors && echo "2026 ERROR x odoo.modules.loading: broken after rollback";; esac
        echo "2026 INFO odoo: shell started"
        VAR=A
        case "$db" in *_rb) has rb_func_differs && VAR=B;; *) [ -f "$FT/upgraded" ] && ! has upgrade && ! has probe_blind && VAR=B;; esac
        if [ $VAR = A ]; then echo "FUNC module synapsys 20.0.2.10.0 installed"; echo "FUNC module synapsys_mesh 20.0.0.7.0 installed"; echo "FUNC model_evolve False"
        else echo "FUNC module synapsys 20.0.2.11.7 installed"; echo "FUNC module synapsys_mesh 20.0.0.7.0 installed"; echo "FUNC model_evolve True"; fi
        echo "FUNC module synapsys_migration_load 20.0.0.3.0 installed"; echo "FUNC module synapsys_v19_reference 20.0.0.8.0 installed"
        echo "FUNC count users 4"; echo "FUNC count synapsys_models $([ $VAR = A ] && echo 30 || echo 31)"; echo "FUNC count synapsys_fields $([ $VAR = A ] && echo 400 || echo 420)"; echo "FUNC count attachments 2"
        if has fs_func_none; then FSL="FS_FUNC total=0 sampled=0 ok=0 bad=0 missing=0"
        elif has fs_func_bad; then FSL="FS_FUNC total=2 sampled=2 ok=1 bad=1 missing=0"
        elif has fs_func_missing; then FSL="FS_FUNC total=2 sampled=2 ok=1 bad=0 missing=1"
        else FSL="FS_FUNC total=2 sampled=2 ok=2 bad=0 missing=0"; fi
        case "$db" in *_rb) has rb_fs_none && FSL="FS_FUNC total=2 sampled=0 ok=0 bad=0 missing=0"; has rb_fs_bad && FSL="FS_FUNC total=2 sampled=2 ok=1 bad=1 missing=0"; has rb_fs_total && FSL="FS_FUNC total=3 sampled=2 ok=2 bad=0 missing=0"; has rb_fs_absent && FSL="";; esac
        [ -n "$FSL" ] && echo "$FSL"
        echo "FUNC_DONE";;
   *" odoo -d "*) 
        case "$args" in *"odoo-data"*|*"/var/lib/docker/volumes"*) echo "FORBIDDEN live filestore mounted into scratch odoo" >> "$FT/forbidden.log";; esac
        ov=$(echo "$args" | sed -nE 's/.*--env-file [^ ]+ -v ([^: ]+):.*/\1/p'); [ -d "$ov/synapsys" ] || { echo "overlay missing" >&2; exit 9; }
        ef=$(echo "$args" | sed -nE 's/.*--env-file ([^ ]+).*/\1/p'); pw=$(grep PASSWORD "$ef" | cut -d= -f2)
        case "$args" in *"--network t277iso"*) ;; *) echo "FORBIDDEN odoo not on isolated network" >> "$FT/forbidden.log";; esac
        has leak2 && { echo "-----BEGIN RSA PRIVATE KEY-----MIIEowIBAAKCAQEAxyz"; echo "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.sigSIGsig"; echo "key AKIAABCDEFGHIJKLMNOP"; }
        has leak3 && { echo "start-log"; echo "-----BEGIN RSA PRIVATE KEY-----"; echo "KEYBODYLINE1abcdef"; echo "KEYBODYLINE2ghijkl"; echo "-----END RSA PRIVATE KEY-----"; echo "after-key-line"; }
        has leak4 && { echo "-----BEGIN OPENSSH PRIVATE KEY-----"; echo "KEYBODYTRUNC1abc"; echo "KEYBODYTRUNC2def"; }
        has leak && { echo "2026 INFO odoo: db_password = s3cretvalue"; echo "conn postgres://odoo:$pw@t277pg/db"; echo "using token: abcDEF123 and password=\"quoted pw\" PASSWORD=$pw"; }
        if echo "$args" | grep -q -- '--test-enable'; then
          if has tests; then echo "2026 INFO odoo.tests.result: 2 failed, 0 error(s) of 130 tests when loading database 'x'"; exit 1; else echo "2026 INFO odoo.tests.result: 0 failed, 0 error(s) of 130 tests when loading database 'x'"; fi
        else
          if has upgrade; then echo "2026 ERROR x odoo.modules.loading: boom"; exit 1; fi; touch "$FT/upgraded"; echo "2026 INFO loaded"; fi;;
  esac;;
 *) echo "unhandled: $*" >> "$FT/forbidden.log";;
esac
