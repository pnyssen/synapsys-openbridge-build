#!/bin/bash
# Behavioural test of the rollback guard ordering in a sandbox: paths rebased to a temp dir, docker stubbed to fail. We assert WHAT IS COPIED, not a full restore.
set -u; RB="$1"; T=$(mktemp -d); pass=0; fail=0
ck(){ if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "PASS $1"; else fail=$((fail+1)); echo "FAIL $1 got=$3 want=$2"; fi; }
mkdir -p $T/bin $T/lock; printf '#!/bin/sh\nexit 1\n' > $T/bin/docker; chmod +x $T/bin/docker
setup(){ rm -rf $T/docker; mkdir -p $T/docker/mcp-src/mcp-servers $T/docker/mcp-src/deploy/mcp-vps $T/docker/mcp-src/backups/chg-2027-138-resolver-X
B=$T/docker/mcp-src/backups/chg-2027-138-resolver-X; D=$T/docker/mcp-src/deploy/mcp-vps
echo old-src > $B/n8n_mcp.py; echo "backup-compose" > $B/docker-compose.yml; sha256sum $B/docker-compose.yml | cut -d' ' -f1 | sed 's/$/  docker-compose.yml/' > $B/compose.sha256
echo R189-N8N-RESOLVER-20261214-V5 > $B/release.id
printf 'PROFILES_ENV a,b\nPROFILE a enabled=1 header=H value_present=1 paths_env_ok=1 paths=p\nPROFILE b enabled=1 header=H value_present=1 paths_env_ok=1 paths=q\n' > $B/inventory_before.txt
echo LIVE-NEW > $T/docker/mcp-src/mcp-servers/n8n_mcp.py; echo LIVE-COMPOSE > $D/docker-compose.yml
SH=$(sha256sum $B/n8n_mcp.py | cut -d' ' -f1)
sed -e "s#/docker/mcp-src#$T/docker/mcp-src#g" -e "s#/var/lock/#$T/lock/#" -e "s#^LIVE_SHA_EXPECT=.*#LIVE_SHA_EXPECT=$SH#" -e 's/sleep 5/sleep 0/' "$RB" > $T/rb.sh; }
run(){ PATH=$T/bin:$PATH timeout 30 bash $T/rb.sh $B >/dev/null 2>&1; }
copied(){ [ "$(cat $T/docker/mcp-src/mcp-servers/n8n_mcp.py)" = old-src ] && echo COPIED || echo UNTOUCHED; }
setup; run; ck "valid backup: guards pass and restore proceeds (source copied; full restore not asserted, docker stubbed)" COPIED "$(copied)"
setup; echo corrupted > $B/docker-compose.yml; run; ck "corrupt backup compose: nothing copied" UNTOUCHED "$(copied)"; [ "$(cat $D/docker-compose.yml)" = LIVE-COMPOSE ] && ck "corrupt backup compose: live compose untouched" 1 1 || ck "corrupt backup compose: live compose untouched" 1 0
setup; echo notahash > $B/compose.sha256; run; ck "malformed compose hash record: nothing copied" UNTOUCHED "$(copied)"
setup; : > $B/inventory_before.txt; run; ck "empty prestate inventory: nothing copied" UNTOUCHED "$(copied)"
setup; printf 'PROFILES_ENV \n' > $B/inventory_before.txt; run; ck "inventory with no profiles: nothing copied" UNTOUCHED "$(copied)"
setup; printf 'PROFILES_ENV a,a\nPROFILE a enabled=1\n' > $B/inventory_before.txt; run; ck "duplicate profile inventory: nothing copied" UNTOUCHED "$(copied)"
setup; rm $B/inventory_before.txt; run; ck "missing prestate inventory: nothing copied" UNTOUCHED "$(copied)"
echo "pass $pass fail $fail"; rm -rf $T; [ $fail = 0 ]
