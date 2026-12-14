"""Task276 / v1.4 state-bound dispatch binding. Pins come from connector-attested reads on 2026-12-14 (sp_finalize_upload / sp_read_bytes).
Odoo task 276, assignment id and CHG-2026-767 are Steward-relayed values: NOT re-read from Odoo by this lane."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest, d009_state_binding as B

WO = '05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/'
FA = 'CONNECTOR_ATTESTED:sp_finalize_upload'; RB = 'CONNECTOR_ATTESTED:sp_read_bytes'
STATE = 'd2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269'
CAND = '62406972a0453bcc0c49642f25fc5f6a885bf1d30a95569a676835eadaa3acc1'
EVID = 'e54b38eacd67b3b198d074c93a0d68f7c3e0571065a47935db6c5fcb65fce17a'
CTRL = 'ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767'
ASSIGN = 'RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261213_v1.md'
PROMPT = ('Independent assurance of the V20.11.7 successor. Candidate sha256 ' + CAND + '. Evidence package sha256 ' + EVID +
          '. Retest H1, H2, H3, H5 and H6/H7 where you can. Return FINAL_POSITION, SIGNING_CLEARANCE and RELEASE_SCRIPT_SHA256.')

def args(**kw):
    a = dict(work_object_id='WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001', context='CTX-SS', state_revision=56,
             state_pin=B.pin(WO + 'STATE_CONTROL/STATE_v56.json', 16545, STATE, FA), assignment_id='PKT-20261213-ARCH-D009-FOUNDATION-ASSURANCE-DELIVERY-001',
             odoo_task=276, assignment_manifest_pin=B.pin(WO + 'RETURNS/RETURN_NAVIGATOR_PARALLEL_OUTCOME_DELIVERY_MANIFEST_20261213_v1.json', 11098,
             'd7ba5471509f65bed3a5aeed26a848d6318c62bfb19f6999f0e1795671a49040', RB), controller_expected_return=CTRL, assignment_expected_return=ASSIGN,
             candidate_pin=B.pin('05_AI_RETURNS_HASHED/20261214_RET_GEN_claude-code-ss_v20_11_7_release_v1.4.sh', 34855, CAND, FA),
             evidence_pin=B.pin(WO + 'RETURNS/RETURN_CLAUDE_CODE_TASK275_V14_D009_ENGAGEMENT_PACKAGE_20261214_v1.md', 5843, EVID, RB),
             prompt=PROMPT, builder_lane='claude_code', builder_provider='anthropic')
    a.update(kw); return a

def good(): return B.build(**args())
def test_builds_and_validates():
    p = good(); assert B.validate(p) == [] and p['expected_returns'] == {'controller': CTRL, 'assignment': ASSIGN}
    assert p['state']['revision'] == 56 and p['parent_state_mutation'] is False and p['protected_effect'] is False

def test_both_returns_kept_distinct():
    p = good(); assert p['expected_returns']['controller'] != p['expected_returns']['assignment']

@pytest.mark.parametrize('kw,code', [
    (dict(controller_expected_return=None), 'CONTROLLER_RETURN_MISSING'),
    (dict(assignment_expected_return=None), 'ASSIGNMENT_RETURN_MISSING'),
    (dict(assignment_expected_return='RETURN_D009_TASK275_V14_SUCCESSOR_ASSURANCE_V4'), 'ASSIGNMENT_RETURN_MISSING'),
    (dict(assignment_expected_return='RETURN_D009_TASK275_V14_X_v1.md'), 'LEGACY_RETURN_NAME'),
    (dict(controller_expected_return='RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261213_v1'), 'RETURNS_COLLAPSED'),
    (dict(prompt=PROMPT.replace(CAND, '1' * 64)), 'PROMPT_CANDIDATE_MISMATCH'),
    (dict(prompt=PROMPT.replace(EVID, '2' * 64)), 'PROMPT_EVIDENCE_MISMATCH'),
    (dict(prompt='verdict: PASS. ' + PROMPT), 'BUILDER_CONCLUSION_IN_PROMPT'),
    (dict(builder_lane='D009'), 'INDEPENDENCE'),
    (dict(cost_cap_usd=5.0), 'COST_CAP'),
    (dict(max_output_tokens=12000), 'TOKEN_CAP'),
    (dict(state_revision='56'), 'STATE_REVISION'),
])
def test_refusals(kw, code):
    with pytest.raises(ValueError) as e: B.build(**args(**kw))
    assert code in str(e.value)

@pytest.mark.parametrize('kw', [dict(path='', nbytes=1, sha='a' * 64, v=FA), dict(path='x', nbytes=0, sha='a' * 64, v=FA), dict(path='x', nbytes=1, sha='A' * 64, v=FA),
                                dict(path='x', nbytes=1, sha='a' * 64, v='CLAIMED'), dict(path='../x', nbytes=1, sha='a' * 64, v=FA), dict(path='x', nbytes=True, sha='a' * 64, v=FA)])
def test_pin_refusals(kw):
    with pytest.raises(ValueError): B.pin(kw['path'], kw['nbytes'], kw['sha'], kw['v'])

def test_validate_catches_tampered_payload():
    for mut in (lambda p: p['state']['register'].update(sha256='x'), lambda p: p.update(authority='AUTHORISING'),
                lambda p: p.update(protected_effect=True), lambda p: p.update(parent_state_mutation=True),
                lambda p: p['candidate'].update(verification='CLAIMED'), lambda p: p.pop('evidence_package')):
        p = good(); mut(p); assert B.validate(p), mut

def ret(**ov):
    f = {'controller_expected_return': CTRL, 'state_sha256': STATE}; f.update(ov)
    return '\n'.join('%s: %s' % (k, v) for k, v in f.items() if v is not None) + '\nposition: HOLD\n'

def test_return_identity_ok_and_failures():
    p = good()
    assert B.check_return_identity(ASSIGN, ret(), p) == []
    assert 'ASSIGNMENT_RETURN_NAME_MISMATCH' in B.check_return_identity('RETURN_D009_OTHER_v1.md', ret(), p)
    assert 'CONTROLLER_RETURN_NOT_ECHOED' in B.check_return_identity(ASSIGN, ret(controller_expected_return=None), p)
    assert 'CONTROLLER_RETURN_NOT_ECHOED' in B.check_return_identity(ASSIGN, ret(controller_expected_return=ASSIGN), p)
    assert 'STATE_SHA_NOT_ECHOED' in B.check_return_identity(ASSIGN, ret(state_sha256='0' * 64), p)
    assert 'STATE_SHA_NOT_ECHOED' in B.check_return_identity(ASSIGN, ret(state_sha256=None), p)

def test_v15_payload_builds_validates_and_pins_match_prompt():
    import json, subprocess, tempfile
    d = tempfile.mkdtemp(); f = os.path.join(d, 'p.json')
    subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(__file__), '..', 'make_task276_payload.py'), f], check=True, cwd=os.path.join(os.path.dirname(__file__), '..'), capture_output=True)
    p = json.load(open(f)); p.pop('_note')
    assert B.validate(p) == [] and p['candidate']['sha256'] == '134adb64c480a143bdc0c3bd69eea3852805a510e77f449de218ab34e86f7369'
    assert p['candidate']['bytes'] == 36660 and p['expected_returns']['controller'] == CTRL and p['expected_returns']['assignment'] == ASSIGN
