#!/usr/bin/env python3
"""Compose the exact Release189 successor v7 (15 Dec) from the five pinned v6 components + the pinned residual-closure candidates.
Aborts unless every input hash and every anchor is exact. usage: compose-v7-successor.py <v6_dir> <residual_dir> <outdir>
v6_dir holds the five filed v6 components (names as filed). residual_dir holds adapter_v2.py and recovery_tail.sh."""
import hashlib, os, re, sys
V6 = {
 'ss_release_n8n_mcp_resolver_20261215_v6.sh': '2f80d0f5cbb1a7e94343e007eae828521d075121d42648ec967c0ff0b0195a97',
 'ss_rollback_n8n_mcp_resolver_20261215_v6_selfbound_v1.sh': 'f63c17bdb8404b7ebfe4991cdeb9234bbe38d765963c9640e760c5c0d1c5fee4',
 'd007_console_place_n8n_resolver_v6_createonly_v1.sh': 'c920316e5273f79471a8e964d18b8a404e04c30a4448adf56bab31c26458fc0f',
 'phil_mac_run_n8n_resolver_release_v6.sh': 'f7c619c7d0b732f4a96b2291c2a774b9bac940750b9357e12660dd96e6cb6e7f',
 'PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_v6_bound_v2.sh': '083fb638af55e12a4b9ae6a56c524ead453ff5e6688c86d0678074bdd330e4b3',
}
RES = {'adapter_v1.py': '5c76da7b20f5cfdb287194370ee0739138c9b3eb94be7488d494a7da959659a2',
       'adapter_v2.py': 'bb1d61c1f2036377a5e0ccdc99d5b5e69b3c2b4b5d71fa61a65f22b7ec8f55dd',
       'recovery_tail.sh': '57b212d25592054d84dd472700d8718f13a63574ec0fd6c9a57fcfe6265ecd5b'}
def H(b): return hashlib.sha256(b).hexdigest()
def rd(p): return open(p, 'rb').read().decode('utf-8')
def wr(p, s):
    b = s.encode('utf-8'); open(p, 'wb').write(b); return H(b), len(b)
def once(s, a, b):
    if s.count(a) != 1: raise SystemExit('ANCHOR_NOT_UNIQUE (%d): %s' % (s.count(a), a[:90]))
    return s.replace(a, b)
def ver(s):  # identity bump: release id, names, variable names
    for a, b in (('20261215-V6', '20261215-V7'), ('20261215_v6', '20261215_v7'), ('RELEASE_V6', 'RELEASE_V7'), ('PAYLOAD_V6', 'PAYLOAD_V7'), ('MF_V6', 'MF_V7'), ('resolver_v6_createonly', 'resolver_v7_createonly')): s = s.replace(a, b)
    return s
RECSIGN = r'''#!/bin/bash
# Run on Phil's Mac ONLY when a verified restore is genuinely needed. Signs ONE short-lived, one-use RECOVERY manifest (namespace d007-recovery) that
# authorises exactly ROLLBACK_SHA (the v7 standalone rollback) for exactly one backup directory, one original release manifest and one host.
# Usage: bash PHIL_MAC_SIGN_N8N_RESOLVER_RECOVERY_20261215_v7.sh BACKUP_DIR ORIGINAL_MANIFEST_SHA256 TARGET_HOST
# This script does not decide that a recovery is needed and does not verify the host; the Steward/D007 custodian does. No key is created here.
set -eu
BD="${1:-}"; OM="${2:-}"; TH="${3:-}"; K="${SIGN_KEY:-$HOME/.ssh/synapsys_release_signing}"; OUTD="${RECOVERY_OUT:-$HOME/Downloads}"
RID=R189-N8N-RESOLVER-20261215-V7-RECOVERY; REL=R189-N8N-RESOLVER-20261215-V7; RB=@@ROLLBACK_SHA@@
refuse(){ echo "REFUSED: $*" >&2; exit 1; }
case "$BD" in /docker/mcp-src/backups/chg-2027-138-resolver-*) ;; *) refuse "backup dir must be an exact /docker/mcp-src/backups/chg-2027-138-resolver-* path";; esac
printf '%s' "$BD" | grep -qE '^[A-Za-z0-9_./-]+$' || refuse "backup dir has unsafe characters"
printf '%s' "$OM" | grep -qE '^[0-9a-f]{64}$' || refuse "original manifest sha256 must be 64 lowercase hex"
printf '%s' "$TH" | grep -qE '^[A-Za-z0-9.-]+$' || refuse "target host malformed"
[ -f "$K" ] && [ ! -L "$K" ] || refuse "signing key not found at $K"
[ -d "$OUTD" ] && [ ! -L "$OUTD" ] || refuse "output directory missing"
[ ! -e "$OUTD/$RID.manifest" ] && [ ! -e "$OUTD/$RID.manifest.sig" ] || refuse "a recovery manifest already exists in $OUTD; remove it deliberately"
NONCE=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n'); printf '%s' "$NONCE" | grep -qE '^[0-9a-f]{32}$' || refuse "nonce generation failed"
NOW=$(date -u +%s); fmt(){ date -u -d "@$1" +%FT%TZ 2>/dev/null || date -u -r "$1" +%FT%TZ; }
ISS=$(fmt "$NOW"); EXP=$(fmt $((NOW+7200)))
umask 077; M="$OUTD/$RID.manifest"
printf 'recovery_id=%s\nrelease_id=%s\nrollback_sha256=%s\nbackup_dir=%s\noriginal_manifest_sha256=%s\ntarget_host=%s\nnonce=%s\nissued_utc=%s\nexpires_utc=%s\n' "$RID" "$REL" "$RB" "$BD" "$OM" "$TH" "$NONCE" "$ISS" "$EXP" > "$M"
ssh-keygen -Y sign -f "$K" -n d007-recovery "$M" >/dev/null || { rm -f "$M" "$M.sig"; refuse "signing failed"; }
echo "Signed one-use recovery manifest (valid 2 hours) in $OUTD:"; shasum -a 256 "$M" "$M.sig" 2>/dev/null || sha256sum "$M" "$M.sig"; cat "$M"
echo "NEXT: transfer both files to /etc/d007/manifests/ on the host (root:root, mode 0644), then run the exact rollback script with the backup dir."
'''
def main():
    v6d, rd_, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
    for n, h in V6.items():
        if H(open(os.path.join(v6d, n), 'rb').read()) != h: raise SystemExit('INPUT_NOT_PINNED ' + n)
    for n, h in RES.items():
        if H(open(os.path.join(rd_, n), 'rb').read()) != h: raise SystemExit('INPUT_NOT_PINNED ' + n)
    A1, A2, TAIL = rd(os.path.join(rd_, 'adapter_v1.py')), rd(os.path.join(rd_, 'adapter_v2.py')), rd(os.path.join(rd_, 'recovery_tail.sh'))
    ids = {}
    # 1. release: adapter v2 + identity bump
    r = rd(os.path.join(v6d, 'ss_release_n8n_mcp_resolver_20261215_v6.sh'))
    r = once(r, A1, A2)
    r = once(r, 'ADAPTER_SHA_EXPECT=' + H(A1.encode()), 'ADAPTER_SHA_EXPECT=' + H(A2.encode()))
    r = once(r, '# D007 RELEASE v6 CANDIDATE (runs as root via d007-run).', '# D007 RELEASE v7 SUCCESSOR CANDIDATE (composed by compose-v7-successor.py from filed v6 2f80d0f5...5a97 + residual-closure adapter v2 bb1d61c1...55dd; not released, not reviewed, not independently cleared). Runs as root via d007-run.')
    if '5c76da7b' in r.replace('5c76da7b...59a2', ''): raise SystemExit('STALE_ADAPTER_HASH')
    r = ver(r); ids['release'] = wr(os.path.join(out, 'ss_release_n8n_mcp_resolver_20261215_v7.sh'), r)
    RH = ids['release'][0]
    # 2. standalone rollback: v6 selfbound head + interrupted-recovery tail replacing the fail-closed tail
    b = rd(os.path.join(v6d, 'ss_rollback_n8n_mcp_resolver_20261215_v6_selfbound_v1.sh'))
    i = b.index('load_prestate || { say "ROLLBACK_NOT_STARTED: original manifest invalid"; exit 1; }')
    b = b[:i-len('# Standalone recovery requires the exact signed component and a separately authorised recovery effect.\n# This candidate does not interpret the original deployment manifest as a recovery release.\n')]
    b = once(b, '# D007 ROLLBACK v6 CANDIDATE for', '# D007 ROLLBACK v7 SUCCESSOR CANDIDATE (v6 selfbound f63c17bd...fee4 + interrupted-recovery tail 57b212d2...cd5b). Standalone recovery needs a SEPARATE Steward-signed one-use recovery manifest (namespace d007-recovery). For')
    t = TAIL.replace('RELEASE_V6', 'RELEASE_V7').replace('20261215-V6', '20261215-V7')
    b = ver(b) + t
    ids['rollback'] = wr(os.path.join(out, 'ss_rollback_n8n_mcp_resolver_20261215_v7_recovery_v1.sh'), b)
    # 3. placer, run script: re-pinned to the v7 release
    p = rd(os.path.join(v6d, 'd007_console_place_n8n_resolver_v6_createonly_v1.sh'))
    p = once(p, 'PIN=2f80d0f5cbb1a7e94343e007eae828521d075121d42648ec967c0ff0b0195a97', 'PIN=' + RH); p = ver(p)
    ids['placer'] = wr(os.path.join(out, 'd007_console_place_n8n_resolver_v7_createonly_v1.sh'), p)
    u = rd(os.path.join(v6d, 'phil_mac_run_n8n_resolver_release_v6.sh'))
    u = once(u, '2f80d0f5cbb1a7e94343e007eae828521d075121d42648ec967c0ff0b0195a97', RH); u = ver(u)
    ids['run'] = wr(os.path.join(out, 'phil_mac_run_n8n_resolver_release_v7.sh'), u)
    # 4. release signer: re-pinned to the four v7 identities
    s = rd(os.path.join(v6d, 'PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_v6_bound_v2.sh'))
    s = once(s, 'PIN=2f80d0f5cbb1a7e94343e007eae828521d075121d42648ec967c0ff0b0195a97', 'PIN=' + RH)
    s = once(s, 'f63c17bdb8404b7ebfe4991cdeb9234bbe38d765963c9640e760c5c0d1c5fee4', ids['rollback'][0])
    s = once(s, 'c920316e5273f79471a8e964d18b8a404e04c30a4448adf56bab31c26458fc0f', ids['placer'][0])
    s = once(s, 'f7c619c7d0b732f4a96b2291c2a774b9bac940750b9357e12660dd96e6cb6e7f', ids['run'][0])
    s = ver(s); ids['signer'] = wr(os.path.join(out, 'PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_v7.sh'), s)
    ids['recsign'] = wr(os.path.join(out, 'PHIL_MAC_SIGN_N8N_RESOLVER_RECOVERY_20261215_v7.sh'), RECSIGN.replace('@@ROLLBACK_SHA@@', ids['rollback'][0]))
    for k, (h, n) in ids.items(): print('%-9s %6d %s' % (k, n, h))
main()
