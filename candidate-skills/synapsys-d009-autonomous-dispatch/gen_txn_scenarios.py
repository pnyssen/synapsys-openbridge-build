"""Run shared transaction scenarios against the Python reference (d009_consume_strict) and write txn_scenarios.json with expected outcomes.
admission-txn.cjs must reproduce every expected outcome (test-admission-txn.cjs). One mechanism, two bindings."""
import json, os, sys, tempfile, shutil, datetime, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import d009_consume_strict as S

NOW = '2026-12-14T10:00:00'
def txt(cost, tag='a'): return 'status: ok\ncost_usd: %s\ntag: %s' % (cost, tag)
def A(cap, fid='F1', pk='p1'): return {'packet_sha256': pk, 'cost_cap': {'usd': cap}, 'funding_id': fid}
def L(h, tok, exp): return {'holder': h, 'token': tok, 'expires_utc': exp}
FUT, PAST = '2026-12-14T11:00:00', '2026-12-14T09:00:00'
FUND = {'approved_usd': '5', 'window_usd': '1.0'}

SC = []
def sc(name, ops): SC.append({'name': name, 'ops': ops})
sc('happy', [['commit', 'j1', A('0.4'), L('h', 't', FUT), txt('0.4'), 'r1.md', NOW]])
sc('replay_idempotent', [['commit', 'j1', A('0.4'), L('h', 't', FUT), txt('0.4'), 'r1.md', NOW]] * 2)
sc('replay_conflict', [['commit', 'j1', A('0.4'), L('h', 't', FUT), txt('0.4'), 'r1.md', NOW], ['commit', 'j1', A('0.4'), L('h', 't', FUT), txt('0.4', 'b'), 'r1.md', NOW]])
sc('foreign_return_before', [['preseed_return', 'r1.md', 'FOREIGN'], ['commit', 'j1', A('0.4'), L('h', 't', FUT), txt('0.4'), 'r1.md', NOW], ['reserve', 'j2', A('0.7')]])
sc('settle_divergence', [['preseed_settle', 'j1', '0.1', 'deadbeef'], ['commit', 'j1', A('0.4'), L('h', 't', FUT), txt('0.4'), 'r1.md', NOW]])
sc('claim_held', [['claim', 'j1', 'h1', 't1', FUT, NOW], ['claim', 'j1', 'h2', 't2', FUT, NOW], ['commit', 'j1', A('0.4'), L('h2', 't2', FUT), txt('0.4'), 'r1.md', NOW]])
sc('takeover', [['claim', 'j1', 'h1', 't1', PAST, NOW], ['claim', 'j1', 'h2', 't2', FUT, NOW], ['claim', 'j1', 'h1', 't1', PAST, NOW], ['claim', 'j1', 'h2', 't2', FUT, NOW]])
sc('aggregate', [['reserve', 'j1', A('0.4')], ['reserve', 'j2', A('0.4')], ['reserve', 'j3', A('0.4')], ['reserve', 'j1', A('0.4')], ['reserve', 'j1', A('0.3')], ['reserve', 'j4', A('0.2')], ['reserve', 'j5', A('0.0001')]])
sc('aggregate_other_window', [['reserve', 'j1', A('0.9')], ['reserve', 'j2', A('0.9', 'F2')]])
sc('settled_actual_frees', [['commit', 'j1', A('0.9'), L('h', 't', FUT), txt('0.2'), 'r1.md', NOW], ['reserve', 'j2', A('0.8')], ['reserve', 'j3', A('0.1')]])
sc('release_proven_zero', [['reserve', 'j1', A('0.9')], ['release', 'j1', NOW, PAST, 0], ['reserve', 'j2', A('0.9')]])
sc('release_unknown_keeps', [['reserve', 'j1', A('0.9')], ['release', 'j1', NOW, PAST, None], ['release', 'j1', NOW, PAST, 2], ['reserve', 'j2', A('0.9')]])
sc('release_lease_live', [['reserve', 'j1', A('0.9')], ['release', 'j1', NOW, FUT, 0], ['reserve', 'j2', A('0.9')]])
sc('commit_cap_refused', [['reserve', 'j1', A('0.9')], ['commit', 'j2', A('0.4'), L('h', 't', FUT), txt('0.4'), 'r2.md', NOW]])

def snap(store):
    out = {}
    for d in ('CONSUMED', 'SETTLE', 'RETURNS', 'QUARANTINE'):
        p = os.path.join(store, d)
        out[d] = {f: hashlib.sha256(open(os.path.join(p, f), 'rb').read()).hexdigest()[:12] for f in sorted(os.listdir(p)) if '.tmp.' not in f} if os.path.isdir(p) else {}
    return out

def run(s):
    st = tempfile.mkdtemp(); os.makedirs(os.path.join(st, 'CLAIMS')); steps = []
    ck = lambda j: S._key('job', j)
    try:
        for op in s['ops']:
            k = op[0]
            if k == 'commit':
                _, j, a, lease, text, name, now = op
                a = dict(a, cost_cap=a['cost_cap']); r = {'position': 'p', 'signature': 's', 'independence': 'i'}
                x = S._commit(st, a, ck(j), lease, r, text, b'', name, datetime.datetime.fromisoformat(now), FUND)
                steps.append([x['grade']] + x['reasons'])
            elif k == 'reserve': steps.append(S.reserve(st, op[2], ck(op[1]), FUND))
            elif k == 'claim':
                g = S._claim(st, ck(op[1]), {'holder': op[2], 'token': op[3], 'expires_utc': op[4]}, datetime.datetime.fromisoformat(op[5])); steps.append(g)
            elif k == 'release':
                steps.append(S.release_unused(st, ck(op[1]), datetime.datetime.fromisoformat(op[2]), op[3], (lambda c, n=op[4]: n) if op[4] is not None else None))
            elif k == 'preseed_return':
                os.makedirs(os.path.join(st, 'RETURNS'), exist_ok=True); open(os.path.join(st, 'RETURNS', op[1]), 'wb').write(op[2].encode()); steps.append(None)
            elif k == 'preseed_settle':
                os.makedirs(os.path.join(st, 'SETTLE'), exist_ok=True); json.dump({'cost_usd': op[2], 'return_sha256': op[3]}, open(os.path.join(st, 'SETTLE', ck(op[1]) + '.json'), 'w'), sort_keys=True); steps.append(None)
        # JS-comparable state: CONSUMED/SETTLE file NAMES are job keys (same key function)
        return {'steps': steps, 'state': snap(st)}
    finally: shutil.rmtree(st)

for s in SC: s['expect'] = run(s)
json.dump({'key_prefix': 'job', 'scenarios': SC}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'txn_scenarios.json'), 'w'), indent=1, sort_keys=True)
print(len(SC), 'scenarios')
