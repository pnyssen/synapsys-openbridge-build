#!/bin/bash
# Run in the VPS root console AFTER uploading: ss_release_n8n_mcp_resolver_20261214_v5.sh, R189-N8N-RESOLVER-20261214-V5.manifest and .manifest.sig.
# Places them where d007-run expects, verifies, and prints READY. Does NOT run the release.
set -u
L=/usr/local/libexec/d007; M=/etc/d007/manifests
NAME=ss_release_n8n_mcp_resolver_20261214_v5.sh; REL=R189-N8N-RESOLVER-20261214-V5
PIN=31197ba766093508d47df8dcf6854d509e0278abc6c65007c45b2cdf5409291a
find_up(){ find "$PWD" /root /tmp /home -maxdepth 3 -name "$1" -type f 2>/dev/null | head -1; }
S=$(find_up "$NAME"); MF=$(find_up "$REL.manifest"); SG=$(find_up "$REL.manifest.sig")
echo "found: script=$S manifest=$MF sig=$SG"
[ -n "$S" ] && [ -n "$MF" ] && [ -n "$SG" ] || { echo "ABORT: upload all three files first"; exit 1; }
[ "$(sha256sum "$S" | cut -d' ' -f1)" = "$PIN" ] || { echo "ABORT: script hash is not the pinned $PIN"; exit 1; }
grep -q "^script_sha256=$PIN\$" "$MF" && grep -q "^release_id=$REL\$" "$MF" && grep -q "^script=$NAME\$" "$MF" || { echo "ABORT: manifest does not bind this script"; exit 1; }
ssh-keygen -Y verify -f /etc/d007/allowed_signers -I phil-steward -n d007-release -s "$SG" < "$MF" >/dev/null 2>&1 || { echo "ABORT: manifest signature invalid"; exit 1; }
ls -d /root/RUN_LOCK_D007_${REL}* 2>/dev/null && { echo "ABORT: lock exists"; exit 1; }
[ -f /docker/mcp-src/deploy/mcp-vps/.chg-2027-138-resolver-read.env ] || { echo "ABORT: resolver env file missing"; exit 1; }
install -o root -g root -m 0555 "$S" "$L/$NAME" && install -o root -g root -m 0644 "$MF" "$M/$REL.manifest" && install -o root -g root -m 0644 "$SG" "$M/$REL.manifest.sig" || { echo "ABORT: install failed"; exit 1; }
echo "== placed"; sha256sum "$L/$NAME" "$M/$REL.manifest" "$M/$REL.manifest.sig"; stat -c '%U %a %n' "$L/$NAME" "$M/$REL".*
grep -E "^(issued|expires)_utc=" "$M/$REL.manifest"
echo "READY: now run the Mac run script. Not yet executed."
