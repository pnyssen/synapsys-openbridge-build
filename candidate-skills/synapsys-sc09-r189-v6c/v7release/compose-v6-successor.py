#!/usr/bin/env python3
"""Compose ONE exact Release189 successor (v6, 15 Dec) from pinned inputs. Anchored patches; aborts unless every input hash and every anchor is exact.
Inputs (all pinned, all in pinned/): D007 release v5, D007 signer expiry delta, D007 rollback prewrite guard, D007 place script v5,
and (from ../v5fix) this lane's V5 standalone rollback and the V6 signer additions. Outputs in <outdir>:
  ss_release_n8n_mcp_resolver_20261215_v6.sh      release incl. internal rollback with prewrite guard + hash-record/inventory prechecks
  ss_rollback_n8n_mcp_resolver_20261215_v6.sh     standalone rollback, same guard and prechecks
  phil_mac_sign_n8n_resolver_release_20261215_v6.sh  signer: D007 epoch/round-trip expiry + distinct-key / single-key checks, pinned to the new release hash
  d007_console_place_n8n_resolver_20261215_v6.sh  place script re-pinned to the new release
usage: compose-v6-successor.py <pinned_dir> <v5fix_dir> <outdir>"""
import hashlib, os, sys
PIN = {
 'ss_release_n8n_mcp_resolver_20261214_v5.sh': '31197ba766093508d47df8dcf6854d509e0278abc6c65007c45b2cdf5409291a',
 'PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_V5_EXPIRY_DELTA_v1.sh': '93c4ecf6d813e979d1c990e5209923b13d88e87248b20695b31d91bb24cfef90',
 'D007_R189_V5_ROLLBACK_PREWRITE_GUARD_20261215_v1.sh.txt': '75ab5fc4559b8c87b18d8fe34ac9e46f996211a9b0b548bc2cf6c64de17ec3e0',
 'd007_console_place_n8n_resolver_v5.sh': 'd2960b8fdfec8fc2be927da319193ff77d21cfb5647eb6073cf80a42545d2ae2',
}
PINR = '2182763a8b64ec63ad6b92cbc0eecc03b5b2aea02207a6cff26d4f0e68c7a035'   # lane's V5 standalone rollback original
OLD_REL, NEW_REL = 'R189-N8N-RESOLVER-20261214-V5', 'R189-N8N-RESOLVER-20261215-V6'
OLD_NAME, NEW_NAME = 'ss_release_n8n_mcp_resolver_20261214_v5.sh', 'ss_release_n8n_mcp_resolver_20261215_v6.sh'
OLD_PIN = PIN[OLD_NAME]

def once(s, a, b):
    if s.count(a) != 1: raise SystemExit('ANCHOR_NOT_UNIQUE (%d): %s' % (s.count(a), a[:80]))
    return s.replace(a, b)
def rd(p): return open(p, encoding='utf-8').read()

DISTINCT = '''SFP=$(ssh-keygen -lf "$K" 2>/dev/null | awk '{print $2}'); [ -n "$SFP" ] || refuse "cannot fingerprint the Steward signing key"
DKEYS=$(awk '$1=="d009-independent"{print $2" "$3}' "$AS" | sort -u); [ "$(printf '%s\\n' "$DKEYS" | grep -c .)" = 1 ] || refuse "allowed-signers must register exactly one key for d009-independent"
DFP=$(printf '%s\\n' "$DKEYS" | ssh-keygen -lf /dev/stdin 2>/dev/null | awk '{print $2}'); [ -n "$DFP" ] || refuse "cannot fingerprint the registered d009-independent key"
[ "$SFP" != "$DFP" ] || refuse "reviewer and Steward keys are identical: independent custody is not shown"
'''
# prewrite section placed at the top of restore_all: D007 guard first (trusted evidence), then hash-record and inventory prechecks, all BEFORE any copy
RESTORE_PRE = '''  rollback_preflight || { say "RB: prewrite guard refused (release id, backup custody, trusted compose hash or prestate image); nothing copied"; return 1; }
  local crec; crec=$(cut -d' ' -f1 "$BK/compose.sha256" 2>/dev/null)
  printf '%s' "$crec" | grep -qE '^[a-f0-9]{64}$' || { say "RB: compose hash record malformed; nothing copied"; return 1; }
  [ "$(shaf "$bcomp")" = "$crec" ] || { say "RB: backup compose does not match its recorded hash; nothing copied"; return 1; }
  [ -s "$BK/inventory_before.txt" ] && cmp_inventory "$BK/inventory_before.txt" "$BK/inventory_before.txt" SAME || { say "RB: prestate inventory missing, empty or invalid; nothing copied"; return 1; }
'''
SAME_FIX = ('if mode == "SAME": sys.exit(0 if (sorted(as_) == sorted(bl) and ap == bp) else 1)',
            'if mode == "SAME" and (not bl or not bp or not as_ or not ap): sys.exit(1)\nif mode == "SAME": sys.exit(0 if (sorted(as_) == sorted(bl) and ap == bp) else 1)')

def guard_text(g):
    return once(g, 'R189-N8N-RESOLVER-20261214-V5', NEW_REL)

def patch_restore(s, guard):
    s = once(s, '# Strict restore.', guard + '\n# Strict restore.')
    s = once(s, '  [ -f "$bcomp" ] && [ -f "$BK/compose.sha256" ] || { say "RB: backup compose or hash record missing"; return 1; }\n',
                '  [ -f "$bcomp" ] && [ -f "$BK/compose.sha256" ] || { say "RB: backup compose or hash record missing"; return 1; }\n' + RESTORE_PRE)
    return once(s, *SAME_FIX)

def main():
    pdir, vdir, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
    for n, h in PIN.items():
        a = hashlib.sha256(open(os.path.join(pdir, n), 'rb').read()).hexdigest()
        if a != h: raise SystemExit('INPUT_NOT_PINNED %s %s' % (n, a))
    rbp = os.path.join(vdir, 'PINNED_rollback_v5.sh')
    if hashlib.sha256(open(rbp, 'rb').read()).hexdigest() != PINR: raise SystemExit('INPUT_NOT_PINNED rollback v5')
    guard = guard_text(rd(os.path.join(pdir, 'D007_R189_V5_ROLLBACK_PREWRITE_GUARD_20261215_v1.sh.txt')))

    # 1. release
    r = rd(os.path.join(pdir, OLD_NAME))
    r = once(r, '# D007 RELEASE v5 (runs as root via d007-run).', '# D007 RELEASE v6 SUCCESSOR (15 Dec; composed by compose-v6-successor.py from pinned release v5 31197ba7...291a; not released, not reviewed). v6 = v5 + D007 rollback prewrite guard, compose-hash-record and non-empty prestate-inventory checks BEFORE any restore write; release id R189-N8N-RESOLVER-20261215-V6.\n# D007 RELEASE v5 (runs as root via d007-run).')
    r = once(r, 'APPLIED=0; BK=""; D=""; C=""\n', 'APPLIED=0; BK=""; D=""; C=""\nTRUSTED_COMPOSE_SHA=""; TRUSTED_PREIMAGE=""   # set from this run\'s own prestate evidence after the backup, never read back from the backup dir\n')
    r = once(r, 'echo "$IMG mcp-vps-n8n-mcp:ss-prev-$TS" > "$BK/image_tag.txt"\n', 'echo "$IMG mcp-vps-n8n-mcp:ss-prev-$TS" > "$BK/image_tag.txt"\nTRUSTED_COMPOSE_SHA=$COMPOSE_SHA; TRUSTED_PREIMAGE=$IMG\n')
    r = once(r, 'echo "R189-N8N-RESOLVER-20261214-V5" > "$BK/release.id"', 'echo "%s" > "$BK/release.id"' % NEW_REL)
    r = patch_restore(r, guard)
    # preflight must see the five release files: release.id is written after APPLIED=0 and before apply, so it exists by the time restore can run
    rel_sha = hashlib.sha256(r.encode()).hexdigest()
    open(os.path.join(out, NEW_NAME), 'w', encoding='utf-8', newline='').write(r)

    # 2. standalone rollback (this lane's V5 original + same patches; trusted evidence comes from the custodian's release log, never from the backup dir)
    b = rd(rbp)
    b = once(b, '# D007 ROLLBACK v5 for', '# v6 SUCCESSOR: prewrite guard + hash-record/inventory checks before any copy. Requires TRUSTED_COMPOSE_SHA (64 hex) and TRUSTED_PREIMAGE (sha256:64 hex) in the environment, copied by the custodian from the release run\'s "prestate:" log line and image id, NOT from the backup directory.\n# D007 ROLLBACK v5 for')
    b = once(b, 'TS=$(date -u +%Y%m%dT%H%M%SZ)\n', 'TS=$(date -u +%Y%m%dT%H%M%SZ)\nTRUSTED_COMPOSE_SHA="${TRUSTED_COMPOSE_SHA:-}"; TRUSTED_PREIMAGE="${TRUSTED_PREIMAGE:-}"\n')
    b = patch_restore(b, guard)
    open(os.path.join(out, 'ss_rollback_n8n_mcp_resolver_20261215_v6.sh'), 'w', encoding='utf-8', newline='').write(b)

    # 3. signer: D007 expiry delta + distinct/single key, re-pinned
    s = rd(os.path.join(pdir, 'PHIL_MAC_SIGN_N8N_RESOLVER_RELEASE_20261215_V5_EXPIRY_DELTA_v1.sh'))
    s = once(s, '# v5: D009 clearance', '# v6 successor: D007 epoch/round-trip expiry (manifest never outlives the verdict) + reviewer/Steward key fingerprints must differ + exactly one registered d009-independent key; pinned to release %s.\n# v5: D009 clearance' % NAME_SHORT(NEW_NAME))
    s = once(s, '[ -f "$K" ] || refuse "signing key not found at $K"\n', '[ -f "$K" ] || refuse "signing key not found at $K"\n' + DISTINCT)
    for a, b2 in ((OLD_NAME, NEW_NAME), (OLD_REL, NEW_REL), (OLD_PIN, rel_sha)): s = s.replace(a, b2)
    if OLD_PIN in s or OLD_REL in s: raise SystemExit('SIGNER_STALE_IDENT')
    open(os.path.join(out, 'phil_mac_sign_n8n_resolver_release_20261215_v6.sh'), 'w', encoding='utf-8', newline='').write(s)

    # 4. place script re-pinned
    p = rd(os.path.join(pdir, 'd007_console_place_n8n_resolver_v5.sh'))
    for a, b2 in ((OLD_NAME, NEW_NAME), (OLD_REL, NEW_REL), (OLD_PIN, rel_sha)): p = p.replace(a, b2)
    if OLD_PIN in p or OLD_REL in p: raise SystemExit('PLACE_STALE_IDENT')
    open(os.path.join(out, 'd007_console_place_n8n_resolver_20261215_v6.sh'), 'w', encoding='utf-8', newline='').write(p)
    print('release v6 sha256', rel_sha)
def NAME_SHORT(n): return n
main()
