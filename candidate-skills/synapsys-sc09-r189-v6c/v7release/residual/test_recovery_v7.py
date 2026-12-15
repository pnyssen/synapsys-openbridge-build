import pathlib, hashlib, subprocess, tempfile, os, sys, re, shutil, datetime
real = pathlib.Path(sys.argv[1]).read_text(); RECSIGNER = sys.argv[2]
_i = real.index('exec 9>/var/lock'); head_real, rest_real = real[:_i], real[_i:]
def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
pre = '''
exec 9>/var/lock/ss-n8n-mcp-resolver-release.lock || { say "ABORT cannot open shared lock"; exit 1; }
flock -n 9 || { say "ABORT lock"; exit 1; }
BK="${1:-}"
case "$BK" in "$BKROOT"/chg-2027-138-resolver-*) ;; *) say "ABORT backup dir must be named and under $BKROOT"; exit 1;; esac
[ -d "$BK" ] && [ ! -L "$BK" ] || { say "ABORT backup dir missing or a symlink"; exit 1; }
[ "$(cat "$BK/release.id" 2>/dev/null)" = "R189-N8N-RESOLVER-20261215-V7" ] || { say "ABORT backup is not from this release"; exit 1; }
'''
model = '''
sleep(){ :; }
hostname(){ echo fixture.host; }
inv(){ if [ "${fault:-}" = inventory ]; then echo mismatch; else cat "$BK/inventory_before.txt"; fi; }
dc(){ if [ "${2:-}" = --images ]; then echo mcp-vps-n8n-mcp; fi; [ "${fault:-}" != "$1" ]; }
docker(){ case "$1" in image) echo "$TRUSTED_PREIMAGE";; tag) [ "${fault:-}" != tag ];; ps) echo fixture;; inspect) if [ "${3:-}" = '{{.Image}}' ]; then echo "$TRUSTED_PREIMAGE"; else echo true; fi;; exec) if [ "${2:-}" != -w ]; then echo "$(cut -d' ' -f1 "$BK/.live")"; fi;; esac; }
NCP=0
cp(){ command cp "$@"; rc=$?; NCP=$((NCP+1)); if [ -n "${INTERRUPT_AFTER_COPY:-}" ] && [ "$NCP" = "$INTERRUPT_AFTER_COPY" ]; then exit 137; fi; return $rc; }
'''
results = []
def ck(n, ok): results.append((n, bool(ok)))
def ssh(*a, **k): return subprocess.run(['ssh-keygen', '-q', *a], capture_output=True, **k)
with tempfile.TemporaryDirectory() as R:
    R = pathlib.Path(R); os.chmod(R, 0o755)
    for d in ['etc/d007/manifests', 'docker/mcp-src/backups', 'docker/mcp-src/mcp-servers', 'docker/mcp-src/deploy/mcp-vps', 'usr/local/libexec/d007', 'lock']:
        (R / d).mkdir(parents=True, exist_ok=True)
    for d in ['etc', 'etc/d007', 'etc/d007/manifests', 'docker', 'docker/mcp-src', 'docker/mcp-src/backups', 'docker/mcp-src/deploy', 'docker/mcp-src/deploy/mcp-vps']: os.chmod(R / d, 0o755)
    os.chmod(R / 'docker/mcp-src/backups', 0o755)
    subst = {'/docker/mcp-src': str(R / 'docker/mcp-src'), '/etc/d007': str(R / 'etc/d007'), '/usr/local/libexec/d007': str(R / 'usr/local/libexec/d007'), '/var/lock': str(R / 'lock')}
    def fix(s):
        for k, v in subst.items(): s = s.replace(k, v)
        s = s.replace(' /docker ', ' ' + str(R / 'docker') + ' ')
        return s
    # live files and backup fixture
    contents = {'n8n_mcp.py': b'# prior source\n', 'docker-compose.yml': b'prior compose\n', 'env.before': b'prior env\n'}
    BKR = R / 'docker/mcp-src/backups'; bk = BKR / 'chg-2027-138-resolver-fx'
    SRC = R / 'docker/mcp-src/mcp-servers/n8n_mcp.py'; DEP = R / 'docker/mcp-src/deploy/mcp-vps'; COMPOSE = DEP / 'docker-compose.yml'; NEWENV = DEP / '.chg-2027-138-resolver-read.env'
    inv_before = b'PROFILES_ENV a\nPROFILE a enabled=1\n'
    PRE_IMG = 'sha256:' + 'd' * 64
    # keys
    ssh('-t', 'ed25519', '-N', '', '-f', str(R / 'steward'), '-C', 's'); ssh('-t', 'ed25519', '-N', '', '-f', str(R / 'foreign'), '-C', 'f')
    pub = (R / 'steward.pub').read_text().split()[:2]
    (R / 'etc/d007/allowed_signers').write_text('phil-steward namespaces="d007-release,d007-recovery" %s %s\n' % tuple(pub)); os.chmod(R / 'etc/d007/allowed_signers', 0o644)
    payload_file = R / 'usr/local/libexec/d007/ss_release_n8n_mcp_resolver_20261215_v7.sh'; payload_file.write_text('release payload stand-in\n'); os.chmod(payload_file, 0o755)
    # composed standalone script
    script = R / 'rollback.sh'
    script.write_text(fix(head_real) + model + fix(rest_real)); os.chmod(script, 0o755)
    ROLL_SHA = sha(script.read_bytes())
    # original manifest
    def write_orig():
        f = R / 'etc/d007/manifests/R189-N8N-RESOLVER-20261215-V7.manifest'
        body = ('release_id=R189-N8N-RESOLVER-20261215-V7\nscript=ss_release_n8n_mcp_resolver_20261215_v7.sh\nscript_sha256=%s\nd009_verdict_sha256=%s\nprestate_receipt_sha256=%s\nprestate_compose_sha256=%s\nprestate_image_id=%s\nprestate_env_sha256=%s\nprestate_inventory_sha256=%s\ntarget_host=fixture.host\nrollback_sha256=%s\n'
                % (sha(payload_file.read_bytes()), 'a' * 64, 'b' * 64, sha(contents['docker-compose.yml']), PRE_IMG, sha(contents['env.before']), sha(inv_before), ROLL_SHA))
        f.write_text(body); os.chmod(f, 0o644)
        sg = f.with_name(f.name + '.sig'); sg.unlink(missing_ok=True)
        subprocess.run(['ssh-keygen', '-q', '-Y', 'sign', '-f', str(R / 'steward'), '-n', 'd007-release', str(f)], check=True, capture_output=True); os.chmod(sg, 0o644)
        return sha(f.read_bytes())
    MSHA = write_orig()
    def reset_backup(extra=None):
        shutil.rmtree(bk, ignore_errors=True); bk.mkdir(mode=0o700); os.chmod(bk, 0o700)
        for n, v in {**contents, 'inventory_before.txt': inv_before, 'release.id': b'R189-N8N-RESOLVER-20261215-V7\n', 'manifest.sha256': (MSHA + '\n').encode(),
                     'image_tag.txt': (PRE_IMG + ' synthetic\n').encode(), 'compose.sha256': (sha(contents['docker-compose.yml']) + '  docker-compose.yml\n').encode()}.items():
            (bk / n).write_bytes(v); os.chmod(bk / n, 0o600)
        (bk / '.live').write_text(sha(contents['n8n_mcp.py']) + '\n')
        # LIVE_SHA_EXPECT is a constant inside the script: fix it to our fixture
    # patch LIVE_SHA_EXPECT constant in composed script to the fixture source hash
    s = script.read_text(); s = re.sub(r'^LIVE_SHA_EXPECT=[0-9a-f]{64}', 'LIVE_SHA_EXPECT=' + sha(contents['n8n_mcp.py']), s, flags=re.M); script.write_text(s)
    ROLL_SHA = sha(script.read_bytes()); MSHA = write_orig()
    def deploy_new():
        for p in (SRC, COMPOSE, NEWENV): p.write_bytes(b'new'); os.chmod(p, 0o644)
    def state(): return [SRC.read_bytes() == contents['n8n_mcp.py'], COMPOSE.read_bytes() == contents['docker-compose.yml'], NEWENV.read_bytes() == contents['env.before']]
    def now(): return datetime.datetime.now(datetime.timezone.utc)
    def iso(d): return d.strftime('%Y-%m-%dT%H:%M:%SZ')
    def write_rec(nonce='ab' * 16, issued=None, expires=None, ns='d007-recovery', key='steward', rollback=None, backup=None, orig=None, host='fixture.host', dup=False, name='R189-N8N-RESOLVER-20261215-V7-RECOVERY'):
        f = R / 'etc/d007/manifests' / (name + '.manifest'); sg = f.with_name(f.name + '.sig')
        issued = issued or now() - datetime.timedelta(minutes=1); expires = expires or now() + datetime.timedelta(minutes=30)
        body = 'recovery_id=R189-N8N-RESOLVER-20261215-V7-RECOVERY\nrelease_id=R189-N8N-RESOLVER-20261215-V7\nrollback_sha256=%s\nbackup_dir=%s\noriginal_manifest_sha256=%s\ntarget_host=%s\nnonce=%s\nissued_utc=%s\nexpires_utc=%s\n' % (
            rollback or ROLL_SHA, backup or str(bk), orig or MSHA, host, nonce, iso(issued) if not isinstance(issued, str) else issued, iso(expires) if not isinstance(expires, str) else expires)
        if dup: body += 'nonce=%s\n' % ('cd' * 16)
        f.unlink(missing_ok=True); sg.unlink(missing_ok=True)
        f.write_text(body); os.chmod(f, 0o644)
        subprocess.run(['ssh-keygen', '-q', '-Y', 'sign', '-f', str(R / key), '-n', ns, str(f)], check=True, capture_output=True); os.chmod(sg, 0o644)
        return f
    def run(extra_env=None, args=None):
        p = subprocess.run(['bash', str(script), *(args or [str(bk)])], env={**os.environ, 'fault': '', **(extra_env or {})}, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr
    def fresh(): reset_backup(); deploy_new(); (R / 'etc/d007/manifests/R189-N8N-RESOLVER-20261215-V7-RECOVERY.manifest').unlink(missing_ok=True); (R / 'etc/d007/manifests/R189-N8N-RESOLVER-20261215-V7-RECOVERY.manifest.sig').unlink(missing_ok=True)
    NEW = lambda: state() == [False, False, False]
    # 1 no recovery manifest
    fresh(); rc, out = run(); ck('no recovery manifest: refused, nothing written', rc == 1 and NEW())
    # 2 valid
    fresh(); write_rec(); rc, out = run(); ck('valid recovery: restored and verified rc0', rc == 0 and state() == [True, True, True] and 'ROLLED_BACK_VERIFIED' in out)
    ck('journal done recorded', any(p.name.endswith('.done') for p in bk.iterdir()))
    rc, out = run(); ck('reuse after completion refused', rc == 1 and 'already used' in out)
    # refusals
    cases = [
        ('expired', dict(issued=now() - datetime.timedelta(hours=2), expires=now() - datetime.timedelta(minutes=5))),
        ('not yet issued', dict(issued=now() + datetime.timedelta(minutes=10), expires=now() + datetime.timedelta(minutes=40))),
        ('lifetime over 2h', dict(issued=now() - datetime.timedelta(minutes=1), expires=now() + datetime.timedelta(hours=3))),
        ('malformed date', dict(expires='2026-02-30T10:00:00Z', issued='2026-02-01T10:00:00Z')),
        ('wrong namespace d007-release', dict(ns='d007-release')),
        ('foreign signing key', dict(key='foreign')),
        ('wrong rollback sha', dict(rollback='f' * 64)),
        ('wrong backup dir', dict(backup=str(BKR / 'chg-2027-138-resolver-other'))),
        ('wrong original manifest sha', dict(orig='e' * 64)),
        ('wrong target host', dict(host='other.host')),
        ('bad nonce', dict(nonce='zz')),
        ('duplicate nonce field', dict(dup=True)),
    ]
    for n, kw in cases:
        fresh(); write_rec(**kw); rc, out = run(); ck('refused: ' + n + ', nothing written', rc == 1 and NEW() and not any('recovery.' in p.name for p in bk.iterdir()))
    fresh(); f = write_rec(); f.write_text(f.read_text().replace('nonce=', 'nonce=0')); rc, out = run(); ck('refused: manifest tampered after signing', rc == 1 and NEW())
    fresh(); f = write_rec(); os.chmod(f, 0o666); rc, out = run(); ck('refused: world-writable manifest', rc == 1 and NEW())
    fresh(); f = write_rec(); t = R / 'x.manifest'; shutil.move(f, t); os.symlink(t, f); rc, out = run(); ck('refused: symlinked manifest', rc == 1 and NEW()); os.unlink(f)
    # interruption after each copy then resume
    for n in (1, 2, 3):
        fresh(); write_rec(); rc1, o1 = run({'INTERRUPT_AFTER_COPY': str(n)}); mid = state(); started = any(p.name.endswith('.started') for p in bk.iterdir()) and not any(p.name.endswith('.done') for p in bk.iterdir())
        rc2, o2 = run(); ck('interrupted after copy %d (rc %d, mid %s): journal started, not done' % (n, rc1, mid), rc1 == 137 and started)
        ck('resume after copy %d: RESUMING and converges to prestate' % n, rc2 == 0 and 'RESUMING_INTERRUPTED_RECOVERY' in o2 and state() == [True, True, True])
    # failure injections then resume
    for fault in ['config', 'tag', 'up', 'inventory']:
        fresh(); write_rec(); rc1, o1 = run({'fault': fault}); rc2, o2 = run()
        ck('fault %s: rc 30 and not claimed restored' % fault, rc1 == 30 and 'ROLLED_BACK_VERIFIED' not in o1)
        ck('fault %s: resume converges rc0' % fault, rc2 == 0 and state() == [True, True, True])
    # resume with a different signed manifest for the same nonce is refused
    fresh(); write_rec(); run({'INTERRUPT_AFTER_COPY': '1'}); write_rec(issued=now() - datetime.timedelta(minutes=2)); rc, out = run(); ck('interrupted journal vs different manifest refused', rc == 1 and 'different manifest' in out)
    # tampered backup: preflight refuses restore; rc 30; live files untouched
    fresh(); write_rec(); (bk / 'docker-compose.yml').write_bytes(b'tampered\n'); rc, out = run(); ck('tampered backup: restore refused, live files untouched', rc == 30 and NEW())
    # backup path outside root / symlink
    fresh(); write_rec(); rc, out = run(args=[str(R / 'elsewhere')]); ck('backup outside BKROOT refused', rc == 1)

    # the real Steward recovery signer script produces a manifest the real rollback accepts
    fresh()
    ob = str(R / 'out'); os.makedirs(ob, exist_ok=True)
    sgn = pathlib.Path(RECSIGNER).read_text().replace('/docker/mcp-src', str(R / 'docker/mcp-src')); sgn = re.sub(r'RB=[0-9a-f]{64}', 'RB=' + ROLL_SHA, sgn)
    sp = R / 'recsign.sh'; sp.write_text(sgn)
    p = subprocess.run(['bash', str(sp), str(bk), MSHA, 'fixture.host'], env={**os.environ, 'SIGN_KEY': str(R / 'steward'), 'RECOVERY_OUT': ob}, capture_output=True, text=True)
    ck('recovery signer script signs (rc0)', p.returncode == 0 and (R / 'out/R189-N8N-RESOLVER-20261215-V7-RECOVERY.manifest.sig').exists())
    for n in ('manifest', 'manifest.sig'): shutil.copy(R / 'out' / ('R189-N8N-RESOLVER-20261215-V7-RECOVERY.' + n), R / 'etc/d007/manifests' / ('R189-N8N-RESOLVER-20261215-V7-RECOVERY.' + n)); os.chmod(R / 'etc/d007/manifests' / ('R189-N8N-RESOLVER-20261215-V7-RECOVERY.' + n), 0o644)
    rc, out = run(); ck('rollback accepts the recovery signer output and restores', rc == 0 and state() == [True, True, True])
    p2 = subprocess.run(['bash', str(sp), str(bk), MSHA, 'fixture.host'], env={**os.environ, 'SIGN_KEY': str(R / 'steward'), 'RECOVERY_OUT': ob}, capture_output=True, text=True); ck('recovery signer refuses to overwrite an existing manifest', p2.returncode == 1)
    p3 = subprocess.run(['bash', str(sp), '/tmp/evil', MSHA, 'fixture.host'], env={**os.environ, 'SIGN_KEY': str(R / 'steward'), 'RECOVERY_OUT': str(R / 'out2')}, capture_output=True, text=True); ck('recovery signer refuses a non-backup path', p3.returncode == 1)
for n, ok in results: print(('PASS ' if ok else 'FAIL ') + n)
print('RESULT pass=%d fail=%d' % (sum(ok for _, ok in results), sum(not ok for _, ok in results)))
