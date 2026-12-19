"""Failure-closure rule and propagation record.
A failure is CLOSED only when (a) a fix is recorded with a regression test that exists and passed,
and (b) a LATER observed execution exercised that mechanism with the fix applied, recovered
autonomously, and (c) no later failure of the same mechanism occurred with the fix applied."""
import json
OPEN, FIX_BUILT, CLOSED = "OPEN", "FIX_BUILT", "CLOSED"

def new_register(): return {}

def record_failure(reg, mechanism, event_id, ts):
    m = reg.setdefault(mechanism, {"status": OPEN, "first_event": event_id, "first_ts": ts, "fix": None})
    return m

def record_fix(reg, mechanism, fix_id, regression_test, test_passed, built_ts):
    m = reg[mechanism]
    if not (regression_test and test_passed):
        raise ValueError("a fix without a passing regression test cannot be recorded")
    m["fix"] = {"fix_id": fix_id, "regression_test": regression_test, "built_ts": built_ts}
    m["status"] = FIX_BUILT
    return m

def evaluate(reg, evts):
    """Recompute status of every mechanism from events (idempotent; reopen on recurrence)."""
    for mech, m in reg.items():
        fx = m.get("fix")
        if not fx: m["status"] = OPEN; continue
        later = [e for e in evts if e["ts"] > fx["built_ts"] and e["evidence_grade"] == "OBSERVED"]
        proof = [e for e in later if e["exercised_mechanism"] == mech and e["fix_id"] == fx["fix_id"]
                 and e["actual_result"] in ("SUCCESS", "RECOVERED") and e["autonomous"]]
        recur = [e for e in later if e["failure_mechanism"] == mech and e["actual_result"] == "FAILED"
                 and e["fix_id"] == fx["fix_id"]]
        m["proof_events"] = [e["event_id"] for e in proof]
        m["status"] = CLOSED if proof and not recur else FIX_BUILT
        if recur: m["reopened_by"] = [e["event_id"] for e in recur]
    return reg

def propagation_record(lanes, evts, fix_id):
    """lanes: {lane: {"delivered_ref": "path#sha", "acknowledged": bool}}; exercised only if an
    OBSERVED event from that lane carries the fix_id."""
    out = {}
    for lane, info in lanes.items():
        ex = [e["event_id"] for e in evts if e["identity"] == lane and e["fix_id"] == fix_id and e["evidence_grade"] == "OBSERVED"]
        state = "EXERCISED" if ex else ("ACKNOWLEDGED" if info.get("acknowledged") else ("DELIVERED" if info.get("delivered_ref") else "NOT_DELIVERED"))
        out[lane] = {"state": state, "delivered_ref": info.get("delivered_ref"), "exercised_events": ex}
    return {"fix_id": fix_id, "lanes": out}
