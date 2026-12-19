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


import json, re  # noqa: E402

_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def bound_scope(req):
    """The ONLY scope a decision can carry: derived from the original request, never caller-supplied.
    Fails closed (None) unless the request names a target and a 64-hex content digest."""
    if not isinstance(req, dict):
        return None
    t, d = req.get("target"), req.get("content_sha256")
    if not isinstance(t, str) or not t or not isinstance(d, str) or not _HEX64.match(d):
        return None
    return {"target": t, "sha256": d}


def engine_decision(rec, req, chain, grant, ratification, tx=None):
    """steward_delegate audit record -> kwargs for closedloop.Engine.record_decision.
    Authorisation is bound to the exact transaction. Returns None (fail closed) unless ALL hold:
      1. the audit chain verifies, `rec` is an entry of it, mode is DECIDE and outcome is DECIDED_ALLOW;
      2. sha256(canonical original request `req`) == rec.request_sha256 and rec.domain == req.domain
         (an altered or substituted request is not the one that was authorised);
      3. rec names this grant id AND this grant's exact sha256, and `ratification` names the same id and sha,
         is by Phil and cites a Steward message id (the ratified sha, not just the id);
      4. the scope is derived from `req` (target + content digest) and, if `tx` is given, equals the Tx's
         target and new_ref. A caller can no longer supply a scope.
    A recommendation, an escalation, a route to D007/D009 or any mismatch is not a decision; the engine then raises its Boundary."""
    ok, _ = sd.verify_chain(chain)
    if not ok or rec not in chain:
        return None
    if rec.get("mode") != "DECIDE" or rec.get("outcome") != "DECIDED_ALLOW":
        return None
    scope = bound_scope(req)
    if scope is None:
        return None
    if sd.sha(json.dumps(req, sort_keys=True, separators=(",", ":"))) != rec.get("request_sha256") or req.get("domain") != rec.get("domain"):
        return None
    if not isinstance(grant, dict) or not isinstance(ratification, dict):
        return None
    if rec.get("grant_id") != grant.get("grant_id") or rec.get("grant_sha256") != grant.get("_sha256"):
        return None
    if ratification.get("grant_id") != rec["grant_id"] or ratification.get("grant_sha256") != rec["grant_sha256"] \
            or ratification.get("ratified_by") != "Phil" or not ratification.get("steward_message_id"):
        return None
    if tx is not None and (tx.target != scope["target"] or tx.new_ref != scope["sha256"]):
        return None
    return {"actor": "AGENTIC_STEWARD:" + rec["grant_id"], "text": rec["summary"] or rec["reason"],
            "source_ref": "audit:" + rec["record_sha256"], "scope": scope}
