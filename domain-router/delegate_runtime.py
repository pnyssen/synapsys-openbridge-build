"""Runtime binding for the agentic Steward. OFFLINE candidate: nothing here is installed; D007 must release a binding.

Closes the D007 findings for grant SDG-20261219-001 (runtime binding, revocation, audit custody, atomic daily count):

* INVOCATION: only an allow-listed invoker (Worker FULL run, carrier, a named candidate lane) with a request_id may call `invoke`.
  The delegate cannot invoke itself. The clock is the runtime's, never the caller's.
* REVOCATION: the revocation source is read FRESH inside the lock on every invocation, before the decision. Unreadable, malformed
  or missing-sentinel source fails closed (treated as revoked). Any record naming the grant id revokes.
* DURABLE DAILY COUNT: derived from the verified, anchored audit chain under an exclusive file lock. There is no counter a caller
  can set; two concurrent invocations cannot both take the last slot.
* UNFORGEABLE AUDIT: the chain is hash-linked AND its head is anchored in a create-only anchor record written (to Working Memory in
  production) BEFORE the audit line is appended and the decision released. Tampering, truncation, whole-chain replacement, a deleted or
  unreadable anchor store, or an anchor ahead of the chain all fail closed with no decision.
* IDEMPOTENCE: a repeated request_id returns the first record (no second decision, no second count); the same id with different
  content is refused. A replay is a HISTORICAL RECEIPT, never current authority: current authority (fresh revocation read, ratification,
  grant sha, validity window) is re-checked first; if it fails the replay is refused (REFUSED_REPLAY_NOT_CURRENT) and the historical
  record is returned only nested as `historical_receipt` with executable=False. A replay NEVER appends to the chain.
* REFUSAL SHAPE (decided 2026-12-19): every value returned by `invoke` carries an explicit `executable` bool. A FRESH request that is refused or
  escalated is a decision and IS audited (one appended record, executable=False); a REPLAY refusal and an audit-custody failure append nothing.
  `gate(record)` returns {"executable", "reason"}; `authorise_execution` keeps the (ok, why) tuple.
* EXECUTION GATE: `authorise_execution(record)` is the one check an executor must pass at the moment of effect: the record must be in the
  verified, anchored chain and current authority must hold now. A receipt alone never authorises execution.

Fail closed means: no DECIDED_ALLOW is ever returned unless every check passed in this invocation.
"""
import fcntl, hashlib, json, os
from datetime import datetime, timezone

import steward_delegate as S

INVOKERS = ("worker_full_run", "carrier_5min", "claude_code_candidate")
RUNTIME_ID = "delegate_runtime/0.1"


class AnchorExists(Exception):
    pass


def sha(b):
    return S.sha(b)


# ---------- adapters (local-dir implementations; production swaps in Working Memory exact-path reads and create-only writes) -------------
class DirAnchors:
    """Create-only anchor store: one file per anchor, ANCHOR_<seq:06d>.json. Reads by exact path, never lists."""
    def __init__(self, d):
        self.d = d
        os.makedirs(d, exist_ok=True)

    def _p(self, seq):
        return os.path.join(self.d, "ANCHOR_%06d.json" % seq)

    def read_all(self):
        out, seq = [], 1
        while True:
            try:
                raw = open(self._p(seq), "rb").read()
            except FileNotFoundError:
                return out
            out.append((raw, seq)); seq += 1

    def write(self, seq, raw):
        fd = os.open(self._p(seq), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)   # create-only
        try:
            os.write(fd, raw); os.fsync(fd)
        finally:
            os.close(fd)


class FileRevocations:
    """Revocation source: a file that MUST exist (an empty file means 'none'); JSON lines naming grant ids. Missing/unreadable = fail closed."""
    def __init__(self, path):
        self.path = path

    def read(self):
        return open(self.path, "rb").read()


class FileBytes:
    def __init__(self, path):
        self.path = path

    def read(self):
        return open(self.path, "rb").read()


# ---------- pure helpers ----------
def parse_grant(raw):
    g = json.loads(raw)
    g["_sha256"] = sha(raw)
    return g


def parse_revocations(raw, grant_id):
    """Returns (revocations, ok). Any record naming grant_id revokes; a malformed line fails closed (revoked, reason recorded)."""
    revs = []
    for line in raw.decode("utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            return [{"grant_id": grant_id, "reason": "malformed revocation record (fail closed)"}], False
        if not isinstance(r, dict):
            return [{"grant_id": grant_id, "reason": "malformed revocation record (fail closed)"}], False
        revs.append(r)
    return revs, True


def make_anchor(grant_id, seq, head, chain_len, at, prev_anchor_sha):
    d = {"schema": "synapsys.delegate_audit_anchor/0.1", "grant_id": grant_id, "seq": seq, "chain_len": chain_len,
         "head_sha256": head, "at": at, "prev_anchor_sha256": prev_anchor_sha}
    return (json.dumps(d, sort_keys=True, separators=(",", ":")) + "\n").encode()


def verify_anchors(chain, anchors, grant_id):
    """anchors: list of (raw_bytes, seq). Returns (ok, why). Anchor i must bind chain record i (1-based) and link to anchor i-1.
    The last anchor must be the chain head: an anchor ahead of the chain, a shorter or replaced chain, or missing anchors all fail."""
    if not anchors and not chain:
        return True, "genesis"
    if not anchors:
        return False, "audit chain has records but no anchors"
    if len(anchors) != len(chain):
        return False, f"anchor count {len(anchors)} != chain length {len(chain)} (truncation, deletion or anchor ahead of chain)"
    prev = "0" * 64
    for i, (raw, seq) in enumerate(anchors, start=1):
        try:
            a = json.loads(raw)
        except ValueError:
            return False, f"anchor {i} unreadable"
        if seq != i or a.get("seq") != i or a.get("grant_id") != grant_id or a.get("prev_anchor_sha256") != prev:
            return False, f"anchor {i} out of sequence or unlinked"
        if a.get("head_sha256") != chain[i - 1]["record_sha256"] or a.get("chain_len") != i:
            return False, f"anchor {i} does not bind chain record {i}"
        prev = sha(raw)
    return True, "anchored"


def load_chain(raw):
    chain = []
    for line in raw.decode("utf-8").splitlines():
        if not line.strip():
            continue
        try:
            chain.append(json.loads(line))
        except ValueError:
            return None
    ok, _ = S.verify_chain(chain)
    return chain if ok else None


class Runtime:
    def __init__(self, root, grant, ratification, revocations, anchors, clock=None, invokers=INVOKERS):
        """grant/ratification/revocations: objects with .read() -> bytes (re-read on EVERY invocation). anchors: DirAnchors-like."""
        self.root, self.grant_src, self.rat_src, self.rev_src, self.anchors = root, grant, ratification, revocations, anchors
        self.clock = clock or (lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.invokers = tuple(invokers)
        os.makedirs(root, exist_ok=True)
        self.audit_path = os.path.join(root, "AUDIT.jsonl")
        self.lock_path = os.path.join(root, "LOCK")

    # -- read-only view for the bridge and for D009: verified and anchored, or None
    def chain(self):
        with self._lock():
            ch, why = self._verified_chain(self._grant_id_hint())
            return ch if why is None else None

    def _grant_id_hint(self):
        try:
            return json.loads(self.grant_src.read())["grant_id"]
        except Exception:
            return None

    def _lock(self):
        class L:
            def __init__(s, p): s.p = p
            def __enter__(s):
                s.f = open(s.p, "a+"); fcntl.flock(s.f, fcntl.LOCK_EX); return s
            def __exit__(s, *a):
                fcntl.flock(s.f, fcntl.LOCK_UN); s.f.close()
        return L(self.lock_path)

    def _verified_chain(self, grant_id):
        try:
            raw = open(self.audit_path, "rb").read()
        except FileNotFoundError:
            raw = b""
        chain = load_chain(raw)
        if chain is None:
            return None, "audit chain does not verify (tampered, reordered or unreadable)"
        try:
            anchors = self.anchors.read_all()
        except Exception as e:
            return None, "anchor store unreadable: " + str(e)[:80]
        ok, why = verify_anchors(chain, anchors, grant_id)
        if not ok:
            return None, why
        return chain, None

    def invoke(self, req):
        """The only entry point. Returns an audit record, or an UNRECORDED refusal dict when the audit custody itself cannot be trusted."""
        with self._lock():
            now = self.clock()
            try:
                graw = self.grant_src.read(); grant = parse_grant(graw)
            except Exception as e:
                return self._unrecorded("grant unreadable: " + str(e)[:80], now)
            gid = grant["grant_id"]
            chain, why = self._verified_chain(gid)
            if chain is None:
                return self._unrecorded("audit custody failed: " + why, now)
            # idempotence on request_id
            rid = req.get("request_id") if isinstance(req, dict) else None
            if isinstance(rid, str) and rid:
                for r in chain:
                    if r.get("request_id") == rid:
                        same = r["request_sha256"] == sha(json.dumps(req, sort_keys=True, separators=(",", ":")))
                        if same:
                            return self._replay(r, grant, now)
                        return self._record(req, grant, None, [], now, chain, forced=("REFUSED", "R10_REQUEST_ID_REUSED", "request_id reused with different content"))
            # fresh revocation read (inside the lock, before deciding); fail closed
            try:
                revs, _ok = parse_revocations(self.rev_src.read(), gid)
            except Exception as e:
                revs = [{"grant_id": gid, "reason": "revocation source unreadable (fail closed): " + str(e)[:60]}]
            try:
                rat = json.loads(self.rat_src.read())
            except Exception:
                rat = None
            if not isinstance(req, dict) or req.get("invoker") not in self.invokers or not isinstance(rid, str) or not rid:
                return self._record(req if isinstance(req, dict) else {"domain": None, "summary": "malformed request"}, grant, rat, revs, now, chain,
                                    forced=("REFUSED", "R11_INVOKER_OR_REQUEST_ID", "invoker not allow-listed or request_id missing"))
            return self._record(req, grant, rat, revs, now, chain)

    def _current_authority(self, grant, now):
        """Fresh read of revocation and ratification; (ok, why). Unreadable or malformed revocation source fails closed."""
        gid = grant["grant_id"]
        try:
            revs, _ok = parse_revocations(self.rev_src.read(), gid)
        except Exception as e:
            return False, "revocation source unreadable (fail closed): " + str(e)[:60]
        try:
            rat = json.loads(self.rat_src.read())
        except Exception:
            return False, "ratification unreadable"
        m, why = S.mode(grant, rat, revs, self.clock())
        return (m == "DECIDE"), why

    def _replay(self, r, grant, now):
        ok, why = self._current_authority(grant, now)
        if ok and r.get("grant_sha256") != grant["_sha256"]:
            ok, why = False, "historical receipt was issued under a different grant file"
        if ok:
            return dict(r, replayed=True, historical=True, executable=bool(r.get("executable") is True and r.get("outcome") == "DECIDED_ALLOW"), authority_checked_at=now)
        return {"outcome": "REFUSED_REPLAY_NOT_CURRENT", "replayed": True, "executable": False, "unrecorded": True, "at": now,
                "reason": "current authority does not hold: " + why, "runtime": RUNTIME_ID,
                "historical_receipt": dict(r, executable=False)}

    def authorise_execution(self, record):
        """Execution gate. Returns (ok, why). The record must be a DECIDED_ALLOW present in the verified, anchored chain, and current
        authority must hold now (fresh read). Fails closed on every error."""
        try:
            with self._lock():
                graw = self.grant_src.read(); grant = parse_grant(graw)
                chain, why = self._verified_chain(grant["grant_id"])
                if chain is None:
                    return False, "audit custody failed: " + why
                if not isinstance(record, dict) or not any(c.get("record_sha256") == record.get("record_sha256") and c == {k: v for k, v in record.items() if k in c} and c.get("outcome") == "DECIDED_ALLOW" for c in chain):
                    return False, "record is not a DECIDED_ALLOW in the verified chain"
                if record.get("grant_sha256") != grant["_sha256"]:
                    return False, "record issued under a different grant file"
                return self._current_authority(grant, self.clock())
        except Exception as e:
            return False, "gate error (fail closed): " + str(e)[:80]

    def gate(self, record):
        """Explicit-shape execution gate: {"executable": bool, "reason": str}. executable is True only when authorise_execution passes now."""
        ok, why = self.authorise_execution(record)
        return {"executable": bool(ok), "reason": why}

    def _unrecorded(self, why, now):
        return {"outcome": "REFUSED_AUDIT_CUSTODY", "unrecorded": True, "at": now, "reason": why, "runtime": RUNTIME_ID,
                "executable": False, "action": "no decision; D007/Steward must repair custody (restore chain or anchors); nothing is appended"}

    def _record(self, req, grant, rat, revs, now, chain, forced=None):
        gid = grant["grant_id"]
        today = now[:10]
        count = sum(1 for r in chain if r.get("mode") == "DECIDE" and r.get("outcome") == "DECIDED_ALLOW" and r.get("at", "")[:10] == today)
        trial = list(chain)
        extra = {"request_id": req.get("request_id"), "invoker": req.get("invoker"), "runtime": RUNTIME_ID}
        if forced:
            base = {"at": now, "grant_id": gid, "grant_sha256": grant["_sha256"], "mode": "RECOMMEND_ONLY", "mode_reason": "refused before evaluation",
                    "request_sha256": sha(json.dumps(req, sort_keys=True, separators=(",", ":"))), "domain": req.get("domain"),
                    "summary": str(req.get("summary", ""))[:200], "evaluation": forced[0], "outcome": forced[0], "rules": [forced[1]], "reason": forced[2],
                    "acts_as": "AGENTIC_STEWARD on behalf of Phil (Steward)", "authority_note": "no authority created", **extra}
            base["executable"] = False
            rec = S.append(trial, base)
        else:
            probe = S.decide(req, grant, rat, revs, now, list(trial), {"decisions_today": count}, extra)
            extra["executable"] = (probe.get("mode") == "DECIDE" and probe.get("outcome") == "DECIDED_ALLOW")
            rec = S.decide(req, grant, rat, revs, now, trial, {"decisions_today": count}, extra)
        # anchor FIRST (create-only); if it fails nothing is appended and nothing is released
        prev_raw = self.anchors.read_all()
        prev_sha = sha(prev_raw[-1][0]) if prev_raw else "0" * 64
        seq = len(chain) + 1
        araw = make_anchor(gid, seq, rec["record_sha256"], seq, now, prev_sha)
        try:
            self.anchors.write(seq, araw)
        except Exception as e:
            return self._unrecorded("anchor write failed, decision not released: " + str(e)[:80], now)
        with open(self.audit_path, "ab") as f:
            f.write((json.dumps(rec, sort_keys=True) + "\n").encode()); f.flush(); os.fsync(f.fileno())
        return rec   # `executable` is inside the hashed record: True only for a fresh DECIDED_ALLOW under DECIDE
