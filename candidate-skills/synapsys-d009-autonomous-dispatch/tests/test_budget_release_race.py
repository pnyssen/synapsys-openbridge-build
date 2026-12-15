"""Codex D009 defect 1 (15 Dec 2026), Python reference: a zero-attempt release landing between a job's reserve and its commit point
must not let the same capacity be spent twice. Synthetic temp stores only."""
import copy, datetime, json, os, sys
from unittest import mock
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import test_strict_admission as TS
import d009_consume_strict as S
PAST = (TS.NOW - datetime.timedelta(minutes=1)).isoformat()

def _a(task, cap):
    return TS.assign(task_id=task, external_id='XID-' + task, claim_key='CLM-' + task, packet_sha256=TS.PSHA, cost_cap=dict(copy.deepcopy(TS.pkt['cost_cap']), usd=cap))

def test_release_between_reserve_and_commit_point_cannot_double_spend(tmp_path):
    f = {'F-OK': {'approved_usd': 1.0, 'window_usd': 1.0}}
    a = TS.assign(cost_cap=dict(copy.deepcopy(TS.pkt['cost_cap']), usd=1.0))
    ck = S._key(a['task_id'], a['packet_sha256']); store = str(tmp_path)
    b = _a('555', 1.0); kb = S._key(b['task_id'], b['packet_sha256']); seen = {}
    real = S.file_return_create_only
    def wrapped(st, name, data):
        if 'rel' not in seen:
            seen['rel'] = S.release_unused(st, ck, TS.NOW, PAST, lambda c: 0)      # release lands after A reserved, before A's commit point
            seen['b'] = S.reserve(st, b, kb, f['F-OK'])                               # B takes the freed capacity if release succeeded
        return real(st, name, data)
    with mock.patch.object(S, 'file_return_create_only', wrapped):
        r = TS.run(tmp_path, a=a, fund=f)
    settled = [json.load(open(os.path.join(store, 'SETTLE', x)))['cost_usd'] for x in os.listdir(os.path.join(store, 'SETTLE'))] if os.path.isdir(os.path.join(store, 'SETTLE')) else []
    total = sum(float(x) for x in settled)
    reserved_live = 0.0
    assert total <= 1.0, (r, seen, settled)
    # exactly one of {A commits, release+B reserve}
    a_committed = r['grade'] == 'SIGNED_INDEPENDENT'
    b_reserved = seen.get('b') == 'RESERVED'
    assert not (a_committed and b_reserved), (r, seen)
    assert seen['rel'] is True and b_reserved and r['grade'] == 'REJECTED' and 'RESERVATION_RELEASED' in r['reasons'], (r, seen)

def test_released_job_recommit_after_other_job_holds_window_is_refused(tmp_path):
    f = {'approved_usd': 1.0, 'window_usd': 1.0}
    a = TS.assign(cost_cap=dict(copy.deepcopy(TS.pkt['cost_cap']), usd=1.0)); ck = S._key(a['task_id'], a['packet_sha256']); store = str(tmp_path)
    assert S.reserve(store, a, ck, f) == 'RESERVED'
    assert S.release_unused(store, ck, TS.NOW, PAST, lambda c: 0) is True
    b = _a('556', 1.0); kb = S._key(b['task_id'], b['packet_sha256'])
    assert S.reserve(store, b, kb, f) == 'RESERVED'
    r = TS.run(tmp_path, a=a, fund={'F-OK': f})
    assert r['grade'] == 'REJECTED' and 'AGGREGATE_CAP_EXCEEDED' in r['reasons'], r
