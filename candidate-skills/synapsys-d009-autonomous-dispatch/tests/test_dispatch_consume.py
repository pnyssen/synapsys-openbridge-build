import base64, datetime, json, os, sys, hashlib, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import d009_dispatch as D, d009_consume as C
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as S

FX = os.path.join(os.path.dirname(__file__), '..', 'fixtures')
rd = lambda n: open(os.path.join(FX, n), 'rb').read()
PROF = rd('D009_LANE_PROFILE_v2.md'); BRIEF = rd('D009_CHALLENGE_BRIEF_CHG127_TASK265_NATIVE_INFRASTRUCTURE_20261212_v1.md')
CORE_SHA = 'edb383d21526419735b55979961bc51f06b8bf470039b0910c47cb036b3bf07a'  # connector-attested (sp_read_bytes), bytes not held locally
V20_SHA = '8c1e4e384baec643aba0b47d36aaac5269b6afab8f8756919aa93f984723c81e'   # connector-attested
LP = 'MESH_QUEUE/KIT/LANES/'
NEUTRAL = 'Find what is wrong, weak or unproven in the subject. Separate verified, inferred and unknown. Record dissent.'

def packet(subjects=None, text=NEUTRAL, **kw):
    prof = D.source_entry(LP + 'D009_LANE_PROFILE_v2.md', D.sha256_bytes(PROF), local_bytes=PROF)
    core = D.source_entry(LP + 'CORE_D000_D001_D002_PROFILE_v1.md', CORE_SHA, attested_by='sp_read_bytes')
    subs = subjects or [D.source_entry('05_AI_RETURNS_HASHED/D009_CHALLENGE_BRIEF_CHG127_TASK265_NATIVE_INFRASTRUCTURE_20261212_v1.md', D.sha256_bytes(BRIEF), local_bytes=BRIEF)]
    a = dict(packet_id='PKT-TEST-D009-001', goal='D009 independent challenge', context='CTX-SS', subject='chg127-brief', challenge_text=text,
             profile=prof, core=core, subjects=subs, expected_return='MESH_QUEUE/RETURNS/RETURN_D009_CHG127_BRIEF_CHALLENGE_20261212_v1.md',
             builder={'lane': 'claude_code', 'provider': 'anthropic'}, cost_cap_usd=1.0, max_output_tokens=8000, dispatcher_identity='claude_code (dispatch only)')
    a.update(kw); return D.build_packet(**a)

KEY = Ed25519PrivateKey.generate()   # SYNTHETIC TEST KEY. Not D009's, not a secret, never registered anywhere.
PUB = base64.b64encode(KEY.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode()
REG = {'keys': [{'key_id': 'TESTKEY1', 'alg': 'ed25519', 'pub_b64': PUB, 'role': 'D009_ACCEPTOR', 'registered_by': 'D007(test)', 'not_after': '2099-01-01T00:00:00+00:00'}]}
NAME = 'RETURN_D009_CHG127_BRIEF_CHALLENGE_20261212_v1.md'

def ret(pkt, psha, sign=False, **ov):
    f = {'status': 'LANE_VIEW_COMPLETE', 'lane': 'D009', 'authority': 'NON_AUTHORISING_DOMAIN_VIEW', 'processor_provider': 'OpenAI API',
         'processor_model': 'gpt-5', 'provider_response_id': 'resp_abcdef123456', 'producer_lane': 'D009 seat session', 'packet_sha256': psha,
         'cost_usd': '0.40', 'output_tokens': '3000'}
    f.update(ov)
    L = ['# ' + NAME[:-3]] + [f'{k}: {v}' for k, v in f.items() if v is not None]
    for s in pkt['sources'][2:]: L.append('subject_sha256: %s %s' % (s['path'], s['sha256']))
    L += ['', 'Challenge 1: the checker allows X.', 'position: HOLD']
    t = '\n'.join(L) + '\n'
    return t

def sign_final(t):
    body = '\n'.join(l for l in t.split('\n') if not l.startswith('signature:'))
    # body bytes must equal signing_body(final text) => sign the text with the signature line removed
    sg = base64.b64encode(KEY.sign(body.encode())).decode()
    return t.replace('status:', 'signature: ed25519:TESTKEY1:%s\nstatus:' % sg, 1)

def make(pkt, psha, **ov):
    t = ret(pkt, psha, sign=False, **ov); return sign_final(t)

@pytest.fixture
def env(tmp_path):
    pkt, raw, psha = packet(); return pkt, psha, str(tmp_path / 'ledger.jsonl')

# ---- dispatch: positive and negative
def test_packet_deterministic_and_hash():
    a = packet(); b = packet(); assert a[2] == b[2] and D.sha256_bytes(a[1].encode()) == a[2]
def test_live_gate_refuses_D009_today_and_admits_when_allowlisted():
    pkt, raw, _ = packet()
    ok, why = D.live_gate(raw); assert not ok and why == 'LANE_NOT_ALLOWLISTED'   # the observed irreducible admission gap
    ok, why = D.live_gate(raw, lanes=('D001', 'D008', 'D009', 'D011')); assert ok, why   # shape otherwise conforms to lane_v1
def test_negative_gate_shapes():
    pkt, raw, _ = packet(); L = ('D009',)
    for mut, code in [(lambda p: p.update(route='x'), 'ROUTE'), (lambda p: p.update(expected_return='MESH_QUEUE/RETURNS/RETURN_D001_X.md'), 'EXPECTED_RETURN'),
                      (lambda p: p['sources'].pop(0), 'PROFILE'), (lambda p: p['sources'][2].update(sha256='zz'), 'SOURCE_FIELDS'),
                      (lambda p: p['sources'][2].update(path='a/../b'), 'SOURCE_FIELDS'), (lambda p: p.update(sources=p['sources'][:1]), 'SOURCES')]:
        q = json.loads(raw); mut(q); ok, why = D.live_gate(json.dumps(q), lanes=L); assert not ok, code
def test_refuse_hash_mismatch():
    with pytest.raises(D.DispatchRefused) as e: D.source_entry('X/y.md', '0' * 64, local_bytes=b'abc'); assert e.value.code == 'SOURCE_HASH_MISMATCH'
def test_refuse_unverified_source():
    with pytest.raises(D.DispatchRefused) as e: D.source_entry('X/y.md', 'a' * 64)
    assert e.value.code == 'SOURCE_UNVERIFIED'
@pytest.mark.parametrize('txt', ['verdict: PASS', 'position: FAIL', 'The design is approved by Claude.', 'D009 confirms the table is fine.'])
def test_refuse_builder_conclusion(txt):
    with pytest.raises(D.DispatchRefused) as e: packet(text=NEUTRAL + '\n' + txt)
    assert e.value.code == 'BUILDER_CONCLUSION_IN_CHALLENGE'
def test_refuse_cost_cap_and_ceiling():
    for c in (0, -1, 50): 
        with pytest.raises(D.DispatchRefused): packet(cost_cap_usd=c)
def test_refuse_wrong_return_lane_and_builder_is_d009():
    with pytest.raises(D.DispatchRefused): packet(expected_return='MESH_QUEUE/RETURNS/RETURN_D001_X_v1.md')
    with pytest.raises(D.DispatchRefused): packet(builder={'lane': 'D009', 'provider': 'x'})
def test_refuse_duplicate_and_too_many_sources():
    s = D.source_entry('A/b.md', 'a' * 64, attested_by='t')
    with pytest.raises(D.DispatchRefused): packet(subjects=[s, s])
    with pytest.raises(D.DispatchRefused): packet(subjects=[D.source_entry('A/%d.md' % i, 'a' * 64, attested_by='t') for i in range(7)])
def test_both_first_targets_build():
    v20 = D.source_entry('05_AI_RETURNS_HASHED/20261212_RET_GEN_claude-code-v20-27-verbs-x-signal-benefits-realisation_v0.1.md', V20_SHA, attested_by='sp_read_bytes')
    pkt, raw, _ = packet(subjects=[v20], expected_return='MESH_QUEUE/RETURNS/RETURN_D009_V20_27X3_CHALLENGE_20261212_v1.md')
    assert pkt['sources'][2]['verification'].startswith('CONNECTOR_ATTESTED') and not pkt['protected_effect'] and pkt['independence']['builder_verdict_authored'] is False

# ---- consume: positive
def test_signed_valid_is_consumable_and_records_only(env):
    pkt, psha, led = env; r = C.verify(NAME, make(pkt, psha), pkt, psha, REG, led)
    assert r['grade'] == 'SIGNED_INDEPENDENT' and r['independence'] == 'PROVIDER_INDEPENDENT' and r['position'] == 'HOLD' and r['consumable_as_accepted']
    assert 'NONE' in r['effects']
def test_same_provider_is_declared_not_shown(env):
    pkt, psha, led = env; r = C.verify(NAME, make(pkt, psha, processor_provider='anthropic'), pkt, psha, REG, led)
    assert r['grade'] == 'SIGNED_INDEPENDENT' and r['independence'] == 'SAME_PROVIDER_DECLARED_NOT_SHOWN'
def test_unsigned_is_advisory_not_consumable(env):
    pkt, psha, led = env; r = C.verify(NAME, ret(pkt, psha, sign=False), pkt, psha, REG, led)
    assert r['grade'] == 'UNSIGNED_ADVISORY' and not r['consumable_as_accepted'] and r['signature'] == 'SIGNATURE_MISSING' and not os.path.exists(led)
# ---- consume: negatives
def bad(env, code, **ov):
    pkt, psha, led = env; r = C.verify(ov.pop('name', NAME), ov.pop('text', None) or make(pkt, psha, **ov), pkt, psha, ov.pop('reg', REG), led)
    assert r['grade'] == 'REJECTED' and code in r['reasons'], r; assert not r['consumable_as_accepted']
def test_wrong_name(env): bad(env, 'NAME_MISMATCH', name='RETURN_D009_OTHER_v1.md')
def test_status_incomplete(env): bad(env, 'STATUS_NOT_COMPLETE', status='LANE_VIEW_NOT_REVIEWED')
def test_wrong_lane(env): bad(env, 'LANE_NOT_D009', lane='D001')
def test_builder_producer(env): bad(env, 'PRODUCER_IS_BUILDER', producer_lane='claude_code self')
def test_producer_missing(env): bad(env, 'PRODUCER_MISSING', producer_lane=None)
def test_bad_response_id(env): bad(env, 'PROVIDER_RESPONSE_ID_INVALID', provider_response_id='x')
def test_authority_field(env): bad(env, 'AUTHORITY_NOT_NON_AUTHORISING', authority='AUTHORISING')
def test_packet_binding(env): bad(env, 'PACKET_BINDING_FAILED', packet_sha256='0' * 64)
def test_cost_over_cap(env): bad(env, 'COST_OVER_CAP', cost_usd='9.0')
def test_tokens_over_cap(env): bad(env, 'COST_OVER_CAP', output_tokens='99999')
def test_cost_missing(env): bad(env, 'COST_NOT_REPORTED', cost_usd=None)
def test_subject_binding_missing_and_wrong(env):
    pkt, psha, led = env; t = make(pkt, psha)
    for tt in (t.replace('subject_sha256', 'x_sha256'), t.replace(pkt['sources'][2]['sha256'], 'f' * 64)):
        r = C.verify(NAME, tt, pkt, psha, REG, led); assert 'SUBJECT_BINDING_FAILED' in r['reasons']
def test_authority_leakage(env):
    pkt, psha, led = env; t = make(pkt, psha).replace('Challenge 1:', 'Release: authorised\nChallenge 1:')
    assert 'AUTHORITY_LEAKAGE' in C.verify(NAME, t, pkt, psha, REG, led)['reasons']
def test_position_invalid_or_duplicate(env):
    pkt, psha, led = env; t = make(pkt, psha)
    assert 'POSITION_LINE_MISSING_OR_INVALID' in C.verify(NAME, t.replace('position: HOLD', 'position: APPROVED'), pkt, psha, REG, led)['reasons']
    assert 'POSITION_LINE_MISSING_OR_INVALID' in C.verify(NAME, t.replace('Challenge 1', 'position: PASS\nChallenge 1'), pkt, psha, REG, led)['reasons']
def test_tampered_body_breaks_signature(env):
    pkt, psha, led = env; t = make(pkt, psha).replace('allows X', 'allows Y')
    r = C.verify(NAME, t, pkt, psha, REG, led); assert r['signature'] == 'SIGNATURE_INVALID' and r['grade'] == 'UNSIGNED_ADVISORY' and not r['consumable_as_accepted']
def test_unregistered_wrong_role_expired_revoked_key(env):
    pkt, psha, led = env; t = make(pkt, psha)
    cases = [({'keys': []}, 'KEY_NOT_REGISTERED'), ({'keys': [dict(REG['keys'][0], role='OTHER')]}, 'KEY_ROLE_NOT_D009_ACCEPTOR'),
             ({'keys': [dict(REG['keys'][0], not_after='2020-01-01T00:00:00+00:00')]}, 'KEY_REVOKED_OR_EXPIRED'), ({'keys': [dict(REG['keys'][0], revoked=True)]}, 'KEY_REVOKED_OR_EXPIRED')]
    for reg, state in cases:
        r = C.verify(NAME, t, pkt, psha, reg, led); assert r['signature'] == state and not r['consumable_as_accepted']
def test_attacker_key_registered_nowhere(env):
    pkt, psha, led = env; other = Ed25519PrivateKey.generate(); t = make(pkt, psha)
    t = t.replace(t.split('signature: ed25519:TESTKEY1:')[1].split('\n')[0], base64.b64encode(other.sign(C.signing_body(t))).decode())
    assert C.verify(NAME, t, pkt, psha, REG, led)['signature'] == 'SIGNATURE_INVALID'
def test_replay_and_second_verdict_refused(env):
    pkt, psha, led = env; t = make(pkt, psha); assert C.verify(NAME, t, pkt, psha, REG, led)['grade'] == 'SIGNED_INDEPENDENT'
    assert 'ALREADY_CONSUMED' in C.verify(NAME, t, pkt, psha, REG, led)['reasons']
    t2 = make(pkt, psha, provider_response_id='resp_other99999'); assert 'ALREADY_CONSUMED' in C.verify(NAME, t2, pkt, psha, REG, led)['reasons']
def test_bom_and_replacement_char(env):
    pkt, psha, led = env; t = make(pkt, psha)
    assert 'ENCODING' in C.verify(NAME, '﻿' + t, pkt, psha, REG, led)['reasons']
    assert 'ENCODING' in C.verify(NAME, t + '�', pkt, psha, REG, led)['reasons']
