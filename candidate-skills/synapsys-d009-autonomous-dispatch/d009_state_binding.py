"""D009 state-bound dispatch payload builder + return-identity check (CANDIDATE, offline). Builds/validates; never authors a verdict.

Binds an exact-state D009 assurance dispatch to: the Architecture state register (revision + sha256 + bytes), the Odoo task
assignment, BOTH expected-return identities (controller decision and assignment return, kept distinct, never collapsed),
and structured pins for the candidate and evidence package. Pins must equal the hashes quoted in the prompt text.
Hash verification is attested by the caller (connector sp_finalize_upload / sp_read_bytes); this module never reads Working Memory.
"""
import re
from d009_dispatch import CONCLUSION

SHA = re.compile(r'^[a-f0-9]{64}$')
ASSIGN_RET = re.compile(r'^RETURN_D009_[A-Z0-9_]+_v\d+\.md$')
CONTROLLER_RET = re.compile(r'^[A-Za-z0-9_-]+$')
ATTEST = ('CONNECTOR_ATTESTED:sp_finalize_upload', 'CONNECTOR_ATTESTED:sp_read_bytes', 'LOCAL_BYTES')


def pin(path, nbytes, sha, verification):
    if not (isinstance(path, str) and path and '..' not in path): raise ValueError('PIN_PATH')
    if not (isinstance(nbytes, int) and not isinstance(nbytes, bool) and nbytes > 0): raise ValueError('PIN_BYTES')
    if not SHA.match(sha or ''): raise ValueError('PIN_SHA')
    if verification not in ATTEST: raise ValueError('PIN_UNVERIFIED')
    return {'path': path, 'bytes': nbytes, 'sha256': sha, 'verification': verification}


def build(*, work_object_id, context, state_revision, state_pin, assignment_id, odoo_task, assignment_manifest_pin,
          controller_expected_return, assignment_expected_return, candidate_pin, evidence_pin, prompt,
          builder_lane, builder_provider, cost_cap_usd=1.0, max_output_tokens=8000):
    p = {'control_marker': 'D009_EXACT_STATE_ASSURANCE_v1', 'work_object_id': work_object_id, 'context': context,
         'state': {'revision': state_revision, 'register': state_pin},
         'assignment': {'odoo_task': odoo_task, 'id': assignment_id, 'manifest': assignment_manifest_pin},
         'expected_returns': {'controller': controller_expected_return, 'assignment': assignment_expected_return},
         'candidate': candidate_pin, 'evidence_package': evidence_pin, 'prompt': prompt,
         'independence': {'builder_lane': builder_lane, 'builder_provider': builder_provider, 'builder_verdict_authored': False},
         'cost_cap': {'usd': cost_cap_usd, 'max_output_tokens': max_output_tokens},
         'authority': 'NON_AUTHORISING', 'protected_effect': False, 'parent_state_mutation': False}
    bad = validate(p)
    if bad: raise ValueError(','.join(bad))
    return p


def validate(p):
    why = []
    try:
        if p.get('control_marker') != 'D009_EXACT_STATE_ASSURANCE_v1': why.append('MARKER')
        if p.get('authority') != 'NON_AUTHORISING' or p.get('protected_effect') is not False or p.get('parent_state_mutation') is not False: why.append('AUTHORITY_OR_EFFECT')
        st = p.get('state') or {}
        if not isinstance(st.get('revision'), int) or isinstance(st.get('revision'), bool): why.append('STATE_REVISION')
        for k, nm in (((st.get('register') or {}), 'STATE_REGISTER_PIN'), (p.get('candidate') or {}, 'CANDIDATE_PIN'),
                      (p.get('evidence_package') or {}, 'EVIDENCE_PIN'), ((p.get('assignment') or {}).get('manifest') or {}, 'MANIFEST_PIN')):
            try: pin(k.get('path'), k.get('bytes'), k.get('sha256'), k.get('verification'))
            except (ValueError, AttributeError): why.append(nm)
        a = p.get('assignment') or {}
        if not (isinstance(a.get('odoo_task'), int) and a.get('id')): why.append('ASSIGNMENT')
        er = p.get('expected_returns') or {}
        c, r = er.get('controller'), er.get('assignment')
        if not (isinstance(c, str) and CONTROLLER_RET.match(c)): why.append('CONTROLLER_RETURN_MISSING')
        if not (isinstance(r, str) and ASSIGN_RET.match(r)): why.append('ASSIGNMENT_RETURN_MISSING')
        if c and r and (c == r or c == r.replace('.md', '')): why.append('RETURNS_COLLAPSED')
        if isinstance(r, str) and 'TASK275' in r.upper(): why.append('LEGACY_RETURN_NAME')
        txt = p.get('prompt') or ''
        if not txt: why.append('PROMPT_MISSING')
        for k, nm in ((p.get('candidate') or {}, 'PROMPT_CANDIDATE_MISMATCH'), (p.get('evidence_package') or {}, 'PROMPT_EVIDENCE_MISMATCH')):
            if k.get('sha256') and k['sha256'] not in txt: why.append(nm)
        if CONCLUSION.search(txt): why.append('BUILDER_CONCLUSION_IN_PROMPT')
        ind = p.get('independence') or {}
        if str(ind.get('builder_lane', '')).upper() in ('', 'D009') or ind.get('builder_verdict_authored') is not False: why.append('INDEPENDENCE')
        cap = p.get('cost_cap') or {}
        if not (isinstance(cap.get('usd'), (int, float)) and 0 < cap['usd'] <= 1): why.append('COST_CAP')
        if not (isinstance(cap.get('max_output_tokens'), int) and 0 < cap['max_output_tokens'] <= 8000): why.append('TOKEN_CAP')
    except (AttributeError, TypeError): why.append('MALFORMED')
    return sorted(set(why))


def check_return_identity(return_name, text, payload):
    """File name must be the assignment return; controller decision identity must be echoed, not substituted."""
    why = []
    er = payload['expected_returns']
    if return_name != er['assignment']: why.append('ASSIGNMENT_RETURN_NAME_MISMATCH')
    lines = [l.strip() for l in text.split('\n')]
    got = [l.split(':', 1)[1].strip() for l in lines if re.match(r'^controller_expected_return\s*:', l, re.I)]
    if got != [er['controller']]: why.append('CONTROLLER_RETURN_NOT_ECHOED')
    sh = [l.split(':', 1)[1].strip() for l in lines if re.match(r'^state_sha256\s*:', l, re.I)]
    if sh != [payload['state']['register']['sha256']]: why.append('STATE_SHA_NOT_ECHOED')
    return why
