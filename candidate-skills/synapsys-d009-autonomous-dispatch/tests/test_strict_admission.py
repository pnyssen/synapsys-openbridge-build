"""F1-F6 regression: every original false accept from the PR79 independent review must be refused; positive control stays valid.
Synthetic ephemeral keys and temp stores only. No network, no provider, no real ledger."""
import base64, copy, datetime, json, os, sys, threading, multiprocessing, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
import test_dispatch_consume as T
import d009_consume_strict as S
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as SER

NOW = datetime.datetime(2026, 12, 14, 6, 0, tzinfo=datetime.timezone.utc)
from unittest import mock
FUT = (NOW + datetime.timedelta(hours=1)).isoformat()
NAME = T.NAME
pkt, RAW, PSHA = T.packet(); PB = RAW.encode()
KEY = T.KEY
def regkey(kid='D009KEY1', owner='d009-reviewer-1', by='steward-registry', key=KEY, **kw):
    pub = base64.b64encode(key.public_key().public_bytes(SER.Encoding.Raw, SER.PublicFormat.Raw)).decode()
    pop = base64.b64encode(key.sign(('POP|%s|%s' % (kid, owner)).encode())).decode()
    d = {'key_id': kid, 'alg': 'ed25519', 'pub_b64': pub, 'role': 'D009_ACCEPTOR', 'registered_by': by, 'owner': owner,
         'custody': 'INDEPENDENT_D009', 'pop_sig': pop, 'not_after': '2099-01-01T00:00:00+00:00'}; d.update(kw); return d
REG = {'keys': [regkey()]}
FUND = {'F-OK': {'approved_usd': 1.0, 'window_usd': 1.0}}
def assign(**kw):
    a = {'task_id': '272', 'external_id': 'XID-272', 'register': 'review_queue', 'claim_key': 'CLM-272-1', 'controller_expected_return': 'RETURN_CONTROLLER_X_v1.md',
         'assignment_expected_return': 'MESH_QUEUE/RETURNS/' + NAME, 'role': 'D009_REVIEWER', 'evidence_path': 'P/evidence.json', 'packet_sha256': PSHA,
         'cost_cap': copy.deepcopy(pkt['cost_cap']), 'funding_id': 'F-OK', 'lease': {'holder': 'worker-A', 'token': 'tokA', 'expires_utc': FUT}}
    a.update(kw); return a
def text(a=None, **ov):
    a = a or assign()
    ex = {'reviewer_identity': 'd009-reviewer-1', 'task_id': a['task_id'], 'external_id': a['external_id'], 'claim_key': a['claim_key'], 'controller_expected_return': a['controller_expected_return'],
          'register': a.get('register', 'x'), 'role': a['role'], 'evidence_path': a['evidence_path'], 'assignment_expected_return': a['assignment_expected_return']}
    ex.update(ov); return T.make(pkt, PSHA, **ex).replace('ed25519:TESTKEY1:', 'ed25519:D009KEY1:')
def run(tmp, t=None, a=None, pb=PB, reg=REG, reviewer='d009-reviewer-1', holder='worker-A', fund=FUND, trusted=None, source='same'):
    a = a or assign(); src = None if source is None else (lambda tid: trusted if trusted is not None else a)
    return S.verify_strict(NAME, t or text(a), pb, a, reg, str(tmp), reviewer, fund, NOW, holder, src)
def refused(r, code): assert r['grade'] == 'REJECTED' and code in r['reasons'] and not r['consumable_as_accepted'], r
def nothing_written(tmp): assert not os.path.exists(os.path.join(tmp, 'CONSUMED')) or not os.listdir(os.path.join(tmp, 'CONSUMED'))

def test_positive_control(tmp_path):
    r = run(tmp_path); assert r['grade'] == 'SIGNED_INDEPENDENT' and r['filing'] == 'FILED' and 'NONE' in r['effects']
# F1 exact assignment binding: each substitution refused
@pytest.mark.parametrize('field,val', [('task_id', '999'), ('external_id', 'XID-OTHER'), ('claim_key', 'CLM-OTHER'), ('controller_expected_return', 'RETURN_OTHER_v1.md')])
def test_F1_echo_substitution(tmp_path, field, val):
    a = assign(); t = text(a, **{field: val}); refused(run(tmp_path, t, a), 'ECHO_MISMATCH_' + field.upper()); nothing_written(tmp_path)
def test_F1_wrong_assignment_return_and_identity_not_distinct(tmp_path):
    refused(run(tmp_path, a=assign(assignment_expected_return='MESH_QUEUE/RETURNS/RETURN_X_v1.md')), 'ASSIGNMENT_RETURN_NAME_MISMATCH')
    refused(run(tmp_path, a=assign(controller_expected_return='RETURN_D009_CHG127_BRIEF_CHALLENGE_20261212_v1.md')), 'RETURN_IDENTITIES_NOT_DISTINCT')
def test_F1_assignment_schema_and_lease(tmp_path):
    a = assign(); a.pop('register'); refused(run(tmp_path, a=a), 'ASSIGNMENT_SCHEMA')
    refused(run(tmp_path, holder='worker-B'), 'LEASE_NOT_HELD_OR_EXPIRED')
    a = assign(); a['lease']['expires_utc'] = (NOW - datetime.timedelta(minutes=1)).isoformat(); refused(run(tmp_path, a=a), 'LEASE_NOT_HELD_OR_EXPIRED')
# F2 frozen input
def test_F2_changed_packet_bytes_and_cap(tmp_path):
    q = json.loads(RAW); q['cost_cap']['usd'] = 5; pb = json.dumps(q).encode()
    refused(run(tmp_path, pb=pb), 'PACKET_BYTES_HASH_MISMATCH')
    a = assign(packet_sha256=S.sha(pb)); refused(run(tmp_path, a=a, pb=pb), 'PACKET_ASSIGNMENT_DIVERGENCE')   # pinned-to-altered still diverges from trusted cap
def test_F2_duplicate_json_key(tmp_path):
    pb = (RAW[:-1] + ',"goal":"x"}').encode(); refused(run(tmp_path, a=assign(packet_sha256=S.sha(pb)), pb=pb), 'PACKET_NOT_STRICT_JSON')
# F3 independence
def test_F3_registry(tmp_path):
    other = Ed25519PrivateKey.generate()
    cases = [({'keys': [regkey(kid='claude_code_key')]}, 'REGISTRY_BUILDER_LABELLED'), ({'keys': [regkey(by='d009-reviewer-1')]}, 'REGISTRY_SELF_REGISTERED'),
             ({'keys': [regkey(custody='UNKNOWN')]}, 'REGISTRY_CUSTODY_UNPROVEN'), ({'keys': [regkey(pop_sig=base64.b64encode(b'x' * 64).decode())]}, 'REGISTRY_NO_PROOF_OF_POSSESSION'),
             ({'keys': [regkey(), regkey()]}, 'REGISTRY_DUPLICATE_KEY'), ({'keys': [regkey(), regkey(kid='K2', key=other)]}, 'REGISTRY_CONFLICTING_OWNER')]
    for reg, code in cases: refused(run(tmp_path, reg=reg), code)
def test_F3_reviewer_identity_unbound_and_same_provider(tmp_path):
    refused(run(tmp_path, reviewer='someone-else'), 'REVIEWER_IDENTITY_UNBOUND')
    a = assign(); refused(run(tmp_path, text(a, reviewer_identity='d009-reviewer-2'), a), 'REVIEWER_IDENTITY_UNBOUND')
    a = assign(); refused(run(tmp_path, text(a, processor_provider='anthropic'), a), 'PROVIDER_INDEPENDENCE_NOT_SHOWN')
def test_F3_builder_unsigned_unregistered(tmp_path):
    a = assign(); refused(run(tmp_path, text(a, producer_lane='claude_code x'), a), 'PRODUCER_IS_BUILDER')
    r = run(tmp_path, T.ret(pkt, PSHA, **{'reviewer_identity': 'd009-reviewer-1', 'task_id': '272', 'external_id': 'XID-272', 'claim_key': 'CLM-272-1', 'controller_expected_return': 'RETURN_CONTROLLER_X_v1.md', 'register': 'review_queue', 'role': 'D009_REVIEWER', 'evidence_path': 'P/evidence.json', 'assignment_expected_return': 'MESH_QUEUE/RETURNS/' + NAME})); assert r['grade'] == 'UNSIGNED_ADVISORY' and not r['consumable_as_accepted']
    assert run(tmp_path, reg={'keys': []})['grade'] == 'UNSIGNED_ADVISORY'
# F4 cost
def test_F4_funding_and_caps(tmp_path):
    refused(run(tmp_path, fund={}), 'FUNDING_UNKNOWN_OR_INSUFFICIENT'); refused(run(tmp_path, fund={'F-OK': {'approved_usd': 0.5, 'window_usd': 1.0}}), 'FUNDING_UNKNOWN_OR_INSUFFICIENT')
    a = assign(); refused(run(tmp_path, text(a, cost_usd='9.0'), a), 'COST_OVER_CAP')
    for bad in ('-1', 'NaN', '1e3', '0.40 0.50'): 
        a = assign(); assert run(tmp_path, text(a, cost_usd=bad), a)['grade'] == 'REJECTED'
def test_F4_one_reserve_one_settle(tmp_path):
    run(tmp_path); run(tmp_path)
    for d in ('RESERVE', 'SETTLE', 'CONSUMED'): assert len(os.listdir(tmp_path / d)) == 1
# F5 create-only / lookup
def test_F5_create_only_and_lookup(tmp_path):
    assert S.file_return_create_only(str(tmp_path), 'R.md', b'a') == 'FILED'
    assert S.file_return_create_only(str(tmp_path), 'R.md', b'a') == 'ALREADY_FILED_IDENTICAL'
    assert S.file_return_create_only(str(tmp_path), 'R.md', b'b') == 'CONFLICT_REFUSED' and open(tmp_path / 'RETURNS' / 'R.md', 'rb').read() == b'a'
    assert S.lookup(lambda p: (404, None), 'x') is None and S.lookup(lambda p: (200, b'z'), 'x') == b'z'
    for st in (401, 403, 500, 503, 0):
        with pytest.raises(S.Ambiguous): S.lookup(lambda p, st=st: (st, None), 'x')
def test_F5_pre_existing_foreign_return_never_overwritten(tmp_path):
    os.makedirs(tmp_path / 'RETURNS'); (tmp_path / 'RETURNS' / NAME).write_bytes(b'foreign')
    refused(run(tmp_path), 'RETURN_FILE_CONFLICT'); assert (tmp_path / 'RETURNS' / NAME).read_bytes() == b'foreign'
# F6 concurrency
def _w(args):
    tmp, holder, token = args
    a = assign(lease={'holder': holder, 'token': token, 'expires_utc': FUT}); return run(tmp, text(a), a, holder=holder)['grade']
def test_F6_threads_two_consumers_one_commit(tmp_path):
    out, ev = [], threading.Barrier(2)
    def go(h, t):
        ev.wait(); out.append(_w((tmp_path, h, t)))
    th = [threading.Thread(target=go, args=a) for a in (('worker-A', 'tokA'), ('worker-A', 'tokA'))]
    [t.start() for t in th]; [t.join() for t in th]
    for d in ('CLAIMS', 'RESERVE', 'SETTLE', 'CONSUMED'): assert len(os.listdir(tmp_path / d)) == 1
def test_F6_processes_competing_holders_exactly_one(tmp_path):
    with multiprocessing.Pool(6) as p: res = p.map(_w, [(str(tmp_path), 'w%d' % i, 't%d' % i) for i in range(6)])
    assert res.count('SIGNED_INDEPENDENT') == 1 and len(os.listdir(tmp_path / 'CONSUMED')) == 1 and len(os.listdir(tmp_path / 'SETTLE')) == 1
def test_F6_replay_idempotent_and_conflicting_second_return(tmp_path):
    assert run(tmp_path)['grade'] == 'SIGNED_INDEPENDENT'; refused(run(tmp_path), 'ALREADY_CONSUMED_IDEMPOTENT')
    a = assign(); refused(run(tmp_path, text(a, provider_response_id='resp_other99999'), a), 'ALREADY_CONSUMED_CONFLICT')
def test_F6_stale_claim_takeover_and_interrupted_settlement(tmp_path):
    ck = S._key('272', PSHA); [os.makedirs(tmp_path / d) for d in ('CLAIMS', 'RESERVE', 'SETTLE', 'CONSUMED')]
    live = {'holder': 'worker-A', 'token': 'tokA', 'expires_utc': FUT}; S._create_only(str(tmp_path / 'CLAIMS' / (ck + '.g1.json')), json.dumps(live, sort_keys=True).encode())
    a = assign(lease={'holder': 'worker-B', 'token': 'tokB', 'expires_utc': FUT}); refused(run(tmp_path, text(a), a, holder='worker-B'), 'CLAIM_HELD_BY_OTHER')
    (tmp_path / 'CLAIMS' / (ck + '.g1.json')).write_text(json.dumps(dict(live, expires_utc=(NOW - datetime.timedelta(minutes=5)).isoformat()), sort_keys=True))
    assert run(tmp_path, text(a), a, holder='worker-B')['grade'] == 'SIGNED_INDEPENDENT' and len(os.listdir(tmp_path / 'CONSUMED')) == 1 and sorted(f for f in os.listdir(tmp_path / 'CLAIMS')) == [ck + '.g1.json', ck + '.g2.json']
def test_F6_lost_ack_retry_by_same_holder_is_idempotent(tmp_path):
    run(tmp_path); r = run(tmp_path); refused(r, 'ALREADY_CONSUMED_IDEMPOTENT'); assert len(os.listdir(tmp_path / 'SETTLE')) == 1

def test_F6_crash_after_commit_before_filing_completes_filing_once(tmp_path):
    run(tmp_path); os.unlink(tmp_path / 'RETURNS' / NAME)      # simulate lost filing after the single commit
    refused(run(tmp_path), 'ALREADY_CONSUMED_IDEMPOTENT'); assert (tmp_path / 'RETURNS' / NAME).exists() and len(os.listdir(tmp_path / 'CONSUMED')) == 1 and len(os.listdir(tmp_path / 'SETTLE')) == 1

# ---- Codex-reproduced false accepts against ee070dfb (all must now be refused; assignment comes from the AUTHORITATIVE source)
@pytest.mark.parametrize('field,val', [('register', 'other'), ('role', 'D007'), ('evidence_path', 'other'), ('assignment_expected_return', 'elsewhere/' + NAME), ('task_id', '999'), ('external_id', 'X'), ('claim_key', 'C'), ('funding_id', 'F-X'),
                                       ('controller_expected_return', 'RETURN_OTHER_v1.md'), ('packet_sha256', '0' * 64)])
def test_F1_codex_untrusted_claim_refused(tmp_path, field, val):
    a = assign(**{field: val}); r = run(tmp_path, text(a), a, trusted=assign())
    refused(r, 'ASSIGNMENT_NOT_TRUSTED_' + field.upper()); nothing_written(tmp_path)
def test_F1_no_trusted_source_refused(tmp_path): refused(run(tmp_path, source=None), 'NO_TRUSTED_ASSIGNMENT_SOURCE')
def test_F1_expiry_at_now_is_expired(tmp_path):
    a = assign(lease={'holder': 'worker-A', 'token': 'tokA', 'expires_utc': NOW.isoformat()}); refused(run(tmp_path, text(a), a), 'LEASE_NOT_HELD_OR_EXPIRED')
def test_F1_same_basename_elsewhere_refused_by_full_path_echo(tmp_path):
    a = assign(); refused(run(tmp_path, text(a, assignment_expected_return='elsewhere/' + NAME), a), 'ECHO_MISMATCH_ASSIGNMENT_EXPECTED_RETURN')
@pytest.mark.parametrize('field', ['producer_lane', 'provider_response_id', 'cost_usd', 'reviewer_identity', 'processor_provider'])
def test_F3_duplicate_semantic_field_refused(tmp_path, field):
    a = assign(); t = text(a); line = [l for l in t.split('\n') if l.startswith(field + ':')][0]
    t2 = t.replace(line, line + '\n' + field + ': claude_code'); refused(run(tmp_path, t2, a), 'DUPLICATE_SEMANTIC_FIELD_' + field.upper())
def _tot(p, k): return sorted(json.loads((p / k / f).read_text())['cost_usd'] for f in os.listdir(p / k) if f.endswith('.json'))
def test_F4_F6_interrupted_before_commit_return_is_already_filed_so_only_same_return_can_commit(tmp_path):
    orig = S._create_only
    def pause(path, data):
        if '/CONSUMED/' in path: raise InterruptedError()
        return orig(path, data)
    with mock.patch.object(S, '_create_only', pause):
        with pytest.raises(InterruptedError): run(tmp_path)
    a = assign(); refused(run(tmp_path, text(a, cost_usd='0.80', provider_response_id='resp_other99999'), a), 'RETURN_FILE_CONFLICT')   # one immutable return per assignment
    assert not os.listdir(tmp_path / 'CONSUMED') and not os.listdir(tmp_path / 'SETTLE')
    r = run(tmp_path); assert r['grade'] == 'SIGNED_INDEPENDENT' and _tot(tmp_path, 'SETTLE') == ['0.40'] == _tot(tmp_path, 'CONSUMED')
def test_F4_F6_interrupted_after_commit_before_settle_recovers_same_cost(tmp_path):
    orig = S._create_only
    def pause(path, data):
        if '/SETTLE/' in path: raise InterruptedError()
        return orig(path, data)
    with mock.patch.object(S, '_create_only', pause):
        with pytest.raises(InterruptedError): run(tmp_path)
    assert _tot(tmp_path, 'CONSUMED') == ['0.40'] and _tot(tmp_path, 'SETTLE') == []
    refused(run(tmp_path), 'ALREADY_CONSUMED_IDEMPOTENT'); assert _tot(tmp_path, 'SETTLE') == ['0.40']          # recovered from the committed record, no re-invocation
    a = assign(); refused(run(tmp_path, text(a, cost_usd='0.80', provider_response_id='resp_other99999'), a), 'ALREADY_CONSUMED_CONFLICT')
    assert _tot(tmp_path, 'SETTLE') == ['0.40'] == _tot(tmp_path, 'CONSUMED')
def test_F4_F6_competing_040_vs_080_one_transition_one_cost(tmp_path):
    orig = S._create_only; bar = threading.Barrier(2); done = threading.Event()
    def sched(path, data):
        if '/SETTLE/' in path or '/CONSUMED/' in path:
            if '/CONSUMED/' in path:
                try: bar.wait(5)
                except threading.BrokenBarrierError: pass
        return orig(path, data)
    res = []
    def go(v):
        a = assign(); res.append(run(tmp_path, text(a, cost_usd=v, provider_response_id='resp_' + v.replace('.', '') + 'abcdef'), a)['grade'])
    with mock.patch.object(S, '_create_only', sched):
        th = [threading.Thread(target=go, args=(v,)) for v in ('0.40', '0.80')]; [x.start() for x in th]; [x.join() for x in th]
    assert sorted(res) == ['REJECTED', 'SIGNED_INDEPENDENT'] and _tot(tmp_path, 'SETTLE') == _tot(tmp_path, 'CONSUMED') and len(_tot(tmp_path, 'CONSUMED')) == 1
def test_F5_foreign_return_conflict_detected_before_business_commit(tmp_path):
    os.makedirs(tmp_path / 'RETURNS'); (tmp_path / 'RETURNS' / NAME).write_bytes(b'foreign')
    refused(run(tmp_path), 'RETURN_FILE_CONFLICT'); assert not os.path.exists(tmp_path / 'CONSUMED') or not os.listdir(tmp_path / 'CONSUMED')
    assert not os.path.exists(tmp_path / 'SETTLE') or not os.listdir(tmp_path / 'SETTLE')
def test_F4_F6_preexisting_divergent_settlement_blocks_commit(tmp_path):
    ck = S._key('272', PSHA); os.makedirs(tmp_path / 'SETTLE')
    (tmp_path / 'SETTLE' / (ck + '.json')).write_text(json.dumps({'cost_usd': '0.80', 'return_sha256': 'f' * 64}, sort_keys=True))
    refused(run(tmp_path), 'SETTLEMENT_DIVERGENCE'); assert not os.path.exists(tmp_path / 'CONSUMED') or not os.listdir(tmp_path / 'CONSUMED')

# ---- cumulative spending across concurrent jobs (F4)
def _job(i, cap=0.6, win=1.0, store=None):
    a = assign(task_id=str(300 + i), packet_sha256=PSHA, cost_cap=dict(copy.deepcopy(pkt['cost_cap']), usd=cap)); return a
def test_F4_aggregate_cap_sequential(tmp_path):
    f = {'F-OK': {'approved_usd': 1.0, 'window_usd': 1.0}}; res = []
    for i in range(3):
        a = _job(i); res.append(S.reserve(str(tmp_path), a, S._key(a['task_id'], a['packet_sha256']), f['F-OK']))
    assert res == ['RESERVED', 'AGGREGATE_CAP_EXCEEDED', 'AGGREGATE_CAP_EXCEEDED']
def _rw(args):
    store, i = args; a = _job(i); return S.reserve(store, a, S._key(a['task_id'], a['packet_sha256']), {'approved_usd': 1.0, 'window_usd': 1.0})
def test_F4_aggregate_cap_concurrent_processes(tmp_path):
    with multiprocessing.Pool(8) as p: r = p.map(_rw, [(str(tmp_path), i) for i in range(8)])
    assert r.count('RESERVED') == 1 and r.count('AGGREGATE_CAP_EXCEEDED') == 7
    total = sum(json.load(open(tmp_path / 'RESERVE' / f))['cap']['usd'] for f in os.listdir(tmp_path / 'RESERVE') if f.endswith('.json')); assert total <= 1.0
def test_F4_reserve_idempotent_and_divergence(tmp_path):
    a = _job(0); ck = S._key(a['task_id'], a['packet_sha256']); f = {'approved_usd': 1.0, 'window_usd': 1.0}
    assert S.reserve(str(tmp_path), a, ck, f) == 'RESERVED' and S.reserve(str(tmp_path), a, ck, f) == 'RESERVED' and len(os.listdir(tmp_path / 'RESERVE')) == 1
    b = _job(0, cap=0.7); assert S.reserve(str(tmp_path), b, ck, f) == 'RESERVATION_DIVERGENCE'
def test_F4_settlement_actual_frees_headroom_and_release_unused(tmp_path):
    f = {'approved_usd': 1.0, 'window_usd': 1.0}; a0, a1 = _job(0), _job(1); k0, k1 = (S._key(x['task_id'], x['packet_sha256']) for x in (a0, a1))
    assert S.reserve(str(tmp_path), a0, k0, f) == 'RESERVED' and S.reserve(str(tmp_path), a1, k1, f) == 'AGGREGATE_CAP_EXCEEDED'
    (tmp_path / 'SETTLE' / (k0 + '.json')).write_text(json.dumps({'cost_usd': '0.10', 'return_sha256': 'a' * 64}))
    assert S.reserve(str(tmp_path), a1, k1, f) == 'RESERVED'            # actual 0.10 settled frees headroom
    a2 = _job(2, cap=0.31); k2 = S._key(a2['task_id'], a2['packet_sha256']); assert S.reserve(str(tmp_path), a2, k2, f) == 'AGGREGATE_CAP_EXCEEDED'
    past = (NOW - datetime.timedelta(minutes=1)).isoformat()
    assert S.release_unused(str(tmp_path), k1, NOW, FUT, lambda c: 0) is False                                   # lease live
    assert S.release_unused(str(tmp_path), k1, NOW, past) is False and os.path.exists(tmp_path / 'RESERVE' / (k1 + '.json.uncertain'))   # no attempt evidence: liability uncertain, cap still counted
    assert S.reserve(str(tmp_path), a2, k2, f) == 'AGGREGATE_CAP_EXCEEDED'
    assert S.release_unused(str(tmp_path), k1, NOW, past, lambda c: 2) is False and S.release_unused(str(tmp_path), k1, NOW, past, lambda c: None) is False
    assert S.release_unused(str(tmp_path), k1, NOW, past, lambda c: 0) is True and S.reserve(str(tmp_path), a2, k2, f) == 'RESERVED'     # only proven zero provider attempts frees headroom
def test_F4_window_missing_or_negative_refused(tmp_path):
    refused(run(tmp_path, fund={'F-OK': {'approved_usd': 1.0}}), 'FUNDING_UNKNOWN_OR_INSUFFICIENT')
def test_F4_end_to_end_second_job_blocked_by_window(tmp_path):
    assert run(tmp_path)['grade'] == 'SIGNED_INDEPENDENT'                                # job 272 reserved cap 1.0, settled 0.40 -> 0.60 left
    a = assign(task_id='273', packet_sha256=PSHA, cost_cap=dict(copy.deepcopy(pkt['cost_cap']), usd=0.7))
    r = S.reserve(str(tmp_path), a, S._key('273', PSHA), {'approved_usd': 1.0, 'window_usd': 1.0}); assert r == 'AGGREGATE_CAP_EXCEEDED'
    a2 = assign(task_id='274', packet_sha256=PSHA, cost_cap=dict(copy.deepcopy(pkt['cost_cap']), usd=0.6))
    assert S.reserve(str(tmp_path), a2, S._key('274', PSHA), {'approved_usd': 1.0, 'window_usd': 1.0}) == 'RESERVED'
def test_F4_verify_strict_refuses_when_window_already_reserved_by_other_job(tmp_path):
    other = assign(task_id='999'); assert S.reserve(str(tmp_path), other, S._key('999', PSHA), {'approved_usd': 1.0, 'window_usd': 1.0}) == 'RESERVED'
    refused(run(tmp_path), 'AGGREGATE_CAP_EXCEEDED'); assert not os.path.exists(tmp_path / 'CONSUMED') or not os.listdir(tmp_path / 'CONSUMED')

def test_F5_F6_late_collision_between_precheck_and_filing_leaves_nothing_committed(tmp_path):
    real = S.file_return_create_only; calls = []
    def collide(store, name, data):
        if not calls:
            calls.append(1); os.makedirs(os.path.join(store, 'RETURNS'), exist_ok=True)
            with open(os.path.join(store, 'RETURNS', os.path.basename(name)), 'wb') as f: f.write(b'foreign-late')
        return real(store, name, data)
    with mock.patch.object(S, 'file_return_create_only', collide): r = run(tmp_path)
    refused(r, 'RETURN_FILE_CONFLICT')
    assert (tmp_path / 'RETURNS' / NAME).read_bytes() == b'foreign-late'
    assert not os.listdir(tmp_path / 'CONSUMED') and not os.listdir(tmp_path / 'SETTLE')                      # no consumed-without-return, no settled-without-return
    assert [f for f in os.listdir(tmp_path / 'RESERVE') if f.endswith('.json')] != []                         # provider liability is NOT silently dropped by a failed filing
def test_CODEX_V3_exact_reproducer_foreign_return_created_immediately_before_CONSUMED(tmp_path):
    orig = S._create_only
    def create(path, data):
        if '/CONSUMED/' in path: S.file_return_create_only(str(tmp_path), NAME, b'foreign')      # Codex hook, verbatim intent
        return orig(path, data)
    with mock.patch.object(S, '_create_only', create): r = run(tmp_path)
    c, s_ = len(os.listdir(tmp_path / 'CONSUMED')), len(os.listdir(tmp_path / 'SETTLE'))
    # filing now precedes the commit: the foreign write cannot displace our return, and consumption/settlement exist only together with exactly our return
    assert (tmp_path / 'RETURNS' / NAME).read_bytes() == T.make(pkt, PSHA, **{'reviewer_identity': 'd009-reviewer-1', 'task_id': '272', 'external_id': 'XID-272', 'claim_key': 'CLM-272-1', 'controller_expected_return': 'RETURN_CONTROLLER_X_v1.md', 'register': 'review_queue', 'role': 'D009_REVIEWER', 'evidence_path': 'P/evidence.json', 'assignment_expected_return': 'MESH_QUEUE/RETURNS/' + NAME}).replace('ed25519:TESTKEY1:', 'ed25519:D009KEY1:').encode()
    assert (r['grade'], c, s_) == ('SIGNED_INDEPENDENT', 1, 1)
def test_CODEX_V3_invariant_consumed_settled_exist_only_with_the_filed_return_for_any_injection_point(tmp_path_factory):
    for point in ('RESERVE', 'SETTLE', 'CONSUMED', 'CLAIMS'):
        p = tmp_path_factory.mktemp(point); orig = S._create_only; fired = []
        def create(path, data, orig=orig, point=point, p=p):
            if '/%s/' % point in path and not fired:
                fired.append(1); os.makedirs(p / 'RETURNS', exist_ok=True)
                try:
                    with open(p / 'RETURNS' / NAME, 'xb') as f: f.write(b'foreign')      # competing create-only writer
                except FileExistsError: pass
            return orig(path, data)
        with mock.patch.object(S, '_create_only', create): r = run(p)
        rb = (p / 'RETURNS' / NAME).read_bytes(); ours = rb != b'foreign'
        committed = len(os.listdir(p / 'CONSUMED')) if os.path.exists(p / 'CONSUMED') else 0
        settled = len(os.listdir(p / 'SETTLE')) if os.path.exists(p / 'SETTLE') else 0
        assert (committed, settled) in ((0, 0), (1, 1)) and (committed == 0 or ours), (point, r['reasons'], committed, settled, rb[:20])
        assert committed == 0 or r['grade'] == 'SIGNED_INDEPENDENT'
def test_F5_F6_post_commit_divergence_is_quarantined_not_overwritten(tmp_path):
    assert run(tmp_path)['grade'] == 'SIGNED_INDEPENDENT'
    (tmp_path / 'RETURNS' / NAME).write_bytes(b'tampered-after-commit')
    r = run(tmp_path); refused(r, 'RETURN_FILE_CONFLICT_POST_COMMIT')              # replay must NOT report a clean idempotent result
    assert len(os.listdir(tmp_path / 'QUARANTINE')) == 1 and (tmp_path / 'RETURNS' / NAME).read_bytes() == b'tampered-after-commit'
def test_CODEX_supp_interrupted_then_foreign_bytes_then_identical_retry_is_visible_conflict(tmp_path):
    orig = S._create_only
    def pause(path, data):
        if '/SETTLE/' in path: raise InterruptedError()
        return orig(path, data)
    with mock.patch.object(S, '_create_only', pause):
        with pytest.raises(InterruptedError): run(tmp_path)
    os.unlink(tmp_path / 'RETURNS' / NAME); (tmp_path / 'RETURNS' / NAME).write_bytes(b'foreign')
    r = run(tmp_path); refused(r, 'RETURN_FILE_CONFLICT_POST_COMMIT'); assert 'ALREADY_CONSUMED_IDEMPOTENT' not in r['reasons'] and (tmp_path / 'RETURNS' / NAME).read_bytes() == b'foreign'
def test_CODEX_supp_stale_takeover_toctou_competing_valid_claimant_is_not_overridden(tmp_path):
    ck = S._key('272', PSHA); os.makedirs(tmp_path / 'CLAIMS')
    S._create_only(str(tmp_path / 'CLAIMS' / (ck + '.g1.json')), json.dumps({'holder': 'worker-A', 'token': 'tokA', 'expires_utc': (NOW - datetime.timedelta(minutes=5)).isoformat()}, sort_keys=True).encode())
    orig = S._create_only; c = {'holder': 'worker-C', 'token': 'tokC', 'expires_utc': FUT}
    def race(path, data):
        if path.endswith(ck + '.g2.json') and 'tokB' in data.decode(): orig(path, json.dumps(c, sort_keys=True).encode())      # C wins generation 2 between B's read and B's write
        return orig(path, data)
    b = assign(lease={'holder': 'worker-B', 'token': 'tokB', 'expires_utc': FUT})
    with mock.patch.object(S, '_create_only', race): r = run(tmp_path, text(b), b, holder='worker-B')
    refused(r, 'CLAIM_HELD_BY_OTHER'); assert json.load(open(tmp_path / 'CLAIMS' / (ck + '.g2.json')))['token'] == 'tokC' and (not os.path.exists(tmp_path / 'CONSUMED') or not os.listdir(tmp_path / 'CONSUMED'))
def _tw(args):
    store, i = args; os.makedirs(store + '/CLAIMS', exist_ok=True); a = assign(lease={'holder': 'w%d' % i, 'token': 't%d' % i, 'expires_utc': FUT}); return run(store, text(a), a, holder='w%d' % i)['grade']
def test_CODEX_supp_multiprocess_stale_takeover_exactly_one_winner(tmp_path):
    ck = S._key('272', PSHA); os.makedirs(tmp_path / 'CLAIMS')
    S._create_only(str(tmp_path / 'CLAIMS' / (ck + '.g1.json')), json.dumps({'holder': 'old', 'token': 'old', 'expires_utc': (NOW - datetime.timedelta(minutes=5)).isoformat()}, sort_keys=True).encode())
    with multiprocessing.Pool(6) as p: res = p.map(_tw, [(str(tmp_path), i) for i in range(6)])
    assert res.count('SIGNED_INDEPENDENT') == 1 and len(os.listdir(tmp_path / 'CONSUMED')) == 1 and len(os.listdir(tmp_path / 'SETTLE')) == 1
    assert len([f for f in os.listdir(tmp_path / 'CLAIMS') if f.endswith('.json')]) == 2          # old g1 plus exactly one successor generation
def test_F5_F6_collision_then_clean_retry_after_removal_commits_once(tmp_path):
    os.makedirs(tmp_path / 'RETURNS'); (tmp_path / 'RETURNS' / NAME).write_bytes(b'foreign'); refused(run(tmp_path), 'RETURN_FILE_CONFLICT')
    os.unlink(tmp_path / 'RETURNS' / NAME); assert run(tmp_path)['grade'] == 'SIGNED_INDEPENDENT'
    assert len(os.listdir(tmp_path / 'CONSUMED')) == 1 and len(os.listdir(tmp_path / 'SETTLE')) == 1
def _usurp(store):
    ck = S._key('272', PSHA); S._create_only(os.path.join(store, 'CLAIMS', ck + '.g2.json'), json.dumps({'holder': 'worker-X', 'token': 'tokX', 'expires_utc': FUT}, sort_keys=True).encode())
def test_F6_fence_before_filing_stale_holder_refused(tmp_path):
    real = S.reserve
    def rs(*a, **k): out = real(*a, **k); _usurp(str(tmp_path)); return out
    with mock.patch.object(S, 'reserve', rs): r = run(tmp_path)
    refused(r, 'CLAIM_FENCED'); assert not os.path.exists(tmp_path / 'RETURNS' / NAME) and not os.listdir(tmp_path / 'CONSUMED')
def test_F6_fence_before_commit_stale_holder_refused_after_filing(tmp_path):
    real = S.file_return_create_only
    def fr(store, name, data): out = real(store, name, data); _usurp(store); return out
    with mock.patch.object(S, 'file_return_create_only', fr): r = run(tmp_path)
    refused(r, 'CLAIM_FENCED'); assert not os.listdir(tmp_path / 'CONSUMED') and not os.listdir(tmp_path / 'SETTLE')
