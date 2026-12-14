#!/usr/bin/env python3
"""Anchored patches: Release189 V5 signer and rollback -> V6 candidates. Aborts unless each input hash is the pinned V5 hash and each anchor is unique.
usage: patch-v5-to-v6.py <signer_v5.sh> <rollback_v5.sh> <outdir>"""
import hashlib, os, sys
PIN = {'signer': '688e75d8ff8fae61b89d2b353994d7683731cd5a2af6b087dba420928f14104c', 'rollback': '2182763a8b64ec63ad6b92cbc0eecc03b5b2aea02207a6cff26d4f0e68c7a035'}

def once(s, a, b):
    if s.count(a) != 1: raise SystemExit('ANCHOR_NOT_UNIQUE: ' + a[:70])
    return s.replace(a, b)

VALIDUTC = '''validutc(){ printf '%s' "$1" | awk -F'[-T:Z]' 'NF>=6 { y=$1+0; m=$2+0; d=$3+0; H=$4+0; M=$5+0; S=$6+0; dim[1]=31; dim[2]=((y%4==0&&y%100!=0)||y%400==0)?29:28; dim[3]=31; dim[4]=30; dim[5]=31; dim[6]=30; dim[7]=31; dim[8]=31; dim[9]=30; dim[10]=31; dim[11]=30; dim[12]=31; if (y>=2000&&m>=1&&m<=12&&d>=1&&d<=dim[m]&&H<24&&M<60&&S<60) ok=1 } END{exit ok?0:1}'; }
'''
DISTINCT = '''SFP=$(ssh-keygen -lf "$K" 2>/dev/null | awk '{print $2}'); [ -n "$SFP" ] || refuse "cannot fingerprint the Steward signing key"
DKEYS=$(awk '$1=="d009-independent"{print $2" "$3}' "$AS" | sort -u); [ "$(printf '%s\\n' "$DKEYS" | grep -c .)" = 1 ] || refuse "allowed-signers must register exactly one key for d009-independent"
DFP=$(printf '%s\\n' "$DKEYS" | ssh-keygen -lf /dev/stdin 2>/dev/null | awk '{print $2}'); [ -n "$DFP" ] || refuse "cannot fingerprint the registered d009-independent key"
[ "$SFP" != "$DFP" ] || refuse "reviewer and Steward keys are identical: independent custody is not shown"
'''
ROLL_PRE = '''  local crec; crec=$(cut -d' ' -f1 "$BK/compose.sha256" 2>/dev/null)
  printf '%s' "$crec" | grep -qE '^[a-f0-9]{64}$' || { say "RB: compose hash record malformed; nothing copied"; return 1; }
  [ "$(shaf "$bcomp")" = "$crec" ] || { say "RB: backup compose does not match its recorded hash; nothing copied"; return 1; }
  [ -s "$BK/inventory_before.txt" ] && cmp_inventory "$BK/inventory_before.txt" "$BK/inventory_before.txt" SAME || { say "RB: prestate inventory missing, empty or invalid; nothing copied"; return 1; }
'''
def main():
    sg, rb, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
    for n, p in (('signer', sg), ('rollback', rb)):
        h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
        if h != PIN[n]: raise SystemExit('INPUT_NOT_PINNED_V5 %s %s' % (n, h))
    s = open(sg).read()
    s = once(s, 'refuse(){ echo "REFUSED: $1"; exit 2; }\n', 'refuse(){ echo "REFUSED: $1"; exit 2; }\n' + VALIDUTC)
    s = once(s, '[ "$NOW" \\< "$EXP" ] || refuse "verdict expired at $EXP"', 'validutc "$EXP" || refuse "verdict expiry is not a real UTC calendar time"\n[ "$NOW" \\< "$EXP" ] || refuse "verdict expired at $EXP"')
    s = once(s, '[ -f "$K" ] || refuse "signing key not found at $K"\n', '[ -f "$K" ] || refuse "signing key not found at $K"\n' + DISTINCT)
    s = s.replace('release_n8n_mcp_resolver_20261214_v5.sh', 'release_n8n_mcp_resolver_20261214_v5.sh')   # release script pin is unchanged: only the signer is corrected
    s = once(s, '# v5: D009 clearance', '# v6 (candidate): strict real-calendar expiry; reviewer and Steward key fingerprints must differ and exactly one d009-independent key must be registered.\n# v5: D009 clearance')
    open(os.path.join(out, 'phil_mac_sign_n8n_resolver_release_v6_CANDIDATE.sh'), 'w').write(s)
    r = open(rb).read()
    r = once(r, '  cp -p "$bsrc" "$SRC" || {', ROLL_PRE + '  cp -p "$bsrc" "$SRC" || {')
    r = once(r, 'if mode == "SAME": sys.exit(0 if (sorted(as_) == sorted(bl) and ap == bp) else 1)',
             'if mode == "SAME" and (not bl or not bp or not as_ or not ap): sys.exit(1)\nif mode == "SAME": sys.exit(0 if (sorted(as_) == sorted(bl) and ap == bp) else 1)')
    r = once(r, '# D007 ROLLBACK v5 for', '# v6 (candidate): validates backup compose hash record and a non-empty prestate inventory BEFORE any copy; empty inventories never compare equal.\n# D007 ROLLBACK v5 for')
    open(os.path.join(out, 'ss_rollback_n8n_mcp_resolver_20261214_v6_CANDIDATE.sh'), 'w').write(r)
main()
