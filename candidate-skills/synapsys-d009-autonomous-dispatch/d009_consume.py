"""D009 return verifier / consumer (CANDIDATE, offline). Verifies, never authors. Fail-closed.

Grades: SIGNED_INDEPENDENT (consumable as a D009 verdict record), UNSIGNED_ADVISORY (content valid, no registered
key signature: NOT consumable as accepted), REJECTED. A consumed verdict is a record only: it moves no PPV, Benefit,
Asset, release or canon. Consumption is recorded once per return hash in an append-only ledger.
"""
import base64, hashlib, json, os, re, datetime
from decimal import Decimal, InvalidOperation
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

POSITIONS = ('PASS_WITH_CONDITIONS', 'PASS', 'HOLD', 'FAIL', 'INSUFFICIENT_EVIDENCE')
BUILDER_PRODUCERS = ('claude_code',)
LEAK = re.compile(r'(?im)^\s*(release(d)?|ppv|benefit|asset|canon|realised)\s*:\s*(authori[sz]ed|promoted|verified|observed|adopted|released)\b|\bis (hereby )?(approved|released|adopted)\b')
RID = re.compile(r'^[A-Za-z0-9_-]{8,200}$')
SHA = re.compile(r'^[a-f0-9]{64}$')


def sha256_bytes(b): return hashlib.sha256(b).hexdigest()


def _field(lines, name):
    vals = [l.split(':', 1)[1].strip() for l in lines if re.match(r'^' + re.escape(name) + r'\s*:', l, re.I)]
    return vals


def signing_body(text):
    return '\n'.join(l for l in text.split('\n') if not re.match(r'^signature\s*:', l, re.I)).encode('utf-8')


def validate_cost(costs,tokens,cap):
    if len(costs)!=1 or len(tokens)!=1: return 'COST_NOT_REPORTED'
    if not re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.[0-9]{1,6})?',costs[0]) or not re.fullmatch(r'(?:0|[1-9][0-9]*)',tokens[0]): return 'COST_NOT_REPORTED'
    try:
        cost=Decimal(costs[0]); toks=int(tokens[0]); ceiling=Decimal(str(cap['usd'])); output_cap=cap['max_output_tokens']
        if not ceiling.is_finite() or ceiling<0 or type(output_cap) is not int or output_cap<0: return 'COST_NOT_REPORTED'
        if cost>ceiling or toks>output_cap: return 'COST_OVER_CAP'
    except (ValueError,InvalidOperation,KeyError,TypeError): return 'COST_NOT_REPORTED'
    return None

def verify(return_name, text, packet, packet_sha, registry, ledger_path, now=None):
    why = []
    now = now or datetime.datetime.now(datetime.timezone.utc)
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    exp = packet['expected_return'].split('/')[-1]
    if return_name != exp: why.append('NAME_MISMATCH')
    if '�' in text or text.startswith('﻿'): why.append('ENCODING')
    st = _field(lines, 'status')
    if st != ['LANE_VIEW_COMPLETE']: why.append('STATUS_NOT_COMPLETE')
    if _field(lines, 'lane') != ['D009']: why.append('LANE_NOT_D009')
    pos_lines = [l for l in lines if re.match(r'^position\s*:', l, re.I)]
    m = re.match(r'^position\s*:\s*([A-Z_]+)$', lines[-1], re.I) if lines else None
    position = m.group(1).upper() if m else None
    if not (m and len(pos_lines) == 1 and position in POSITIONS): why.append('POSITION_LINE_MISSING_OR_INVALID'); position = None
    if _field(lines, 'authority') != ['NON_AUTHORISING_DOMAIN_VIEW']: why.append('AUTHORITY_NOT_NON_AUTHORISING')
    if LEAK.search(text): why.append('AUTHORITY_LEAKAGE')
    prod = _field(lines, 'producer_lane')
    prod_id = prod[0].split()[0].lower() if prod else ''
    if not prod: why.append('PRODUCER_MISSING')
    if prod_id in BUILDER_PRODUCERS or prod_id == packet['independence']['builder_lane'].lower(): why.append('PRODUCER_IS_BUILDER')
    rid = _field(lines, 'provider_response_id')
    if len(rid) != 1 or not RID.match(rid[0]): why.append('PROVIDER_RESPONSE_ID_INVALID')
    provider = (_field(lines, 'processor_provider') or [''])[0]
    if not provider or not _field(lines, 'processor_model'): why.append('PROVIDER_OR_MODEL_MISSING')
    # binding to the frozen challenge
    # live runner echo (Build Return): `packet: <path> sha256 <sha>` is accepted as an equivalent packet echo
    live_pkt = [l.split(':', 1)[1].strip() for l in lines if re.match(r'^packet\s*:', l, re.I)]
    live_pkt_ok = len(live_pkt) == 1 and bool(re.match(r'^\S+ sha256 ' + packet_sha + r'$', live_pkt[0]))
    if not (_field(lines, 'packet_sha256') == [packet_sha] or (not _field(lines, 'packet_sha256') and live_pkt_ok)): why.append('PACKET_BINDING_FAILED')
    echoed = sorted(_field(lines, 'subject_sha256'))
    want = sorted(s['path'] + ' ' + s['sha256'] for s in packet['sources'][2:])
    # live runner echo: `- <path> expected <sha> observed <sha> MATCH` lines must cover exactly the packet sources
    live_src = {}
    for l in lines:
        mm = re.match(r'^-\s+(\S+) expected ([a-f0-9]{64}) observed ([a-f0-9]{64}) (MATCH|MISMATCH)$', l)
        if mm: live_src.setdefault(mm.group(1), []).append(mm.groups()[1:])
    live_ok = bool(live_src) and sorted(live_src) == sorted(s['path'] for s in packet['sources']) and all(
        len(live_src[s['path']]) == 1 and live_src[s['path']][0] == (s['sha256'], s['sha256'], 'MATCH') for s in packet['sources'])
    if not (echoed == want and want) and not (not echoed and live_ok): why.append('SUBJECT_BINDING_FAILED')
    # cost cap: exactly one nonnegative canonical cost and integer output count
    cost_reason = validate_cost(_field(lines, 'cost_usd'), _field(lines, 'output_tokens'), packet['cost_cap'])
    if cost_reason: why.append(cost_reason)
    # independence classification (recorded, never upgraded)
    bp = packet['independence']['builder_provider'].lower()
    indep = 'PROVIDER_INDEPENDENT' if provider and provider.lower() != bp else 'SAME_PROVIDER_DECLARED_NOT_SHOWN'
    # signature
    sig = _field(lines, 'signature'); grade = None
    sig_state = 'SIGNATURE_MISSING'
    if len(sig) == 1:
        m2 = re.match(r'^ed25519:([A-Za-z0-9_-]+):([A-Za-z0-9+/=]+)$', sig[0])
        if not m2: sig_state = 'SIGNATURE_MALFORMED'
        else:
            key = next((k for k in registry.get('keys', []) if k['key_id'] == m2.group(1) and k['alg'] == 'ed25519'), None)
            if not key: sig_state = 'KEY_NOT_REGISTERED'
            elif key.get('revoked') or datetime.datetime.fromisoformat(key['not_after']) < now: sig_state = 'KEY_REVOKED_OR_EXPIRED'
            elif key.get('role') != 'D009_ACCEPTOR': sig_state = 'KEY_ROLE_NOT_D009_ACCEPTOR'
            else:
                try:
                    Ed25519PublicKey.from_public_bytes(base64.b64decode(key['pub_b64'])).verify(base64.b64decode(m2.group(2)), signing_body(text))
                    sig_state = 'SIGNATURE_VALID'
                except (InvalidSignature, ValueError): sig_state = 'SIGNATURE_INVALID'
    elif len(sig) > 1: sig_state = 'SIGNATURE_MALFORMED'
    rhash = sha256_bytes(text.encode('utf-8'))
    if os.path.exists(ledger_path):
        for l in open(ledger_path):
            r = json.loads(l)
            if r['return_sha256'] == rhash or (r['packet_sha256'] == packet_sha and r['grade'] == 'SIGNED_INDEPENDENT'): why.append('ALREADY_CONSUMED'); break
    if why: grade = 'REJECTED'
    elif sig_state == 'SIGNATURE_VALID': grade = 'SIGNED_INDEPENDENT'
    else: grade = 'UNSIGNED_ADVISORY'
    res = {'grade': grade, 'reasons': why, 'signature': sig_state, 'independence': indep, 'position': position,
           'return_sha256': rhash, 'packet_sha256': packet_sha, 'consumable_as_accepted': grade == 'SIGNED_INDEPENDENT',
           'effects': 'NONE: record only; no PPV, Benefit, Asset, release or canon movement'}
    if grade == 'SIGNED_INDEPENDENT':
        with open(ledger_path, 'a') as f: f.write(json.dumps({k: res[k] for k in ('grade', 'return_sha256', 'packet_sha256', 'position', 'independence')} | {'at': now.isoformat()}) + '\n')
    return res
