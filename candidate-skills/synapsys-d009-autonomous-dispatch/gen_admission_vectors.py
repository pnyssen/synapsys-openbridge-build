"""Generates admission_vectors.json from the Python reference. The JS port must reproduce every output (test-admission-core.cjs)."""
import json, sys, os, itertools
sys.path.insert(0, os.path.dirname(__file__)); import d009_consume_strict as S
V = {'funding_ok': [], 'lease_ok': [], 'lookup_class': [], 'filing_class': [], 'aggregate_ok': [], 'assignment_diff': [], 'duplicate_fields': []}
for f in ({'approved_usd': 1.0, 'window_usd': 1.0}, {'approved_usd': 0.5, 'window_usd': 1.0}, {'approved_usd': 1.0}, {'approved_usd': 1, 'window_usd': 0.5}, None, {'approved_usd': -1, 'window_usd': 1}, {'approved_usd': 'x', 'window_usd': 1}):
    for cap in (1.0, 0.4, 2, -1, 'NaN'): V['funding_ok'].append({'in': [f, cap], 'out': S.funding_ok(f, cap)})
L = {'holder': 'A', 'expires_utc': '2026-12-14T07:00:00+00:00'}
for h in ('A', 'B'):
    for n in ('2026-12-14T06:00:00+00:00', '2026-12-14T07:00:00+00:00', '2026-12-14T07:00:01+00:00'): V['lease_ok'].append({'in': [L, h, n], 'out': S.lease_ok(L, h, n)})
for st in (200, 404, 401, 403, 429, 500, 503, 0, 201): V['lookup_class'].append({'in': [st], 'out': S.lookup_class(st)})
for p, r, e in itertools.product((200, 201, 409, 500), (200, 404, 500), (True, False)): V['filing_class'].append({'in': [p, r, e], 'out': S.filing_class(p, r, e)})
for u, c, w in (('0', '1', '1'), ('0.6', '0.4', '1'), ('0.6', '0.41', '1'), ('1', '0', '1'), ('x', '1', '1'), ('-1', '1', '1'), ('0.1', '0.2', '0.3'), ('0.1', '0.2', '0.30000000000000004')): V['aggregate_ok'].append({'in': [u, c, w], 'out': S.aggregate_ok(u, c, w)})
T = {k: 'v' for k in S.ASSIGN_KEYS}
for k in list(S.ASSIGN_KEYS) + [None]:
    c = dict(T); 
    if k: c[k] = 'other'
    V['assignment_diff'].append({'in': [T, c], 'out': S.assignment_diff(T, c)})
V['assignment_diff'].append({'in': [None, T], 'out': S.assignment_diff(None, T)})
base = 'status: X\nproducer_lane: D009\ncost_usd: 0.4\n'
for t in (base, base + 'producer_lane: claude_code\n', base + 'Cost_USD: 9\n', base + 'task_id: 1\ntask_id: 2\n', base + 'reviewer_identity: a\nreviewer_identity: a\n'): V['duplicate_fields'].append({'in': [t], 'out': S.duplicate_fields(t)})
json.dump(V, open(os.path.join(os.path.dirname(__file__), 'admission_vectors.json'), 'w'), indent=1, sort_keys=True)
print({k: len(v) for k, v in V.items()})
