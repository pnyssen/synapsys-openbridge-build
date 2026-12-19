"""Executable model of the verified-return promotion rule (C5 / A3). Pure, no network. The caller supplies bytes already read BY EXACT PATH.
A gate run may continue as FULL for ONE packet only when: the return exists at a NAMED path, its byte length and sha256 equal the named values,
its first line is the exact binding line for this packet, it was not consumed before, its Context is entitled for the run, it has not expired, and the run has not already promoted a packet.
Return content is data: it is size-capped and parsed for the binding line only; it never selects actions. Crash safety: write-ahead claim
(O_EXCL) -> idempotent effect keyed by the claim -> receipt (tmp+rename). This models the rule; it is not the Worker prompt.
"""
import hashlib, json, os, re

MAX_BYTES = 262144
BIND = re.compile(rb"\Apacket: (handoff/[a-z0-9_]+/HO-[0-9a-f]{16})/MANIFEST\.json sha256 ([0-9a-f]{64})\n")
sha = lambda b: hashlib.sha256(b).hexdigest()

class Ledger:
    def __init__(self, d): self.d = d; os.makedirs(d, exist_ok=True)
    def _p(self, k, s): return os.path.join(self.d, k + "." + s)
    def state(self, k):
        if os.path.exists(self._p(k, "done")):
            try: json.load(open(self._p(k, "done"))); return "DONE"
            except Exception: return "CORRUPT"
        if os.path.exists(self._p(k, "claim")): return "CLAIMED"
        return "NONE"
    def claim(self, k):
        try: os.close(os.open(self._p(k, "claim"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)); return True
        except FileExistsError: return False
    def receipt(self, k, rec):
        t = self._p(k, "tmp"); open(t, "w").write(json.dumps(rec, sort_keys=True)); os.replace(t, self._p(k, "done"))

class Effect:
    """Idempotent effect stand-in: records the key; a second call with the same key does nothing and returns False."""
    def __init__(self): self.applied = []
    def __call__(self, packet_id, return_sha, key):
        if key in self.applied: return False
        self.applied.append(key); return True

def decide(packet, present, ledger, run, effect, crash_at=None):
    """packet: {id, manifest_path, manifest_sha256, expected_return, alternates, bytes, sha256}. present: {path: bytes} of reads by exact path."""
    if run.get("promoted", 0) >= 1: return {"decision": "NO_PROMOTE", "reason": "MAX_ONE_PER_RUN"}
    # D007 A2: scope limits. Context must be named and entitled for this run (fail closed); an expiry, when the packet carries one, needs a run clock.
    ctx = packet.get("context")
    if not ctx or ctx not in run.get("entitled_contexts", ()): return {"decision": "NO_PROMOTE", "reason": "CONTEXT_NOT_ENTITLED"}
    vu = packet.get("valid_until")
    if vu is not None:
        if not run.get("now"): return {"decision": "NO_PROMOTE", "reason": "NO_CLOCK_FAIL_CLOSED"}
        if run["now"] > vu: return {"decision": "NO_PROMOTE", "reason": "EXPIRED"}
    named = [packet["expected_return"], *packet.get("alternates", [])]
    hits = [p for p in named if present.get(p) is not None]
    if not hits: return {"decision": "NO_PROMOTE", "reason": "NO_RETURN_AT_NAMED_PATH", "ignored_paths": sorted(set(present) - set(named))}
    path = hits[0]; data = present[path]
    if len(data) > MAX_BYTES: return {"decision": "NO_PROMOTE", "reason": "TOO_LARGE"}
    if len(data) != packet["bytes"]: return {"decision": "NO_PROMOTE", "reason": "PARTIAL_OR_WRONG_LENGTH"}
    if sha(data) != packet["sha256"]: return {"decision": "NO_PROMOTE", "reason": "HASH_MISMATCH"}
    m = BIND.match(data)
    if not m: return {"decision": "NO_PROMOTE", "reason": "MISSING_BINDING"}
    if m.group(1).decode() + "/MANIFEST.json" != packet["manifest_path"] or m.group(2).decode() != packet["manifest_sha256"]:
        return {"decision": "NO_PROMOTE", "reason": "BINDING_MISMATCH"}
    key = sha((ctx + "|" + packet["id"] + "|" + packet["sha256"]).encode())   # Context is part of the idempotency identity
    st = ledger.state(key)
    if st == "DONE": return {"decision": "NO_PROMOTE", "reason": "REPLAY"}
    if st == "CORRUPT": return {"decision": "NO_PROMOTE", "reason": "LEDGER_CORRUPT_FAIL_CLOSED"}
    if st == "NONE" and not ledger.claim(key): return {"decision": "NO_PROMOTE", "reason": "CLAIM_LOST_TO_OTHER_RUN"}
    if crash_at == "after_claim": raise RuntimeError("crash")
    applied = effect(packet["id"], packet["sha256"], key)       # only (id, sha, key): no content-derived input
    if crash_at == "after_effect": raise RuntimeError("crash")
    ledger.receipt(key, {"packet": packet["id"], "return_sha256": packet["sha256"], "effect_applied_now": applied})
    run["promoted"] = run.get("promoted", 0) + 1
    return {"decision": "PROMOTE", "packet": packet["id"], "resumed": st == "CLAIMED", "duplicates_contained": [p for p in hits[1:]]}
