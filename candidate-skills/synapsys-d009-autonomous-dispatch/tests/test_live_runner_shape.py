"""Regression: consumer vs the live runner's Build Return shape (workflow pnCEHhZWIDaRfrLe v07412051) plus D007's
D009 delta (PASS/PASS_WITH_CONDITIONS/HOLD/FAIL/INSUFFICIENT_EVIDENCE, 8000 cap). Offline; no live call."""
import os, sys, hashlib, json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest, d009_consume as C
from test_dispatch_consume import packet, REG, sign_final, NAME

@pytest.fixture
def env(tmp_path):
    pkt, raw, psha = packet(); return pkt, psha, str(tmp_path / 'l.jsonl')

def live(pkt, psha, header_pos=False, mismatch=False, cost=True, packet_sha=None, drop_source=False):
    srcs = pkt['sources'][:-1] if drop_source else pkt['sources']
    L = ['# ' + NAME[:-3], '', 'status: LANE_VIEW_COMPLETE', 'lane: D009']
    if header_pos: L.append('position: HOLD')               # current Build Return emits a header position line
    L += ['authority: NON_AUTHORISING_DOMAIN_VIEW', 'configuration: GPC-4', 'processor_provider: OpenAI API',
          'processor_model: gpt-5.5-2026-01-01', 'provider_response_id: chatcmpl-abc12345XYZ',
          'producer_lane: mostly Anthropic Claude (not this lane)', 'engine: n8n Domain Lane Runner v1 (OpenAI), execution 1',
          'filed_at_utc: 2026-12-13T15:00:00Z', 'packet: MESH_QUEUE/INBOX/PKT-X.json sha256 ' + (packet_sha or psha), '',
          '## Source hash checks']
    for s in srcs:
        obs = '0' * 64 if mismatch else s['sha256']
        L.append('- %s expected %s observed %s %s' % (s['path'], s['sha256'], obs, 'MISMATCH' if mismatch else 'MATCH'))
    if cost: L += ['cost_usd: 0.30', 'output_tokens: 6000']   # runtime-supplied per D007 delta (not emitted by live code today)
    L += ['', '## Lane text', '', 'Challenge 1: the checker allows X.', 'position: HOLD']
    return '\n'.join(L) + '\n'

def test_live_shape_with_runtime_fields_is_advisory_not_rejected(env):
    pkt, psha, led = env; r = C.verify(NAME, live(pkt, psha), pkt, psha, REG, led)
    assert r['grade'] == 'UNSIGNED_ADVISORY' and r['reasons'] == [] and not r['consumable_as_accepted']

def test_live_shape_signed_is_consumable(env):
    pkt, psha, led = env; r = C.verify(NAME, sign_final(live(pkt, psha)), pkt, psha, REG, led)
    assert r['grade'] == 'SIGNED_INDEPENDENT'

def test_header_plus_final_position_rejected(env):
    pkt, psha, led = env; r = C.verify(NAME, live(pkt, psha, header_pos=True), pkt, psha, REG, led)
    assert r['grade'] == 'REJECTED' and 'POSITION_LINE_MISSING_OR_INVALID' in r['reasons']

def test_source_mismatch_rejected(env):
    pkt, psha, led = env; r = C.verify(NAME, live(pkt, psha, mismatch=True), pkt, psha, REG, led)
    assert 'SUBJECT_BINDING_FAILED' in r['reasons']

def test_missing_source_check_rejected(env):
    pkt, psha, led = env; r = C.verify(NAME, live(pkt, psha, drop_source=True), pkt, psha, REG, led)
    assert 'SUBJECT_BINDING_FAILED' in r['reasons']

def test_wrong_packet_echo_rejected(env):
    pkt, psha, led = env; r = C.verify(NAME, live(pkt, psha, packet_sha='1' * 64), pkt, psha, REG, led)
    assert 'PACKET_BINDING_FAILED' in r['reasons']

def test_no_cost_rejected(env):
    pkt, psha, led = env; r = C.verify(NAME, live(pkt, psha, cost=False), pkt, psha, REG, led)
    assert 'COST_NOT_REPORTED' in r['reasons']

def test_all_three_first_packets_match_d007_contract_fields():
    base = os.path.join(os.path.dirname(__file__), '..', 'out')
    for n in sorted(os.listdir(base)):
        p = json.load(open(os.path.join(base, n))); ch = p['challenge']
        assert p['route'] == 'lane_v1' and p['authority'] == 'NON_AUTHORISING' and p['protected_effect'] is False
        assert hashlib.sha256(ch['text'].encode()).hexdigest() == ch['text_sha256'] and 0 < len(ch['text']) <= 60000
        assert p['independence']['builder_lane'].upper() != 'D009' and p['independence']['builder_verdict_authored'] is False
        assert 0 < p['cost_cap']['usd'] <= 1 and 0 < p['cost_cap']['max_output_tokens'] <= 8000 and len(p['sources']) >= 3
        assert p['expected_return'].startswith('MESH_QUEUE/RETURNS/RETURN_D009_')


@pytest.mark.parametrize('cost_line,token_line,reason', [
    ('cost_usd: -0.10', 'output_tokens: 6000', 'COST_NOT_REPORTED'),
    ('cost_usd: 0.30\ncost_usd: 0.90', 'output_tokens: 6000', 'COST_NOT_REPORTED'),
    ('cost_usd: 0.30', 'output_tokens: 6000\noutput_tokens: 7000', 'COST_NOT_REPORTED'),
    ('cost_usd: NaN', 'output_tokens: 6000', 'COST_NOT_REPORTED'),
    ('cost_usd: Infinity', 'output_tokens: 6000', 'COST_NOT_REPORTED'),
    ('cost_usd: 0.30', 'output_tokens: -1', 'COST_NOT_REPORTED'),
    ('cost_usd: 0.30', 'output_tokens: 6000.0', 'COST_NOT_REPORTED'),
    ('cost_usd: 1.000001', 'output_tokens: 6000', 'COST_OVER_CAP'),
    ('cost_usd: 0.30', 'output_tokens: 8001', 'COST_OVER_CAP'),
])
def test_signed_malformed_or_over_cap_cost_refused(env, cost_line, token_line, reason):
    pkt, psha, led = env
    text = live(pkt, psha).replace('cost_usd: 0.30', cost_line).replace('output_tokens: 6000', token_line)
    result = C.verify(NAME, sign_final(text), pkt, psha, REG, led)
    assert result['grade'] == 'REJECTED' and reason in result['reasons']
    assert not result['consumable_as_accepted'] and not os.path.exists(led)

def test_signed_exact_cap_boundary(env):
    pkt, psha, led = env
    text = live(pkt, psha).replace('cost_usd: 0.30', 'cost_usd: 1.000000').replace('output_tokens: 6000', 'output_tokens: 8000')
    result = C.verify(NAME, sign_final(text), pkt, psha, REG, led)
    assert result['grade'] == 'SIGNED_INDEPENDENT'
