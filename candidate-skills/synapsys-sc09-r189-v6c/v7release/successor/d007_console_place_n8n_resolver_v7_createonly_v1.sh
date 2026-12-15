#!/bin/bash
# CANDIDATE: root custodian, only after exact independent review and scoped release.
# Arguments: exact payload file, signed manifest, detached signature.
set -euo pipefail
umask 077
L=/usr/local/libexec/d007; M=/etc/d007/manifests
NAME=ss_release_n8n_mcp_resolver_20261215_v7.sh; REL=R189-N8N-RESOLVER-20261215-V7
PIN=8c3737bd5ae6adcd9c3c2c22f7e181857d61c658f206b427910b87c6f46574e3
refuse(){ echo "ABORT: $*" >&2; exit 1; }
hash(){ sha256sum -- "$1" | cut -d' ' -f1; }
safe(){ local m; [ -f "$1" ] && [ ! -L "$1" ] && [ "$(stat -c '%U:%h' -- "$1")" = root:1 ] || return 1; m=$(stat -c %a -- "$1") || return 1; [ $((8#$m & 8#022)) -eq 0 ]; }
sdir(){ local m; [ -d "$1" ] && [ ! -L "$1" ] && [ "$(stat -c %U -- "$1")" = root ] || return 1; m=$(stat -c %a -- "$1") || return 1; [ $((8#$m & 8#022)) -eq 0 ]; }
[ "$(id -u)" = 0 ] && [ "$#" = 3 ] || refuse "root and three explicit files required"
for p in /usr/local/libexec "$L" /etc/d007 "$M"; do sdir "$p" || refuse "unsafe destination directory"; done
for p in "$1" "$2" "$3" /etc/d007/allowed_signers; do safe "$p" || refuse "unsafe input"; done
exec 9>/var/lock/ss-n8n-mcp-resolver-release.lock
flock -n 9 || refuse "release lock busy"
for p in "$L/$NAME" "$M/$REL.manifest" "$M/$REL.manifest.sig" "/root/RUN_LOCK_D007_$REL" "/root/RUN_LOCK_D007_$REL"_done; do
  [ ! -e "$p" ] && [ ! -L "$p" ] || refuse "existing destination or run lock; reconcile rather than overwrite"
done
TL=$(mktemp -d "$L/.stage.XXXXXXXX")
TM=$(mktemp -d "$M/.stage.XXXXXXXX")
trap 'rm -rf -- "$TL" "$TM"' EXIT
install -m 0555 -- "$1" "$TL/payload"
install -m 0644 -- "$2" "$TM/manifest"
install -m 0644 -- "$3" "$TM/signature"
MF="$TM/manifest"
field(){ awk -v k="$1" 'index($0,k"=")==1 {n++; v=substr($0,length(k)+2)} END{if(n!=1)exit 1;print v}' "$MF"; }
[ "$(hash "$TL/payload")" = "$PIN" ] || refuse "payload hash mismatch"
ssh-keygen -Y verify -f /etc/d007/allowed_signers -I phil-steward -n d007-release -s "$TM/signature" < "$MF" >/dev/null 2>&1 || refuse "manifest signature invalid"
[ "$(field script_sha256)" = "$PIN" ] && [ "$(field release_id)" = "$REL" ] && [ "$(field script)" = "$NAME" ] && [ "$(field placer_sha256)" = "$(hash "$0")" ] && [ "$(field target_host)" = "$(hostname -f)" ] || refuse "manifest binding mismatch"
utc(){ local a; a=$(date -u -d "$1" +%s 2>/dev/null) || return 1; [ "$(date -u -d "@$a" +%FT%TZ)" = "$1" ] || return 1; printf '%s\n' "$a"; }
I=$(utc "$(field issued_utc)") || refuse "issued date malformed"
E=$(utc "$(field expires_utc)") || refuse "expiry date malformed"
N=$(date -u +%s)
[ "$I" -le "$N" ] && [ "$N" -lt "$E" ] && [ $((E-I)) -le 7200 ] || refuse "invalid release window"
safe /docker/mcp-src/deploy/mcp-vps/.chg-2027-138-resolver-read.env || refuse "resolver environment unavailable"
# Atomic per-file create-only; manifest published last. Partial placement is a HOLD,
# never an automatic overwrite or rerun. No release execution here.
ln -T -- "$TL/payload" "$L/$NAME" || refuse "payload placement collision"
ln -T -- "$TM/signature" "$M/$REL.manifest.sig" || refuse "signature placement collision"
ln -T -- "$TM/manifest" "$M/$REL.manifest" || refuse "manifest placement collision"
[ "$(hash "$L/$NAME")" = "$PIN" ] && [ "$(hash "$M/$REL.manifest")" = "$(hash "$MF")" ] && [ "$(hash "$M/$REL.manifest.sig")" = "$(hash "$TM/signature")" ] || refuse "placement readback mismatch"
echo "READY: placed exact files, not executed."
