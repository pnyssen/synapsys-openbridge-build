"""Return landing: an owner's return is picked up by exact path and bound packet hash, with no Steward transport. READ-ONLY and proposal-only:
the Worker is the only state writer; this module decides nothing about acceptance. It never lists RETURNS (exact paths only: Worker rule), and a
retrieval failure is UNVERIFIED_NOT_RETRIEVED, never 'absent'. Dedupe key = sha256(handoff_id + return_sha256): one effect per distinct return."""
import hashlib, json, re
LINE = re.compile(r"^packet:\s*(\S+)\s+sha256\s+([0-9a-f]{64})\s*$", re.I)

class NotFound(Exception): pass

def bound_packet(b):
    for l in b.decode("utf-8", "replace").splitlines()[:30]:
        m = LINE.match(l.strip())
        if m: return m.group(1), m.group(2).lower()
    return None

def land(handoff, read_return, consumed=None):
    """handoff = {handoff_id, owner, manifest_sha256, expected_return, alternates[]}. read_return(path)->bytes, raises NotFound or other.
    consumed = dict key->return_sha already consumed (the Worker's record). Returns a status dict and, when new, a consumption proposal."""
    consumed = consumed if consumed is not None else {}
    paths = [handoff["expected_return"]] + list(handoff.get("alternates", [])); errs = []
    for p in paths:
        try: b = read_return(p)
        except NotFound: continue
        except Exception as e: errs.append(f"{p}: {str(e)[:80]}"); continue
        rs = hashlib.sha256(b).hexdigest(); bp = bound_packet(b)
        base = {"handoff_id": handoff["handoff_id"], "path": p, "return_sha256": rs, "bytes": len(b)}
        if bp is None: return dict(base, status="UNBOUND", why="no 'packet: <path> sha256 <hex>' header line; held, not consumed")
        if bp[1] != handoff["manifest_sha256"]:
            return dict(base, status="BOUND_TO_OTHER", why="packet hash differs from this handoff (stale or wrong packet); not consumed", bound=bp[1])
        key = hashlib.sha256((handoff["handoff_id"] + rs).encode()).hexdigest()
        if key in consumed: return dict(base, status="ALREADY_CONSUMED", key=key)
        prior = [k for k, v in consumed.items() if v == handoff["handoff_id"]]
        if prior: return dict(base, status="REVISION_PENDING_REVIEW", key=key, why="a different return was already consumed for this handoff; no second effect without review")
        return dict(base, status="RETURN_PRESENT_VERIFIED", key=key, proposal={"proposal_only": True, "action": "consume", "handoff_id": handoff["handoff_id"],
                    "path": p, "bytes": len(b), "sha256": rs, "dedupe_key": key})
    if errs: return {"handoff_id": handoff["handoff_id"], "status": "UNVERIFIED_NOT_RETRIEVED", "why": errs}
    return {"handoff_id": handoff["handoff_id"], "status": "PENDING", "why": "nothing at the exact path(s) (not proof of absence if the reader cannot see them)"}

def scan(handoffs, read_return, consumed):
    out = []
    for h in handoffs:
        r = land(h, read_return, consumed); out.append(r)
        if r["status"] == "RETURN_PRESENT_VERIFIED": consumed[r["key"]] = h["handoff_id"]   # in-memory record; the Worker persists
    return out
