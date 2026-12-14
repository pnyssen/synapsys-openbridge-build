"""D009 challenge dispatch packet builder (CANDIDATE, offline, no network, no writes outside --out).

Builds a packet in the EXISTING lane_v1 shape read by the SC-09 runner Gate Packets node
(route, lane, expected_return, sources[0]=lane profile, sources[1]=core profile, 2..8 sources, 64-hex sha256).
The builder dispatches a FROZEN challenge. It never authors or predicts a verdict, and refuses any
challenge text that carries a builder conclusion. It grants no authority and does not call any provider.
"""
import hashlib, json, re, sys

SHA = re.compile(r'^[a-f0-9]{64}$')
PATH = re.compile(r'^[A-Za-z0-9_/.\-]+$')
PROFILE = re.compile(r'^MESH_QUEUE/KIT/LANES/D0\d\d_LANE_PROFILE_v\d+\.md$')
CORE = re.compile(r'^MESH_QUEUE/KIT/LANES/CORE_D000_D001_D002_PROFILE_v\d+\.md$')
RETURN = re.compile(r'^MESH_QUEUE/RETURNS/RETURN_(D0\d\d)_[A-Z0-9_]+(_v\d+)?\.md$')
# Observed in live Gate Packets node (execution 509623 workflowData, version 60413680): only these lanes pass.
LIVE_GATE_LANES = ('D001', 'D008', 'D011')
# Words that mean the builder is steering or pre-writing the verdict. Challenge text must be neutral.
CONCLUSION = re.compile(r'(?im)^\s*(verdict|position|result|recommended verdict)\s*:|\b(should (pass|fail)|is (approved|safe)|d009 (agrees|confirms))\b')
COST_CEILING_USD = 5.00  # candidate default ceiling; an existing funding window must raise it (not set here)


def sha256_bytes(b): return hashlib.sha256(b).hexdigest()


def canonical(obj): return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


class DispatchRefused(Exception):
    def __init__(self, code, detail=''):
        super().__init__(code + (': ' + detail if detail else ''))
        self.code = code


def source_entry(wm_path, sha, local_bytes=None, attested_by=None):
    """LOCAL_BYTES = builder recomputed the sha from bytes it holds. CONNECTOR_ATTESTED = sha taken from a
    connector read (sp_read_bytes) the builder did not recompute; recorded as such, never upgraded."""
    if not PATH.match(wm_path) or '..' in wm_path: raise DispatchRefused('SOURCE_PATH_INVALID', wm_path)
    if not SHA.match(sha or ''): raise DispatchRefused('SOURCE_SHA_INVALID', wm_path)
    if local_bytes is not None:
        if sha256_bytes(local_bytes) != sha: raise DispatchRefused('SOURCE_HASH_MISMATCH', wm_path)
        how = 'LOCAL_BYTES'
    elif attested_by:
        how = 'CONNECTOR_ATTESTED:' + attested_by
    else:
        raise DispatchRefused('SOURCE_UNVERIFIED', wm_path)
    return {'path': wm_path, 'sha256': sha, 'verification': how}


def build_packet(packet_id, goal, context, subject, challenge_text, profile, core, subjects,
                 expected_return, builder, cost_cap_usd, max_output_tokens, dispatcher_identity):
    if CONCLUSION.search(challenge_text): raise DispatchRefused('BUILDER_CONCLUSION_IN_CHALLENGE')
    if not PROFILE.match(profile['path']) or 'D009_LANE_PROFILE' not in profile['path']:
        raise DispatchRefused('PROFILE_NOT_D009', profile['path'])
    if not CORE.match(core['path']): raise DispatchRefused('CORE_PROFILE_INVALID', core['path'])
    m = RETURN.match(expected_return)
    if not m or m.group(1) != 'D009': raise DispatchRefused('EXPECTED_RETURN_NOT_D009', expected_return)
    if not subjects: raise DispatchRefused('NO_SUBJECT')
    if len(subjects) + 2 > 8: raise DispatchRefused('TOO_MANY_SOURCES')
    paths = [profile['path'], core['path']] + [s['path'] for s in subjects]
    if len(set(paths)) != len(paths): raise DispatchRefused('DUPLICATE_SOURCE')
    if not (0 < cost_cap_usd <= COST_CEILING_USD): raise DispatchRefused('COST_CAP_INVALID', str(cost_cap_usd))
    if not (0 < max_output_tokens <= 16000): raise DispatchRefused('TOKEN_CAP_INVALID')
    if builder['lane'] == 'D009': raise DispatchRefused('BUILDER_IS_D009')
    pkt = {
        'id': packet_id, 'route': 'lane_v1', 'lane': 'D009', 'from': dispatcher_identity,
        'verb': 'assesses', 'goal': goal, 'context': context,
        'sources': [profile, core] + list(subjects),
        'expected_return': expected_return,
        'challenge': {'subject': subject, 'text_sha256': sha256_bytes(challenge_text.encode('utf-8')), 'text': challenge_text},
        'independence': {
            'builder_lane': builder['lane'], 'builder_provider': builder['provider'],
            'required': 'verdict author is not the builder lane; provider recorded in return; same provider = declared, not shown (D009 profile v2)',
            'builder_verdict_authored': False},
        'cost_cap': {'usd': cost_cap_usd, 'max_output_tokens': max_output_tokens, 'funding': 'MUST_CITE_EXISTING_FUNDING_WINDOW_AT_RELEASE'},
        'authority': 'NON_AUTHORISING', 'protected_effect': False,
        'return_must_echo': ['packet_sha256', 'subject_sha256 (one line per subject)'],
    }
    raw = canonical(pkt)
    return pkt, raw, sha256_bytes(raw.encode('utf-8'))


def live_gate(raw, lanes=LIVE_GATE_LANES):
    """Python port of the observed Gate Packets checks (without the HTTP/SharePoint parts). Returns (admitted, reason)."""
    if not raw or '�' in raw or raw[0] == '﻿': return False, 'ENCODING'
    try: p = json.loads(raw)
    except Exception: return False, 'JSON'
    if p.get('route') != 'lane_v1': return False, 'ROUTE'
    lane = str(p.get('lane', ''))
    if lane not in lanes: return False, 'LANE_NOT_ALLOWLISTED'
    m = RETURN.match(str(p.get('expected_return', '')))
    if not m or m.group(1) != lane: return False, 'EXPECTED_RETURN'
    s = p.get('sources')
    if not isinstance(s, list) or not (2 <= len(s) <= 8) or not all(isinstance(x, dict) for x in s): return False, 'SOURCES'
    if not PROFILE.match(str(s[0].get('path'))) or lane + '_LANE_PROFILE' not in s[0]['path']: return False, 'PROFILE'
    if not CORE.match(str(s[1].get('path'))): return False, 'CORE'
    if not all(PATH.match(str(x.get('path', ''))) and SHA.match(str(x.get('sha256', ''))) and '..' not in x['path'] for x in s): return False, 'SOURCE_FIELDS'
    return True, 'ADMITTED'


if __name__ == '__main__':
    print('library module; see tests/ and RUN_EXAMPLES.md')
