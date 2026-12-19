"""Deterministic WM retrieval: path resolution, bounded retry, byte+sha256 verification,
receipts, known-failure recovery. Transport is injected; the AI does not decide any of this."""
import base64, hashlib, time
from . import paths, failures as F, events

class TransportError(Exception):
    def __init__(self, message, kind=None): super().__init__(message); self.kind = kind

class Result:
    def __init__(self, ok, data=b"", receipt=None): self.ok, self.data, self.receipt = ok, data, receipt

def sha256(b): return hashlib.sha256(b).hexdigest()

class Resolver:
    """transports: {route_name: obj with read_bytes(path)->dict(bytes,sha256,content_base64), list(path)->[{name,size,isFolder}]}"""
    def __init__(self, transports, identity, runtime="python", env="default", session_id=None,
                 max_attempts=6, backoff=(0.5, 1, 2), sleep=time.sleep, clock=time.monotonic,
                 log_path=None, refresh_ids=None):
        self.t, self.identity, self.runtime, self.env, self.session_id = transports, identity, runtime, env, session_id
        self.max_attempts, self.backoff, self.sleep, self.clock = max_attempts, backoff, sleep, clock
        self.log_path, self.refresh_ids = log_path, refresh_ids

    def _verify(self, got, exp_bytes, exp_sha):
        data = base64.b64decode(got["content_base64"])
        real_sha, real_n = sha256(data), len(data)
        # trust bytes, not the transport's own claim
        if got.get("sha256") and got["sha256"] != real_sha: return data, F.HASH, "transport sha != recomputed"
        if exp_bytes is not None and real_n != exp_bytes: return data, F.BYTES, f"{real_n}!={exp_bytes}"
        if exp_sha and real_sha != exp_sha.lower(): return data, F.HASH, f"{real_sha}!={exp_sha}"
        return data, None, None

    def retrieve(self, path, expect_bytes=None, expect_sha256=None):
        t0 = self.clock(); trail = []; attempts = 0; first_ok = False
        plan = list(paths.candidates(path)); tried_reread = set(); transient_used = set()
        mech = cls = action = exercised = None; fix_id = None
        i = 0; backoffs = 0
        while i < len(plan) and attempts < self.max_attempts:
            route, p = plan[i]
            if route not in self.t: i += 1; continue
            attempts += 1
            try:
                got = self.t[route].read_bytes(p)
                data, bad, why = self._verify(got, expect_bytes, expect_sha256)
                if bad is None:
                    first_ok = first_ok or attempts == 1
                    return self._done(True, data, path, route, p, attempts, first_ok, t0, trail, mech, cls, action, exercised, got)
                mech = cls = bad; action = F.RECOVERY[bad]; trail.append((route, p, bad, why))
                if (route, p) not in tried_reread:      # one re-read for a possibly partial transfer
                    tried_reread.add((route, p)); continue
                i += 1
            except TransportError as e:
                cls = e.kind or F.classify(str(e)); mech = mech or cls; action = F.RECOVERY.get(cls, F.RECOVERY[F.UNCLASSIFIED])
                trail.append((route, p, cls, str(e)))
                if cls == F.TRANSIENT and (route, p) not in transient_used:
                    transient_used.add((route, p)); self.sleep(0.0); continue      # retry same route once
                if cls == F.RATE and backoffs < len(self.backoff):
                    self.sleep(self.backoff[backoffs]); backoffs += 1; continue
                if cls == F.NOTFOUND:
                    verdict = self._parent_check(path)
                    trail.append(("sp_v2.list", paths.split(path)[0], "parent_check", verdict))
                    if verdict == "ABSENT":
                        return self._done(False, b"", path, route, p, attempts, False, t0, trail, "NOT_FOUND_CONFIRMED_BY_LISTING", F.NOTFOUND, "list_parent_then_decide", None, None)
                    if verdict == "PRESENT" and self.refresh_ids:      # index/id lag: refresh then retry
                        self.refresh_ids(); exercised = F.NOTFOUND; continue
                if cls == F.REFUSED: exercised = F.REFUSED
                i += 1
        return self._done(False, b"", path, None, None, attempts, False, t0, trail, mech or "NO_ROUTE_AVAILABLE", cls or F.UNCLASSIFIED, action, exercised, None)

    def _parent_check(self, path):
        parent, name = paths.split(path)
        for route, tr in self.t.items():
            if hasattr(tr, "list"):
                try:
                    items = tr.list(parent)
                    return "PRESENT" if any(x["name"] == name for x in items) else "ABSENT"
                except TransportError: continue
        return "UNKNOWN"

    def _done(self, ok, data, path, route, p, attempts, first_ok, t0, trail, mech, cls, action, exercised, got):
        elapsed = int((self.clock() - t0) * 1000)
        receipt = {"path": paths.to_relative(path), "route": route, "resolved_path": p, "bytes": len(data),
                   "sha256": sha256(data) if ok else None, "attempts": attempts, "trail": trail,
                   "item_id": (got or {}).get("item_id"), "version_id": (got or {}).get("version_id")}
        clean = ok and attempts == 1 and not trail
        res = "SUCCESS" if clean else ("RECOVERED" if ok else "FAILED")
        ev = events.make_event(
            session_id=self.session_id, attempted_outcome=f"retrieve {paths.to_relative(path)} with byte+sha verification",
            actual_result=res, tool=route or "none", source=paths.to_relative(path), identity=self.identity,
            runtime=self.runtime, env=self.env, attempts=attempts, first_attempt_success=bool(clean),
            failure_mechanism=None if clean else (mech or cls), failure_class=None if clean else cls,
            recovery_action=None if clean else (action or "none_available"), autonomous=True if ok else False,
            exercised_mechanism=exercised, elapsed_ms=elapsed, operator_effort=0,
            remaining_gap=None if ok else "retrieval not achieved; escalate with trail",
            evidence_ref=(f"{paths.to_relative(path)}#sha256={receipt['sha256']}" if ok else None))
        if self.log_path: events.append(self.log_path, ev)
        receipt["event_id"] = ev["event_id"]
        return Result(ok, data, receipt)

def verify_mcp_result(result: dict, expect_bytes=None, expect_sha256=None):
    """For AI sessions today: feed the raw sp_read_bytes JSON in; get a deterministic verdict."""
    data = base64.b64decode(result["content_base64"])
    real = sha256(data)
    return {"bytes": len(data), "sha256": real,
            "transport_claim_ok": result.get("sha256") in (None, real),
            "bytes_ok": expect_bytes is None or expect_bytes == len(data),
            "sha_ok": expect_sha256 is None or expect_sha256.lower() == real}
