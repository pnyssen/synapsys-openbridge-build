"""The nine measures, computed only from logged events. Below the declared minimum sample
a measure reports INSUFFICIENT_EVIDENCE with n, never a number and never a composite score."""
from collections import defaultdict
MIN_N = {"rate": 5, "mttr": 3, "env": 3, "cost": 5}  # declared parameters, adjustable by owner
INSUFF = "INSUFFICIENT_EVIDENCE"

def _m(value, n, need, note=""):
    if n < need: return {"value": INSUFF, "n": n, "needed": need, "note": note}
    return {"value": value, "n": n, "needed": need, "note": note}

def compute(evts, closure_register=None, grades=("OBSERVED",)):
    ev = [e for e in evts if e["evidence_grade"] in grades]
    n = len(ev); out = {"grades_included": list(grades), "events": n}
    first = [e for e in ev if e["first_attempt_success"]]
    out["first_attempt_success_rate"] = _m(len(first)/n if n else None, n, MIN_N["rate"])
    failed1 = [e for e in ev if not e["first_attempt_success"]]
    rec = [e for e in failed1 if e["actual_result"] == "RECOVERED" and e["autonomous"] and not e["operator_effort"]]
    out["autonomous_recovery_rate"] = _m(len(rec)/len(failed1) if failed1 else None, len(failed1), MIN_N["rate"], "denominator = events that did not succeed first attempt")
    seen, recurring = set(), 0
    for e in sorted(ev, key=lambda x: x["ts"]):
        m = e["failure_mechanism"]
        if m and m != "UNCLASSIFIED":
            if m in seen: recurring += 1
            seen.add(m)
    out["recurring_known_defects"] = _m(recurring, n, MIN_N["rate"], "failure events whose mechanism had already occurred")
    outcomes = [e for e in ev if e["actual_result"] in ("SUCCESS", "RECOVERED")]
    out["manual_interventions_per_outcome"] = _m(sum(e["operator_effort"] or 0 for e in ev)/len(outcomes) if outcomes else None, len(outcomes), MIN_N["rate"])
    t = [e["elapsed_ms"] for e in rec if e["elapsed_ms"] is not None]
    out["mean_time_to_recovery_ms"] = _m(sum(t)/len(t) if t else None, len(t), MIN_N["mttr"])
    unc = [e for e in ev if e["failure_class"] == "UNCLASSIFIED"]
    out["unclassified_failures"] = _m(len(unc), n, MIN_N["rate"])
    byenv = defaultdict(list)
    for e in ev: byenv[e["env"] or "?"].append(1 if e["first_attempt_success"] else 0)
    rates = [sum(v)/len(v) for v in byenv.values() if len(v) >= MIN_N["env"]]
    var = None
    if len(rates) >= 2:
        mu = sum(rates)/len(rates); var = sum((r-mu)**2 for r in rates)/len(rates)
    out["cross_environment_variance"] = _m(var, len(rates), 2, f"environments with >= {MIN_N['env']} events each")
    reg = closure_register or {}
    mechs = [m for m in reg.values()]
    closed = [m for m in mechs if m["status"] == "CLOSED"]
    out["verified_improvements_per_failure"] = _m(len(closed)/len(mechs) if mechs else None, len(mechs), 1, "CLOSED mechanisms / registered mechanisms")
    cost = [e["cost_usd"] for e in ev if e["cost_usd"] is not None]
    out["accepted_outcomes_per_dollar"] = _m(len(outcomes)/sum(cost) if cost and sum(cost) > 0 else None, len(cost), MIN_N["cost"], "needs cost_usd on events; none recorded unless metered")
    return out
