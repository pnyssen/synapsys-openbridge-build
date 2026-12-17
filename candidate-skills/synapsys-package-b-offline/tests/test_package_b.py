import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import dispatch_map as D, perf_evidence as P

HERE = os.path.dirname(__file__)
LIVE = os.path.join(HERE, '..', '..', 'synapsys-worker-v59-detectors', 'tests', 'fixtures', 'dispatch_rows_live_20261217.json')
RET = 'RETURN_D007_ARCH_NATIVE_JOURNEYS_OUTCOME_20261213_v1.md'
D9 = ['RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261213_v1.md', '..._v2.md', '..._v3.md', '..._v4.md']


def rows():
    return json.load(open(LIVE))['rows']


def test_live_map_no_row_is_matched_without_verdict():
    r = rows()
    pm = D.population_map(r, {275: [RET], 276: D9, 277: ['T0.md']}, {RET: 'no verdict here', 'T0.md': 'Verdict: HOLD'})
    cls = {p['id']: p['class'] for p in pm}
    assert cls[275] == 'PARTIAL_ROUTING_RECORD_ONLY'
    assert cls[276] == 'IDENTITY_AMBIGUOUS'
    assert cls[277] == 'PARTIAL_ROUTING_RECORD_ONLY'
    assert cls[262] == 'NO_MATCHING_RETURN'
    assert 'MATCHED' not in cls.values()


def test_matched_requires_single_closing_non_hold_verdict():
    row = {'id': 1, 'status': 'routed'}
    assert D.classify(row, ['a'], {'a': 'Verdict: PASS'}) == ('MATCHED', 'PASS')
    assert D.classify(row, ['a'], {'a': 'Verdict: HOLD'})[0] == 'PARTIAL_ROUTING_RECORD_ONLY'
    assert D.classify(row, ['a', 'b'], {})[0] == 'IDENTITY_AMBIGUOUS'
    assert D.classify({'id': 2, 'status': 'routed', 'x_return_ref': 'x'}, [], {})[0] == 'ALREADY_LINKED'


def test_successor_and_no_write_surface():
    pm = [{'id': 5, 'class': 'NO_MATCHING_RETURN'}, {'id': 3, 'class': 'IDENTITY_AMBIGUOUS'}]
    assert D.successor(pm) == ('IDENTITY_AMBIGUOUS', 3)
    assert D.successor([]) == (None, None)
    src = open(os.path.join(HERE, '..', 'dispatch_map.py')).read()
    assert 'requests' not in src and 'xmlrpc' not in src and 'open(' not in src


def test_perf_gaps_and_ratio_suppression():
    runs = [{'checked_out_at': '2026-12-01T00:00:00Z', 'checked_in_at': '2026-12-01T00:10:00Z',
             'readback_ok': False, 'regression_ok': False}]
    rets = [{'confirmed_at': None}]
    e = P.evidence(runs, rets)
    assert e['elapsed_s'] == 600 and e['reliability'] == 0.0
    assert e['accepted'] == 0 and e['ratio_suppressed_n_lt_3']
    assert set(e['gaps']) == {'actual_cost', 'operator_touches', 'rework_effort'}


def test_accepted_needs_independent_confirmation():
    base = {'confirmed_at': '2026-12-02T00:00:00Z', 'confirmed_by': 7, 'evidence_class': 'recomputed'}
    rets = [dict(base) for _ in range(3)] + [dict(base, confirmed_by=None), dict(base, evidence_class='typed_unverified')]
    e = P.evidence([], rets, aud_cost=6.0, touches=0)
    assert e['accepted'] == 3 and e['accepted_per_aud'] == 0.5
    assert e['gaps'] == ['rework_effort']


def test_late_and_corrections_counted():
    r = [{'due_at': '2026-12-01T00:00:00Z', 'received_at': '2026-12-02T00:00:00Z', 'correction_ids': [1, 2]}]
    m = P.return_metrics(r)
    assert m['late'] == 1 and m['corrections'] == 2


def test_ratio_suppressed_below_three_accepted():
    ok = {'confirmed_at': '2026-12-02T00:00:00Z', 'confirmed_by': 7, 'evidence_class': 'recomputed'}
    e = P.evidence([], [dict(ok), dict(ok)], aud_cost=4.0, touches=0)
    assert e['accepted'] == 2 and e['accepted_per_aud'] is None and e['ratio_suppressed_n_lt_3']


def test_live_return_vocabularies_never_match():
    row = {'id': 275, 'status': 'routed'}
    assert D.classify(row, ['a'], {'a': 'STATUS: BLOCKED_NO_EFFECT. This is NOT a completion'}) == ('PARTIAL_ROUTING_RECORD_ONLY', 'BLOCKED_NO_EFFECT')
    row = {'id': 276, 'status': 'routed'}
    assert D.classify(row, ['a'], {'a': 'FINAL_POSITION: HOLD\nSIGNING_CLEARANCE: NO'}) == ('PARTIAL_ROUTING_RECORD_ONLY', 'HOLD')
