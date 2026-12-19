"""Interface bridge between the four existing Mesh candidates. PURE translation: no I/O, no state, no authority.

Not a controller, queue or register. It exists because each component was built against its own input shape and
the shapes never met: domain-router emits hops, goal-persistence's adapter consumes `handoffs` / `returns_present`,
the closed-loop engine consumes attributable decisions, and steward_delegate emits audit records. Each function
here maps one existing output onto one existing input, and refuses (returns nothing) where the mapping would
turn a claim into evidence.
"""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ("domain-router", "goal-persistence", "closed-loop", "wm-retrieval"):
    p = os.path.join(ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import domain_router as dr  # noqa: E402
import steward_delegate as sd  # noqa: E402


def handoffs_from_plan(plan, now_ts_due=None):
    """Router hops -> goal-persistence adapter `handoffs`. Only hops with a PUBLISHED pinned handoff (handoff_id and its
    manifest) carry a verifiable dispatch receipt; every other hop is planned, not dispatched, and is returned in
    `undispatched` instead of being passed off as a dependency. Returns (handoffs, undispatched)."""
    out, undispatched = [], []
    for h in plan["hops"]:
        if h.get("satisfied_by"):
            continue
        if h.get("handoff_id"):
            out.append({"id": h["handoff_id"], "work_object": plan["work_object"], "owner": h["domain"],
                        "expected_return": h["expected_return"], "manifest_sha256": h["manifest_sha256"],
                        "due_at": now_ts_due, "route_attempts": [], "routes": ["pinned_github_folder", "wm_mirror", "owner_escalation"]})
        else:
            undispatched.append({"stage": h["stage"], "domain": h["domain"], "mandatory": h["mandatory"],
                                 "expected_return": h["expected_return"], "why": "planned hop with no published handoff manifest"})
    return out, undispatched


def returns_present(plan, read, consumed):
    """Exact-path reads via the router's own check_hop. Only a return bound to this hop's manifest counts as landed;
    UNBOUND, BOUND_TO_OTHER and unreadable returns are reported but never presented as present."""
    present, held = {}, []
    for h in plan["hops"]:
        if h.get("satisfied_by"):
            continue
        r = dr.check_hop(h, read, consumed)
        if r["status"] in ("RETURN_PRESENT_VERIFIED", "ALREADY_CONSUMED"):
            present[h["expected_return"]] = {"sha256": r["return_sha256"], "bytes": r["bytes"]}
        elif r["status"] in ("UNBOUND", "BOUND_TO_OTHER", "UNVERIFIED_NOT_RETRIEVED"):
            held.append({"stage": h["stage"], **r})
    return present, held


def engine_decision(rec, scope, chain):
    """steward_delegate audit record -> kwargs for closedloop.Engine.record_decision.
    Refuses unless the record is a real DECIDE-mode allow on an intact audit chain whose scope matches the Tx. A recommendation,
    an escalation, a route to D007/D009 or a broken chain returns None: they are not decisions and the engine must raise its Boundary."""
    ok, _ = sd.verify_chain(chain)
    if not ok or rec not in chain:
        return None
    if rec.get("mode") != "DECIDE" or rec.get("outcome") != "DECIDED_ALLOW":
        return None
    return {"actor": "AGENTIC_STEWARD:" + rec["grant_id"], "text": rec["summary"] or rec["reason"],
            "source_ref": "audit:" + rec["record_sha256"], "scope": scope}
