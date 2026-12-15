import pathlib, hashlib, subprocess, tempfile, os, sys, re
raw = pathlib.Path(sys.argv[1]).read_bytes(); MODE = sys.argv[2] if len(sys.argv) > 2 else 'baseline'
def sha(x): return hashlib.sha256(x).hexdigest()
def section(b, s, e): return b.split(s, 1)[1].split(e, 1)[0]
start = b'rollback_preflight(){\n'; end = b'\n\nrestore_all(){'
guard = start + section(raw, start, end)
restore = b'restore_all(){' + section(raw, b'restore_all(){', b'\n}') + b'\n}'
if MODE == 'fixed':
    patch = pathlib.Path(sys.argv[3]).read_bytes()
    restore = patch
lines = raw.splitlines()
prelude = b'\n'.join([lines[22], lines[57], b'\n'.join(lines[35:50])])   # as in the independent harness: shaf, inv, cmp_inventory helpers
results = []
with tempfile.TemporaryDirectory() as t:
    root = pathlib.Path(t) / 'backups'; root.mkdir(mode=0o700); bk = root / 'chg-2027-138-resolver-fixture'; bk.mkdir(mode=0o700)
    contents = {'n8n_mcp.py': b'# synthetic prior source\n', 'docker-compose.yml': b'synthetic compose\n', 'env.before': b'synthetic env\n',
                'inventory_before.txt': b'PROFILES_ENV a\nPROFILE a enabled=1\n', 'release.id': b'R189-N8N-RESOLVER-20261215-V6\n', 'manifest.sha256': b'c' * 64 + b'\n', 'image_tag.txt': b'sha256:' + b'd' * 64 + b' synthetic\n'}
    contents['compose.sha256'] = sha(contents['docker-compose.yml']).encode() + b'  docker-compose.yml\n'
    def reset():
        for p in bk.iterdir(): p.unlink()
        for n, v in contents.items(): p = bk / n; p.write_bytes(v); p.chmod(0o600)
        bk.chmod(0o700)
    vars_ = {'BKROOT': str(root), 'BK': str(bk), 'LIVE_SHA_EXPECT': sha(contents['n8n_mcp.py']), 'TRUSTED_COMPOSE_SHA': sha(contents['docker-compose.yml']), 'TRUSTED_ENV_SHA': sha(contents['env.before']),
             'TRUSTED_INV_SHA': sha(contents['inventory_before.txt']), 'TRUSTED_MANIFEST_SHA': 'c' * 64, 'TRUSTED_PREIMAGE': 'sha256:' + 'd' * 64}
    model = b"""
sleep(){ :; }
load_prestate(){ true; }
say(){ :; }
inv(){ if [ "$fault" = inventory ]; then echo mismatch; else cat "$BK/inventory_before.txt"; fi; }
dc(){ if [ "$2" = --images ]; then echo mcp-vps-n8n-mcp; fi; [ "$fault" != "$1" ]; }
docker(){
case "$1" in
 image) echo "$TRUSTED_PREIMAGE";;
 tag) [ "$fault" != tag ];;
 ps) echo fixture;;
 inspect) if [ "$3" = '{{.Image}}' ]; then echo "$TRUSTED_PREIMAGE"; else echo true; fi;;
 exec) if [ "$2" != -w ]; then echo "$LIVE_SHA_EXPECT"; fi;;
esac
}
NCP=0
cp(){ if [ "$fault" = copy2 ] && [[ "$3" == */docker-compose.yml ]]; then return 1; fi; command cp "$@"; rc=$?; NCP=$((NCP+1)); if [ -n "${INTERRUPT_AFTER_COPY:-}" ] && [ "$NCP" = "$INTERRUPT_AFTER_COPY" ]; then exit 137; fi; return $rc; }
"""
    def runner(fault, extra_env=None):
        shell = prelude + b'\n' + guard + b'\n' + restore + model + b'\nrestore_all\n'
        paths = {k: str(root / k) for k in ['SRC', 'COMPOSE', 'NEWENV']}
        return subprocess.run(['bash', '-c', shell], env={**os.environ, **vars_, **paths, 'fault': fault, **(extra_env or {})}, capture_output=True), paths
    def state(paths): return [pathlib.Path(p).read_bytes() == contents[n] for p, n in zip(paths.values(), ['n8n_mcp.py', 'docker-compose.yml', 'env.before'])]
    for fault in ['none', 'copy2', 'config', 'tag', 'up', 'inventory']:
        reset(); paths = {k: str(root / k) for k in ['SRC', 'COMPOSE', 'NEWENV']}
        for p in paths.values(): pathlib.Path(p).write_bytes(b'new')
        q, _ = runner(fault)
        results.append(('single fault %s rc' % fault, q.returncode, state(paths)))
    # interrupt after each of the three copies, then restart with no fault: must converge to prestate with rc 0
    for n in (1, 2, 3):
        reset(); paths = {k: str(root / k) for k in ['SRC', 'COMPOSE', 'NEWENV']}
        for p in paths.values(): pathlib.Path(p).write_bytes(b'new')
        q1, _ = runner('none', {'INTERRUPT_AFTER_COPY': str(n)})
        mid = state(paths)
        q2, _ = runner('none')
        results.append(('interrupt after copy %d: first rc %d, mid %s, restart rc' % (n, q1.returncode, mid), q2.returncode, state(paths)))
    # fault then fix then restart (tag/up/inventory/config/copy2 all heal on re-run)
    for fault in ['copy2', 'config', 'tag', 'up', 'inventory']:
        reset(); paths = {k: str(root / k) for k in ['SRC', 'COMPOSE', 'NEWENV']}
        for p in paths.values(): pathlib.Path(p).write_bytes(b'new')
        q1, _ = runner(fault); q2, _ = runner('none')
        results.append(('fault %s then re-run clean' % fault, q2.returncode, state(paths)))
    # live file changed to unknown content (neither prestate nor patched): must still end with prestate and rc 0, never claim success without readback
    reset(); paths = {k: str(root / k) for k in ['SRC', 'COMPOSE', 'NEWENV']}
    for p in paths.values(): pathlib.Path(p).write_bytes(b'new')
    q, _ = runner('none'); results.append(('baseline restore rc', q.returncode, state(paths)))
    # tampered backup refused before any write
    reset(); (bk / 'docker-compose.yml').write_bytes(b'tampered\n')
    for p in paths.values(): pathlib.Path(p).write_bytes(b'new')
    q, _ = runner('none'); results.append(('tampered backup refused, nothing written', q.returncode, [pathlib.Path(p).read_bytes() == b'new' for p in paths.values()]))
for r in results: print(r)
