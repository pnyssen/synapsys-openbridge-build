import json, os, re, copy, sys, hashlib
class MCP:
    def tool(self): return lambda f: f
def load(path):
    src = open(path, 'rb').read()
    resp = {}; reqs = []
    def req(*a, **k): reqs.append((a, k)); return copy.deepcopy(resp['v'])
    ns = dict(os=os, re=re, json=json, mcp=MCP(), _SS_WEBHOOK_PROFILES={}, _secret_values=lambda: [], _ss_webhook_auth_headers=lambda *a: {'X-Resolver-Read': 'synthetic'}, _request=req)
    exec(compile(src, path, 'exec'), ns)
    return ns, resp
BIND = dict(service_code='SC-09', context_id=1, expected_method_id=11, work_object_id='WO-fixture', goal_anchor='g', critical_path_stage='s', expected_outcome='o', authority_reference='REF-fixture')
os.environ['N8N_SERVICE_RESOLVER_READ_BINDINGS'] = json.dumps({'x': BIND})
RESOLVED = {'status': 'EXECUTION_PROFILE_RESOLVED', 'next_state': 'READY_FOR_COMMON_GATE', 'hold_reason': None, 'service': {'code': 'SC-09'},
            'context_gate': {'context_id': 1, 'faults': [], 'activation_status': 'active', 'method_state': 'BOUND', 'activation_id': 5, 'effective_method_id': 11},
            'dispatch_permitted': False}
HELD = {'status': 'SERVICE_CONTEXT_GATE_HOLD', 'next_state': 'HELD', 'hold_reason': 'EFFECTIVE_METHOD_MISMATCH', 'service': {'code': 'SC-09'},
        'context_gate': {'context_id': 1, 'faults': ['EFFECTIVE_METHOD_MISMATCH']}, 'dispatch_permitted': False}
def case(path, base, **upd):
    ns, resp = load(path); r = copy.deepcopy(base); r.update(upd)
    for k in [k for k, v in upd.items() if v == '__DEL__']: r.pop(k)
    resp['v'] = r
    try: out = ns['resolve_service_diagnostic']('x'); return ('ACCEPT', out['dispatch_permitted'])
    except ValueError as e: return ('REFUSE', str(e))
def run(path):
    res = []
    ck = lambda n, ok: res.append((n, bool(ok)))
    ck('control resolved accepted', case(path, RESOLVED) == ('ACCEPT', False))
    ck('control held accepted', case(path, HELD) == ('ACCEPT', False))
    ck('resolved with next_state HELD refused', case(path, RESOLVED, next_state='HELD')[0] == 'REFUSE')
    ck('resolved with effect_class production_write refused', case(path, RESOLVED, effect_class='production_write')[0] == 'REFUSE')
    ck('resolved with hold_reason HELD refused', case(path, RESOLVED, hold_reason='HELD')[0] == 'REFUSE')
    ck('resolved with next_state missing refused', case(path, RESOLVED, next_state='__DEL__')[0] == 'REFUSE')
    ck('resolved with explicit read_only effect accepted', case(path, RESOLVED, effect_class='read_only') == ('ACCEPT', False))
    ck('held with next_state READY refused', case(path, HELD, next_state='READY_FOR_COMMON_GATE')[0] == 'REFUSE')
    ck('held with empty hold_reason refused', case(path, HELD, hold_reason='')[0] == 'REFUSE')
    ck('held with missing hold_reason refused', case(path, HELD, hold_reason='__DEL__')[0] == 'REFUSE')
    ck('held with effect_class write refused', case(path, HELD, effect_class='write')[0] == 'REFUSE')
    ck('dispatch_permitted true still refused', case(path, RESOLVED, dispatch_permitted=True)[0] == 'REFUSE')
    ck('diagnostic_only false still refused', case(path, RESOLVED, diagnostic_only=False)[0] == 'REFUSE')
    ck('wrong service code still refused', case(path, RESOLVED, service={'code': 'SC-10'})[0] == 'REFUSE')
    ck('unknown status still refused', case(path, RESOLVED, status='OTHER')[0] == 'REFUSE')
    ck('held with no faults still refused', case(path, HELD, context_gate={'context_id': 1, 'faults': []})[0] == 'REFUSE')
    ck('resolved wrong method still refused', case(path, RESOLVED, context_gate=dict(RESOLVED['context_gate'], effective_method_id=12))[0] == 'REFUSE')
    return res
if __name__ == '__main__':
    r = run(sys.argv[1]); [print(('PASS ' if ok else 'FAIL ') + n) for n, ok in r]
    print('RESULT pass=%d fail=%d' % (sum(ok for _, ok in r), sum(not ok for _, ok in r)))
