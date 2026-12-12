#!/usr/bin/env bash
# READ-ONLY survey for D007 on VPS1536619. Writes nothing except stdout JSON. No secrets read or printed.
# Gathers the observable Stage A / B / C bindings so check_binding.py can be satisfied with real values.
set -u
PROJ="${1:-chg127-t265-iso-20261212}"
j() { python3 -I -c 'import json,sys;print(json.dumps(sys.argv[1]))' "$1"; }
sha() { [ -r "$1" ] && sha256sum "$1" | cut -d' ' -f1 || echo "UNREADABLE"; }
echo '{'
echo "\"at_utc\": $(j "$(date -u +%FT%TZ)"),"
echo "\"hostname\": $(j "$(hostname)"),"
echo "\"gate_path_stat\": $(j "$(stat -c '%U:%G %a %s bytes %y' /usr/local/sbin/d007-gate 2>&1)"),"
echo "\"gate_sha256\": $(j "$(sha /usr/local/sbin/d007-gate)"),"
echo "\"d007exec_id\": $(j "$(id d007exec 2>&1)"),"
echo "\"project_name_in_use_count\": $(docker compose ls -a --format json 2>/dev/null | grep -c "\"Name\":\"$PROJ\"" || true),"
echo "\"existing_compose_projects\": $(j "$(docker compose ls -a 2>&1 | head -20)"),"
echo "\"containers_running\": $(j "$(docker ps --format '{{.Names}} {{.Image}}' 2>&1 | head -40)"),"
echo "\"image_digests\": $(j "$(docker images --digests --format '{{.Repository}}:{{.Tag}} {{.Digest}} {{.ID}}' 2>&1 | head -40)"),"
echo "\"mem_swap\": $(j "$(free -b 2>&1)"),"
echo "\"vmstat_swap_in_out_5s\": $(j "$(vmstat 1 5 2>&1 | tail -3)"),"
echo "\"loadavg\": $(j "$(cat /proc/loadavg)"),"
echo "\"disk_root\": $(j "$(df -B1 / 2>&1 | tail -1)"),"
echo "\"docker_volumes_count\": $(j "$(docker volume ls -q 2>/dev/null | wc -l)"),"
echo "\"docker_networks\": $(j "$(docker network ls --format '{{.Name}} {{.Driver}}' 2>&1)"),"
echo "\"listening_ports\": $(j "$(ss -ltnH 2>&1 | awk '{print $4}' | sort -u | head -40)"),"
if [ -n "${PROD_HEALTH_URL:-}" ]; then
  LAT=""; for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    LAT="$LAT $(curl -s -o /dev/null -m 5 -w '%{time_total}' "$PROD_HEALTH_URL")"; done
  echo "\"prod_health_get_latency_s_x20\": $(j "$LAT"),"
else
  echo "\"prod_health_get_latency_s_x20\": \"SKIPPED: set PROD_HEALTH_URL to an existing read-only health URL to baseline production latency\","
fi
echo "\"note\": \"read-only; values to be copied into release_binding.json by D007 with state OBSERVED\""
echo '}'
