"""F1-F6 regression: every original false accept from the PR79 independent review must be refused; positive control stays valid.
Synthetic ephemeral keys and temp stores only. No network, no provider, no real ledger."""
import base64, copy, datetime, json, os, sys, threading, multiprocessing, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.dirname(__file__))
import test_dispatch_consume as T
import d009_consume_strict as S
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as SER

NOW = datetime.datetime(2026, 12, 14, 6, 0, tzinfo=datetime.timezone.utc)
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
FUND = {'F-OK': {'approved_usd': 1.0}}
def assign(**kw):
    a = {'task_id': '272', 'external_id': 'XID-272', 'register': 'review_queue', 'claim_key': 'CLM-272-1', 'controller_expected_return': 'RETURN_CONTROLLER_X_v1.md',
         'assignment_expected_return': 'MESH_QUEUE/RETURNS/' + NAME, 'role': 'D009_REVIEWER', 'evidence_path': 'P/evidence.json', 'packet_sha256': PSHA,
         'cost_cap': copy.deepcopy(pkt['cost_cap']), 'funding_id': 'F-OK', 'lease': {'holder': 'worker-A', 'token': 'tokA', 'expires_utc': FUT}}
    a.update(kw); return a
def text(a=None, **ov):
    a = a or assign()
    ex = {'reviewer_identity': 'd009-reviewer-1', 'task_id': a['task_id'], 'external_id': a['external_id'], 'claim_key': a['claim_key'], 'controller_expected_return': a['controller_expected_return']}
    ex.update(ov); return T.make(pkt, PSHA, **ex).replace('ed25519:TESTKEY1:', 'ed25519:D009KEY1:')
def run(tmp, t=None, a=None, pb=PB, reg=REG, reviewer='d009-reviewer-1', holder='worker-A', fund=FUND):
    a = a or assign(); return S.verify_strict(NAME, t or text(a), pb, a, reg, str(tmp), reviewer, fund, NOW, holder)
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
    r = run(tmp_path, T.ret(pkt, PSHA, **{'reviewer_identity': 'd009-reviewer-1', 'task_id': '272', 'external_id': 'XID-272', 'claim_key': 'CLM-272-1', 'controller_expected_return': 'RETURN_CONTROLLER_X_v1.md'})); assert r['grade'] == 'UNSIGNED_ADVISORY' and not r['consumable_as_accepted']
    assert run(tmp_path, reg={'keys': []})['grade'] == 'UNSIGNED_ADVISORY'
# F4 cost
def test_F4_funding_and_caps(tmp_path):
    refused(run(tmp_path, fund={}), 'FUNDING_UNKNOWN_OR_INSUFFICIENT'); refused(run(tmp_path, fund={'F-OK': {'approved_usd': 0.5}}), 'FUNDING_UNKNOWN_OR_INSUFFICIENT')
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
    # holder A claimed and reserved, crashed before consume: B cannot take over while lease live, can after expiry; exactly one commit
    ck = S._key('272', PSHA); [os.makedirs(tmp_path / d) for d in ('CLAIMS', 'RESERVE', 'SETTLE', 'CONSUMED')]
    live = {'holder': 'worker-A', 'token': 'tokA', 'expires_utc': FUT}; S._create_only(str(tmp_path / 'CLAIMS' / (ck + '.json')), json.dumps(live, sort_keys=True).encode())
    a = assign(lease={'holder': 'worker-B', 'token': 'tokB', 'expires_utc': FUT}); refused(run(tmp_path, text(a), a, holder='worker-B'), 'CLAIM_HELD_BY_OTHER')
    (tmp_path / 'CLAIMS' / (ck + '.json')).write_text(json.dumps(dict(live, expires_utc=(NOW - datetime.timedelta(minutes=5)).isoformat()), sort_keys=True))
    assert run(tmp_path, text(a), a, holder='worker-B')['grade'] == 'SIGNED_INDEPENDENT' and len(os.listdir(tmp_path / 'CONSUMED')) == 1
def test_F6_lost_ack_retry_by_same_holder_is_idempotent(tmp_path):
    run(tmp_path); r = run(tmp_path); refused(r, 'ALREADY_CONSUMED_IDEMPOTENT'); assert len(os.listdir(tmp_path / 'SETTLE')) == 1

def test_F6_crash_after_commit_before_filing_completes_filing_once(tmp_path):
    run(tmp_path); os.unlink(tmp_path / 'RETURNS' / NAME)      # simulate lost filing after the single commit
    refused(run(tmp_path), 'ALREADY_CONSUMED_IDEMPOTENT'); assert (tmp_path / 'RETURNS' / NAME).exists() and len(os.listdir(tmp_path / 'CONSUMED')) == 1 and len(os.listdir(tmp_path / 'SETTLE')) == 1
