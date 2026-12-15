"""D009 strict admission / consumption (CANDIDATE, offline). Successor to d009_consume.verify for findings F1-F6.
Verifies and records only. The legacy verify() is kept for lineage; it must not be used for admission: it takes a
caller-supplied packet and hash, has no assignment/lease, no registry trust, no reservation, and a non-atomic ledger.
verify_strict() needs: the packet BYTES, a TRUSTED assignment (from the authenticated lease), a registry and a store dir.
Effects: create-only files in the store dir. No PPV, Benefit, Asset, release or canon movement."""
import base64, datetime, fcntl, hashlib, json, os, re, tempfile, shutil
from decimal import Decimal
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
import d009_consume as L

BUILDER_LABELS = ('claude_code', 'builder', 'claude')
ASSIGN_KEYS = ('task_id', 'external_id', 'register', 'claim_key', 'controller_expected_return', 'assignment_expected_return',
               'role', 'evidence_path', 'packet_sha256', 'cost_cap', 'funding_id', 'lease')
ECHO = ('task_id', 'external_id', 'claim_key', 'controller_expected_return', 'register', 'role', 'evidence_path', 'assignment_expected_return')
SINGLE = ('status', 'lane', 'authority', 'producer_lane', 'processor_provider', 'processor_model', 'provider_response_id', 'packet_sha256', 'cost_usd',
          'output_tokens', 'reviewer_identity', 'signature') + ECHO
sha = L.sha256_bytes


class Ambiguous(Exception): pass


def _key(*p): return sha('|'.join(p).encode())[:40]


def _create_only(path, data):
    """True if created; False if it already exists. Any other error propagates (never treated as absent)."""
    tmp = '%s.tmp.%d.%s' % (path, os.getpid(), os.urandom(4).hex())
    with open(tmp, 'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    try: os.link(tmp, path); return True     # atomic: the file appears complete or not at all
    except FileExistsError: return False
    finally: os.unlink(tmp)


def _pop_ok(k):
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(k['pub_b64'])).verify(base64.b64decode(k['pop_sig']), ('POP|%s|%s' % (k['key_id'], k['owner'])).encode())
        return True
    except (InvalidSignature, ValueError, KeyError, TypeError): return False


def check_registry(reg):
    """Independence and uniqueness of the registry itself. Returns list of reasons ([] = usable)."""
    why, ids, pubs, owners = [], set(), set(), set()
    for k in reg.get('keys', []):
        if k.get('key_id') in ids or k.get('pub_b64') in pubs: why.append('REGISTRY_DUPLICATE_KEY')
        ids.add(k.get('key_id')); pubs.add(k.get('pub_b64'))
        lab = (str(k.get('key_id', '')) + ' ' + str(k.get('owner', '')) + ' ' + str(k.get('registered_by', ''))).lower()
        if any(b in lab for b in BUILDER_LABELS): why.append('REGISTRY_BUILDER_LABELLED')
        if k.get('custody') != 'INDEPENDENT_D009' or not k.get('owner') or not k.get('registered_by'): why.append('REGISTRY_CUSTODY_UNPROVEN')
        if k.get('owner') == k.get('registered_by'): why.append('REGISTRY_SELF_REGISTERED')
        if not _pop_ok(k): why.append('REGISTRY_NO_PROOF_OF_POSSESSION')
        if k.get('owner') in owners: why.append('REGISTRY_CONFLICTING_OWNER')
        owners.add(k.get('owner'))
    return sorted(set(why))


def lookup(fetch, path):
    """fetch(path)->(status, body). 404 = absent; 200 = present; anything else is ambiguous, never 'absent'."""
    st, body = fetch(path)
    if st == 404: return None
    if st == 200: return body
    raise Ambiguous('LOOKUP_%s' % st)


def file_return_create_only(store, name, data):
    d = os.path.join(store, 'RETURNS'); os.makedirs(d, exist_ok=True); p = os.path.join(d, os.path.basename(name))
    if _create_only(p, data): return 'FILED'
    return 'ALREADY_FILED_IDENTICAL' if open(p, 'rb').read() == data else 'CONFLICT_REFUSED'


# ---- pure decision functions: the shared admission specification. JS port (admission-core.cjs) must agree on every vector.
def funding_ok(fund, cap_usd):
    try: return bool(fund) and 'window_usd' in fund and _money(fund['approved_usd']) >= _money(cap_usd) and _money(fund['window_usd']) >= _money(cap_usd)
    except (ValueError, ArithmeticError, TypeError): return False


def lease_ok(lease, holder, now_iso):
    return holder == lease['holder'] and datetime.datetime.fromisoformat(lease['expires_utc']) > datetime.datetime.fromisoformat(now_iso)


def lookup_class(status):
    return 'ABSENT' if status == 404 else 'PRESENT' if status == 200 else 'UNVERIFIED'


def filing_class(put_status, readback_status, bytes_equal):
    if readback_status != 200: return 'READBACK_UNVERIFIED'
    ok = 200 <= put_status < 300
    if not bytes_equal: return 'READBACK_MISMATCH' if ok else 'CONFLICT_FOREIGN_BYTES'
    return 'FILED' if ok else 'ALREADY_FILED_IDENTICAL'


def aggregate_ok(used, cap, window):
    try: return _money(used) + _money(cap) <= _money(window)
    except (ValueError, ArithmeticError, TypeError): return False


def assignment_diff(trusted, claimed):
    if not isinstance(trusted, dict) or not isinstance(claimed, dict): return ['ALL']
    return sorted(k for k in ASSIGN_KEYS if trusted.get(k) != claimed.get(k))


def duplicate_fields(text):
    lines = [l.strip() for l in text.split('\n')]
    return sorted(k for k in SINGLE if len([l for l in lines if re.match(r'^' + k + r'\s*:', l, re.I)]) > 1)


def _bind(assign, ptext_sha, pbytes, text, name):
    why = []
    if not isinstance(assign, dict) or set(assign) != set(ASSIGN_KEYS): return ['ASSIGNMENT_SCHEMA']
    if sha(pbytes) != assign['packet_sha256']: why.append('PACKET_BYTES_HASH_MISMATCH')
    if name != os.path.basename(assign['assignment_expected_return']): why.append('ASSIGNMENT_RETURN_NAME_MISMATCH')
    if os.path.basename(assign['assignment_expected_return']) == os.path.basename(assign['controller_expected_return']): why.append('RETURN_IDENTITIES_NOT_DISTINCT')
    lines = [l.strip() for l in text.split('\n')]
    for k in SINGLE:
        if len([l for l in lines if re.match(r'^' + k + r'\s*:', l, re.I)]) > 1: why.append('DUPLICATE_SEMANTIC_FIELD_' + k.upper())
    for k in ECHO:
        v = [l.split(':', 1)[1].strip() for l in lines if re.match(r'^' + k + r'\s*:', l)]
        if v != [str(assign[k])]: why.append('ECHO_MISMATCH_' + k.upper())
    return why


def verify_strict(name, text, packet_bytes, claimed, registry, store, reviewer, trusted_funding, now=None, claim_holder=None, assignment_source=None):
    """claimed = what the caller asserts; assignment_source(task_id) = AUTHORITATIVE record (Odoo/lease). No source = refused."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if assignment_source is None or not isinstance(claimed, dict) or 'task_id' not in claimed: return _res('REJECTED', ['NO_TRUSTED_ASSIGNMENT_SOURCE'])
    assignment = assignment_source(claimed['task_id'])
    if not isinstance(assignment, dict) or assignment != claimed:
        diff = sorted(k for k in set(ASSIGN_KEYS) if not isinstance(assignment, dict) or assignment.get(k) != claimed.get(k))
        return _res('REJECTED', ['ASSIGNMENT_NOT_TRUSTED_' + k.upper() for k in diff] or ['ASSIGNMENT_NOT_TRUSTED'])
    why = _bind(assignment, None, packet_bytes, text, name)
    if why: return _res('REJECTED', why)
    try: pkt = json.loads(packet_bytes, object_pairs_hook=_nodup)
    except ValueError: return _res('REJECTED', ['PACKET_NOT_STRICT_JSON'])
    if pkt.get('cost_cap') != assignment['cost_cap'] or os.path.basename(pkt.get('expected_return', '')) != os.path.basename(assignment['assignment_expected_return']):
        why.append('PACKET_ASSIGNMENT_DIVERGENCE')
    fund = trusted_funding.get(assignment['funding_id'])
    if not funding_ok(fund, assignment['cost_cap']['usd']): why.append('FUNDING_UNKNOWN_OR_INSUFFICIENT')
    why += check_registry(registry)
    lease = assignment['lease']; ck = _key(assignment['task_id'], assignment['packet_sha256'])
    exp = datetime.datetime.fromisoformat(lease['expires_utc'])
    if claim_holder != lease['holder'] or exp <= now: why.append('LEASE_NOT_HELD_OR_EXPIRED')
    tmp = tempfile.mkdtemp()
    try:
        r = L.verify(name, text, pkt, assignment['packet_sha256'], registry, os.path.join(tmp, 'x.jsonl'), now)
    finally: shutil.rmtree(tmp, ignore_errors=True)
    why += r['reasons']
    sigkey = None
    m = re.search(r'(?m)^signature:\s*ed25519:([A-Za-z0-9_-]+):', text)
    if m: sigkey = next((k for k in registry.get('keys', []) if k['key_id'] == m.group(1)), None)
    rid = [l.split(':', 1)[1].strip() for l in text.split('\n') if re.match(r'^reviewer_identity\s*:', l)]
    if r['signature'] == 'SIGNATURE_VALID' and not (sigkey and rid == [sigkey['owner']] and sigkey['owner'] == reviewer): why.append('REVIEWER_IDENTITY_UNBOUND')
    if r['independence'] != 'PROVIDER_INDEPENDENT' and r['signature'] == 'SIGNATURE_VALID': why.append('PROVIDER_INDEPENDENCE_NOT_SHOWN')
    why = sorted(set(why))
    if why: return _res('REJECTED', why, r)
    if r['grade'] != 'SIGNED_INDEPENDENT': return _res('UNSIGNED_ADVISORY', [], r)
    # exactly-once: claim -> reserve -> settle -> consume, all create-only; the consume record is the single commit point
    return _commit(store, assignment, ck, lease, r, text, packet_bytes, name, now, fund)


def _gens(store, ck):
    d = os.path.join(store, 'CLAIMS'); out = []
    for f in os.listdir(d):
        if f.startswith(ck + '.g') and f.endswith('.json'):
            try: out.append(int(f[len(ck) + 2:-5]))
            except ValueError: pass
    return sorted(out)


def _claim(store, ck, me, now):
    """Fenced claim by generation. A takeover creates generation N+1 exclusively (compare-and-swap on the exact current revision); there is no rename and no overwrite.
    Returns my generation, or None if another valid holder owns the job or I lost the takeover race."""
    claim = json.dumps(me, sort_keys=True).encode()
    for _ in range(8):
        gens = _gens(store, ck)
        if not gens:
            if _create_only(os.path.join(store, 'CLAIMS', ck + '.g1.json'), claim): return 1
            continue
        g = gens[-1]; cur = json.load(open(os.path.join(store, 'CLAIMS', '%s.g%d.json' % (ck, g))))
        if (cur['holder'], cur['token']) == (me['holder'], me['token']): return g
        if datetime.datetime.fromisoformat(cur['expires_utc']) > now: return None
        if _create_only(os.path.join(store, 'CLAIMS', '%s.g%d.json' % (ck, g + 1)), claim): return g + 1
    return None


def _fenced(store, ck, gen):
    gens = _gens(store, ck); return bool(gens) and gens[-1] == gen


def _commit(store, a, ck, lease, r, text, pbytes, name, now, fund):
    for d in ('CLAIMS', 'RESERVE', 'SETTLE', 'CONSUMED', 'RETURNS'): os.makedirs(os.path.join(store, d), exist_ok=True)
    rh = sha(text.encode()); cost = _cost(text)
    cons = os.path.join(store, 'CONSUMED', ck + '.json'); setl = os.path.join(store, 'SETTLE', ck + '.json')
    rec = {'return_sha256': rh, 'packet_sha256': a['packet_sha256'], 'holder': lease['holder'], 'cost_usd': cost, 'position': r['position']}
    if os.path.exists(cons): return _replay(store, ck, rec, name, text, r)
    # immutable-conflict check BEFORE any business commit
    rp = os.path.join(store, 'RETURNS', os.path.basename(name))
    if os.path.exists(rp) and open(rp, 'rb').read() != text.encode(): return _res('REJECTED', ['RETURN_FILE_CONFLICT'], r)
    me = {'holder': lease['holder'], 'token': lease['token'], 'expires_utc': lease['expires_utc']}
    gen = _claim(store, ck, me, now)
    if gen is None: return _res('REJECTED', ['CLAIM_HELD_BY_OTHER'], r)
    rr = reserve(store, a, ck, fund)      # idempotent: a pre-egress reservation (same job) is reused, never doubled
    if rr != 'RESERVED': return _res('REJECTED', [rr], r)
    # a pre-existing settlement that disagrees with this return is a divergence: refuse before commit, never reconcile by guessing
    if os.path.exists(setl) and json.load(open(setl)) != {'cost_usd': cost, 'return_sha256': rh}: return _res('REJECTED', ['SETTLEMENT_DIVERGENCE'], r)
    # file the return create-only BEFORE the business commit: a late foreign collision can then never leave a consumed+settled job without its return
    if not _fenced(store, ck, gen): return _res('REJECTED', ['CLAIM_FENCED'], r)
    st = file_return_create_only(store, name, text.encode())
    if st == 'CONFLICT_REFUSED': return _res('REJECTED', ['RETURN_FILE_CONFLICT'], r)    # reservation is KEPT: provider liability may already exist; acceptance and liability are separate
    if not _fenced(store, ck, gen): return _res('REJECTED', ['CLAIM_FENCED'], r)
    # The commit point is taken under the SAME funding lock as release_unused()/reserve(), and only while this job's reservation still exists:
    # a zero-attempt release that landed after reserve() has renamed the reservation, so the freed capacity may already belong to another job.
    with open(os.path.join(store, 'FUNDING', sha(a['funding_id'].encode())[:24] + '.lock'), 'a+') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            if not os.path.exists(cons) and not os.path.exists(os.path.join(store, 'RESERVE', ck + '.json')):
                return _res('REJECTED', ['RESERVATION_RELEASED'], r)
            won = _create_only(cons, json.dumps(rec, sort_keys=True).encode())   # the ONE commit point (carries cost and return hash)
        finally: fcntl.flock(lk, fcntl.LOCK_UN)
    if not won:
        return _replay(store, ck, rec, name, text, r)
    return _finish(store, ck, rec, name, text, r, st)


def _money(x):
    d = Decimal(str(x))
    if not d.is_finite() or d < 0: raise ValueError('MONEY')
    return d


def reserve(store, a, ck, fund):
    """Trusted cumulative reservation, to be called BEFORE provider egress and again (idempotently) at consumption.
    Serialised per funding window by an exclusive file lock; counts every other job's outstanding reservation (cap) or settled actual.
    Returns 'RESERVED' or a refusal code. Never reserves more than window_usd in aggregate."""
    for d in ('RESERVE', 'SETTLE', 'FUNDING'): os.makedirs(os.path.join(store, d), exist_ok=True)
    cap = _money(a['cost_cap']['usd']); win = _money(fund['window_usd']); fid = a['funding_id']
    with open(os.path.join(store, 'FUNDING', sha(fid.encode())[:24] + '.lock'), 'a+') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            mine = os.path.join(store, 'RESERVE', ck + '.json')
            if os.path.exists(mine):
                prev = json.load(open(mine))
                return 'RESERVED' if (prev['funding_id'], prev['cap']['usd']) == (fid, a['cost_cap']['usd']) else 'RESERVATION_DIVERGENCE'
            used = Decimal(0)
            for f in os.listdir(os.path.join(store, 'RESERVE')):
                if not f.endswith('.json'): continue
                rec = json.load(open(os.path.join(store, 'RESERVE', f)))
                if rec['funding_id'] != fid: continue
                sp = os.path.join(store, 'SETTLE', f)
                used += _money(json.load(open(sp))['cost_usd']) if os.path.exists(sp) else _money(rec['cap']['usd'])
            if not aggregate_ok(used, cap, win): return 'AGGREGATE_CAP_EXCEEDED'
            _create_only(mine, json.dumps({'cap': a['cost_cap'], 'funding_id': fid, 'job': ck}, sort_keys=True).encode())
            return 'RESERVED'
        finally: fcntl.flock(lk, fcntl.LOCK_UN)


def release_unused(store, ck, now, lease_expires_utc, attempts_source=None, funding_id=None):
    """Free a reservation only when ALL hold: no CONSUMED, lease expired, and a trusted attempt ledger proves ZERO provider attempts for the job.
    Unknown or non-zero attempts keep the full cap counted and mark the job LIABILITY_UNCERTAIN. Serialised with reserve() by the funding lock."""
    if os.path.exists(os.path.join(store, 'CONSUMED', ck + '.json')) or datetime.datetime.fromisoformat(lease_expires_utc) > now: return False
    p = os.path.join(store, 'RESERVE', ck + '.json')
    if not os.path.exists(p): return False
    fid = funding_id or json.load(open(p))['funding_id']
    with open(os.path.join(store, 'FUNDING', sha(fid.encode())[:24] + '.lock'), 'a+') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            n = attempts_source(ck) if attempts_source else None
            if n != 0:
                _create_only(p + '.uncertain', json.dumps({'attempts': n}, sort_keys=True).encode()); return False
            if os.path.exists(os.path.join(store, 'SETTLE', ck + '.json')): return False
            os.rename(p, p + '.released'); return True
        finally: fcntl.flock(lk, fcntl.LOCK_UN)


def _finish(store, ck, rec, name, text, r, first_filing=None):
    """Derived, idempotent steps after the commit: settlement then filing. Always built from the committed record only."""
    setl = os.path.join(store, 'SETTLE', ck + '.json'); want = {'cost_usd': rec['cost_usd'], 'return_sha256': rec['return_sha256']}
    _create_only(setl, json.dumps(want, sort_keys=True).encode())
    if json.load(open(setl)) != want: return _res('REJECTED', ['SETTLEMENT_DIVERGENCE'], r)
    st = file_return_create_only(store, name, text.encode())
    if st == 'CONFLICT_REFUSED':   # post-commit divergence (should be unreachable): quarantine, never overwrite, surface it
        os.makedirs(os.path.join(store, 'QUARANTINE'), exist_ok=True)
        _create_only(os.path.join(store, 'QUARANTINE', ck + '.json'), json.dumps({'reason': 'RETURN_FILE_CONFLICT_POST_COMMIT', 'committed_return_sha256': rec['return_sha256'], 'name': os.path.basename(name)}, sort_keys=True).encode())
        return _res('REJECTED', ['RETURN_FILE_CONFLICT_POST_COMMIT'], r)
    return _res('SIGNED_INDEPENDENT', [], r, filing=first_filing or st)


def _replay(store, ck, rec, name, text, r):
    prev = json.load(open(os.path.join(store, 'CONSUMED', ck + '.json')))
    if prev['return_sha256'] != rec['return_sha256']: return _res('REJECTED', ['ALREADY_CONSUMED_CONFLICT'], r)
    f = _finish(store, ck, prev, name, text, r)       # recover interrupted settlement/filing from the committed record, no re-invocation
    if f['grade'] != 'SIGNED_INDEPENDENT': return f   # an unresolved conflict stays visible; never reported as a clean idempotent replay
    return _res('REJECTED', ['ALREADY_CONSUMED_IDEMPOTENT'], r)


def _cost(text):
    return [l.split(':', 1)[1].strip() for l in text.split('\n') if l.startswith('cost_usd:')][0]


def _nodup(pairs):
    d = {}
    for k, v in pairs:
        if k in d: raise ValueError('DUPLICATE_KEY')
        d[k] = v
    return d


def _res(grade, why, r=None, **kw):
    out = {'grade': grade, 'reasons': why, 'consumable_as_accepted': grade == 'SIGNED_INDEPENDENT',
           'effects': 'NONE: record only; no PPV, Benefit, Asset, release or canon movement'}
    if r: out['signature'] = r['signature']; out['independence'] = r['independence']
    out.update(kw); return out
