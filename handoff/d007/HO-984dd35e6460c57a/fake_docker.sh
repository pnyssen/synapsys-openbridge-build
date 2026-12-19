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
   *"Config.Image"*) case "$*" in *$PGL*) echo postgres:16;; *) echo odoo:20.0-20261112;; esac;;
   *"NetworkSettings.Networks"*) echo "prodnet ";;
   *"json .Mounts"*)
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
          case "$args" in *"like 'synapsys%'"*) printf '%s\n' "$MODS_PRE";; *) echo "1";; esac;;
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
   *" odoo -d "*) 
        ov=$(echo "$args" | sed -nE 's/.*-v ([^: ]+):.*/\1/p'); [ -d "$ov/synapsys" ] || { echo "overlay missing" >&2; exit 9; }
        ef=$(echo "$args" | sed -nE 's/.*--env-file ([^ ]+).*/\1/p'); pw=$(grep PASSWORD "$ef" | cut -d= -f2)
        case "$args" in *"--network t277iso"*) ;; *) echo "FORBIDDEN odoo not on isolated network" >> "$FT/forbidden.log";; esac
        has leak && { echo "2026 INFO odoo: db_password = s3cretvalue"; echo "conn postgres://odoo:$pw@t277pg/db"; echo "using token: abcDEF123 and password=\"quoted pw\" PASSWORD=$pw"; }
        if echo "$args" | grep -q -- '--test-enable'; then
          if has tests; then echo "2026 INFO odoo.tests.result: 2 failed, 0 error(s) of 130 tests when loading database 'x'"; exit 1; else echo "2026 INFO odoo.tests.result: 0 failed, 0 error(s) of 130 tests when loading database 'x'"; fi
        else
          if has upgrade; then echo "2026 ERROR x odoo.modules.loading: boom"; exit 1; fi; touch "$FT/upgraded"; echo "2026 INFO loaded"; fi;;
  esac;;
 *) echo "unhandled: $*" >> "$FT/forbidden.log";;
esac
