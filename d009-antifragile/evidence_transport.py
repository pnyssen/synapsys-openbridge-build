"""D009 evidence transport: route discovery, fallback, verification, dedup, recovery,
and structured failure learning. Stdlib only. Pinned identity (bytes+sha256) is the authority;
a route is only a carrier. A route failure never becomes a HOLD while another route is untried."""
import hashlib, json, os, subprocess, tempfile, time
from dataclasses import dataclass, field

class RouteError(Exception):
    def __init__(self, msg, kind="error"): super().__init__(msg); self.kind = kind

@dataclass(frozen=True)
class Pin:
    name: str; sha256: str; size: int
    repo: str = ""; ref: str = ""; path: str = ""; wm_path: str = ""

@dataclass
class Route:
    name: str
    fetch: callable            # fetch(pin) -> bytes
    available: callable = lambda: True   # capability discovery
    weight: int = 0            # static preference, lower first

def _w(p,b):
    with open(p,"wb") as f: f.write(b)
def _r(p):
    with open(p,"rb") as f: return f.read()
def _eid(*a): return hashlib.sha256(repr(a).encode()).hexdigest()[:16]
def sha(b): return hashlib.sha256(b).hexdigest()

def github_pinned(pin):
    """Pinned GitHub retrieval via authenticated gh (contents API, raw, commit-pinned)."""
    r = subprocess.run(["gh","api","-H","Accept: application/vnd.github.raw",
        f"repos/{pin.repo}/contents/{pin.path}?ref={pin.ref}"], capture_output=True, timeout=120)
    if r.returncode: raise RouteError(r.stderr.decode()[:200], "connector")
    return r.stdout

def local_file(base):
    def f(pin):
        p = os.path.join(base, os.path.basename(pin.path or pin.name))
        try: return _r(p)
        except OSError as e: raise RouteError(str(e), "missing")
    return f

class Transport:
    """state_dir holds: store/<sha256> (dedup), learning.jsonl (failure records), routes.json (learned order)."""
    def __init__(self, routes, state_dir, runtime_dir, max_attempts=8, clock=time.monotonic):
        self.routes = {r.name: r for r in routes}
        self.state = state_dir; self.runtime = runtime_dir
        self.max_attempts = max_attempts; self.clock = clock
        for d in (state_dir, os.path.join(state_dir,"store"), runtime_dir): os.makedirs(d, exist_ok=True)
        self._rp = os.path.join(state_dir,"routes.json")
        self.stats = json.loads(_r(self._rp)) if os.path.exists(self._rp) else {}

    def discover(self):
        return [n for n,r in self.routes.items() if self._avail(r)]
    @staticmethod
    def _avail(r):
        try: return bool(r.available())
        except Exception: return False

    def order(self):
        # Route-ledger rule (MESH_QUEUE/CURRENT.md): highest weight first; static weight breaks ties.
        return sorted((r for r in self.routes.values() if self._avail(r)),
                      key=lambda r: (-self.stats.get(r.name, {}).get("w", 1.0), r.weight))

    def _record(self, route, ok):
        s = self.stats.setdefault(route, {"ok":0,"fail":0,"w":1.0})
        s["ok" if ok else "fail"] += 1
        s["w"] = round(min(1.0, s["w"]+0.15) if ok else s["w"]*0.5, 6)   # +0.15 success, x0.5 failure
        _w(self._rp, json.dumps(self.stats, indent=1).encode())

    def ledger_delta(self):
        """Proposed route weights for the Worker. This lane never writes ROUTE_LEDGER (single writer = Worker)."""
        return {"proposal_only": True, "weights": {k: v["w"] for k, v in self.stats.items()}}

    def learn(self, rec):
        with open(os.path.join(self.state,"learning.jsonl"),"a") as f: f.write(json.dumps(rec, sort_keys=True)+"\n")

    def materialise(self, pin, b):
        """Verified bytes -> executable runtime, atomic, binary-preserving, re-verified from disk."""
        dst = os.path.join(self.runtime, pin.name)
        fd, tmp = tempfile.mkstemp(dir=self.runtime); os.write(fd, b); os.fsync(fd); os.close(fd)
        os.replace(tmp, dst)
        back = _r(dst)
        if sha(back) != pin.sha256 or len(back) != pin.size: raise RouteError("readback mismatch","integrity")
        return dst

    def acquire(self, pin, wo="", ctx=""):
        """Returns result dict. Never HOLD while untried routes remain. Idempotent (dedup by sha)."""
        t0 = self.clock(); attempts = []
        stored = os.path.join(self.state,"store",pin.sha256)
        dst = os.path.join(self.runtime, pin.name)
        # dedup: already materialised and verified -> no route touched, no duplicate effect
        for cand, via in ((dst,"runtime"),(stored,"store")):
            if os.path.exists(cand):
                b = _r(cand)
                if sha(b)==pin.sha256 and len(b)==pin.size:
                    p = dst if via=="runtime" else self.materialise(pin,b)
                    return dict(status="OK", via="dedup:"+via, attempts=attempts, path=p, seconds=self.clock()-t0)
        for r in self.order()[:self.max_attempts]:
            try:
                b = r.fetch(pin)
                if len(b)!=pin.size: raise RouteError(f"size {len(b)}!={pin.size}","integrity")
                if sha(b)!=pin.sha256: raise RouteError("sha256 mismatch","integrity")
                _w(stored,b)
                p = self.materialise(pin,b)
                self._record(r.name, True); attempts.append((r.name,"ok"))
                return dict(status="OK", via=r.name, attempts=attempts, path=p, seconds=self.clock()-t0)
            except Exception as e:
                kind = getattr(e,"kind","error"); self._record(r.name, False); attempts.append((r.name, f"{kind}: {e}"[:120]))
                self.learn(dict(work_object=wo, context=ctx, failed_control="evidence_route:"+r.name,
                    failure_mechanism=kind, evidence=str(e)[:200], affected_scope=pin.name,
                    corrective_owner="D009-transport", correction="fallback to next route + demote route",
                    regression_test="tests/test_incident_regression.py", recurrence=self.stats[r.name]["fail"],
                    operator_effort="none", economic_impact="avoided steward transfer", event_id=_eid(r.name, kind, str(e), self.clock()),
                    propagation_targets=["Mesh Queue Worker","D007 packet template"], ts=time.time()))
        return dict(status="ALL_ROUTES_FAILED", attempts=attempts, seconds=self.clock()-t0,
                    next="escalate last-resort verified attachment; not a Work Object HOLD for other evidence")
