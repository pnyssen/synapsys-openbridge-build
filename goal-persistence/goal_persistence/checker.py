"""Goal persistence invariant checker.

INVARIANT: every active incomplete Goal has at least one of
  EXECUTING            an action running under a fresh lease by an entitled executor
  SCHEDULED            an eligible action with a verified, enabled trigger, not overdue
  EXTERNAL_DEPENDENCY  an open dependency with a dispatch receipt (path+sha) and not past due
  AUTHORITY_BOUNDARY   an attributable boundary (effect, owner, intervention, expected result,
                       restart condition, authority ref) that holds named affected work only
otherwise the Goal is a VIOLATION and a recovery route through an EXISTING pathway is emitted.

Pure function of (state, now). No I/O besides explicit file helpers. Never writes state.
"""
from . import VERSION
from .canon import canon_bytes, sha256_bytes, sha256_obj, parse_ts, fmt_ts

ACTIVE_STATES = ("active",)
SATISFIERS = ("EXECUTING", "SCHEDULED", "EXTERNAL_DEPENDENCY", "AUTHORITY_BOUNDARY")
BOUNDARY_FIELDS = ("effect", "owner", "intervention", "expected_result",
                   "restart_condition", "authority_ref")
DEFAULT_POLICY = {"heartbeat_ttl_s": 900, "schedule_grace_s": 900, "max_route_attempts": 3,
                  "valid_for_s": 3600, "max_state_age_s": 3600}

# Recovery pathways. Every one names an EXISTING mechanism; none is a new controller.
PATHWAYS = {
    "RESUME_FROM_CHECKPOINT": "existing execution cycle (Worker FULL run or entitled lane) resumes at last valid checkpoint",
    "CONSUME_RETURN_EXACT_PATH": "Worker STEP 1h exact-path return consumption (path+sha)",
    "ROUTE_LEDGER_NEXT_ROUTE": "ROUTE_LEDGER rule: next-best route, never a new packet for the same failure",
    "DECLARE_BOUNDARY_OWNER_ACTION": "attributable boundary into NEEDS_YOU (owner, intervention, restart condition)",
    "COMPLETE_BOUNDARY_FIELDS": "owner of the boundary record completes missing attribution fields",
    "REOPEN_AND_REQUIRE_EVIDENCE": "reopen Goal; independent acceptance (D009) and required evidence",
    "CLOSE_AND_REDEPLOY": "verified closure then redeploy freed capacity through existing allocation",
    "SCHEDULE_ELIGIBLE_ACTION": "bind eligible action to existing scheduler/trigger",
    "RECONSIDER_GOAL": "Navigator plan step: reconsider Work Object in existing execution cycle",
    "SUPPRESS_DUPLICATE": "idempotency guard: do not re-issue an effect already recorded",
    "REASSIGN_ENTITLED": "reassign to an executor entitled in the Context",
    "REQUEST_D007_RELEASE": "D007 release for the protected effect (routed, never self-granted)",
    "HOLD_FOR_FUNDING": "funding limit boundary (Steward/Context owner)",
    "REJECT_ADMISSION": "hold: Work Object lacks authority reference; owner supplies it",
}


def _f(goal, code, subject, severity, detail, pathway, fingerprint, protected=False):
    return {"goal": goal, "code": code, "subject": subject, "severity": severity,
            "detail": detail, "pathway": pathway, "protected_effect": protected,
            "_fp": fingerprint}


def _evidence_ok(goal):
    """Return (ok, reasons) for a completion claim. Reasons are (tag, text); tag is
    'evidence' (required evidence missing/unbound) or 'acceptance' (independence/acceptance pending)."""
    comp = goal.get("completion") or {}
    reasons = []
    req = goal.get("required_evidence") or []
    have = {}
    for e in comp.get("evidence") or []:
        if e.get("kind") and e.get("path") and isinstance(e.get("sha256"), str) and len(e["sha256"]) == 64:
            have[e["kind"]] = e
    missing = [k for k in req if k not in have]
    if not req:
        reasons.append(("evidence", "no required_evidence declared"))
    if missing:
        reasons.append(("evidence", "missing evidence kinds: " + ",".join(sorted(missing))))
    acc = comp.get("accepted_by")
    producers = set(goal.get("producers") or []) | ({comp["claimed_by"]} if comp.get("claimed_by") else set())
    if not acc:
        reasons.append(("acceptance", "no independent acceptance"))
    elif acc in producers:
        reasons.append(("evidence", "acceptor is the producer"))
    ae = comp.get("acceptance_evidence")
    if not (ae and ae.get("path") and isinstance(ae.get("sha256"), str) and len(ae["sha256"]) == 64):
        reasons.append(("acceptance", "acceptance evidence not bound by path+sha256"))
    return (not reasons), reasons


def _boundary_valid(b, known_ids):
    missing = [k for k in BOUNDARY_FIELDS if not b.get(k)]
    if not b.get("affected_actions"):
        missing.append("affected_actions")
    else:
        unknown = [x for x in b["affected_actions"]
                   if x not in known_ids and not str(x).startswith("__dep__:") and x != "__plan__"]
        if unknown:
            missing.append("affected_actions_unknown:" + ",".join(sorted(unknown)))
    return missing


def check(state, now=None):
    pol = dict(DEFAULT_POLICY)
    pol.update(state.get("policy") or {})
    now_s = parse_ts(now or state["as_of"])
    as_of_s = parse_ts(state["as_of"])
    contexts = state.get("contexts") or {}
    goals = state.get("goals") or []
    actions = state.get("actions") or []
    deps = state.get("dependencies") or []
    bounds = state.get("boundaries") or []
    ledger = {r["key"] for r in state.get("recovery_ledger") or []}
    funding = state.get("funding") or {}
    stale_state = (now_s - as_of_s) > pol["max_state_age_s"]

    by_goal_actions, by_goal_deps, by_goal_bounds = {}, {}, {}
    for a in actions:
        by_goal_actions.setdefault(a["goal"], []).append(a)
    for d in deps:
        by_goal_deps.setdefault(d["goal"], []).append(d)
    for b in bounds:
        by_goal_bounds.setdefault(b["goal"], []).append(b)
    action_by_id = {a["id"]: a for a in actions}

    # global duplicate-effect scan: same idempotency key live in more than one open action
    live_keys = {}
    for a in actions:
        if a.get("status") in ("running", "scheduled", "ready") and a.get("idempotency_key"):
            live_keys.setdefault(a["idempotency_key"], []).append(a["id"])
    dup_ids = set()
    for k, ids in live_keys.items():
        if len(ids) > 1:
            dup_ids.update(sorted(ids)[1:])  # the lowest id keeps the effect; later ones are suppressed

    funding_exhausted = bool(funding) and funding.get("spent_usd", 0) >= funding.get("limit_usd", float("inf"))

    out_goals, findings = [], []
    for g in goals:
        gid = g["id"]
        ctx = g.get("context")
        ent = set((contexts.get(ctx) or {}).get("entitled_executors") or [])
        gf = []
        status = g.get("status")

        # ---- admission
        if status == "active" and not g.get("authority_ref"):
            gf.append(_f(gid, "UNAUTHORISED_ADMISSION", gid, "breaks_invariant",
                         "Goal has no authority_ref; held, nothing executes", "REJECT_ADMISSION", "noauth"))
            out_goals.append(_goal_row(g, "VIOLATION", [], gf))
            findings += gf
            continue

        # ---- completion claims and closures (false completion guard)
        awaiting = False
        if status in ("complete_claimed", "closed"):
            ok, reasons = _evidence_ok(g)
            texts = [t for _, t in reasons]
            if ok:
                if status == "complete_claimed":
                    gf.append(_f(gid, "VERIFIED_COMPLETE", gid, "info",
                                 "independent acceptance and required evidence verified", "CLOSE_AND_REDEPLOY",
                                 "acc:" + (g["completion"]["acceptance_evidence"]["sha256"])))
                out_goals.append(_goal_row(g, "COMPLETE_VERIFIED" if status == "complete_claimed" else "CLOSED_VERIFIED", [], gf))
                findings += gf
                continue
            producers = set(g.get("producers") or []) | ({(g.get("completion") or {}).get("claimed_by")} - {None})
            acc_dep = any(d.get("kind") == "acceptance" and d.get("status") != "consumed"
                          and d.get("owner") not in producers for d in by_goal_deps.get(gid, []))
            if status == "complete_claimed" and acc_dep and all(t == "acceptance" for t, _ in reasons):
                awaiting = True
                gf.append(_f(gid, "AWAITING_ACCEPTANCE", gid, "info",
                             "producer claim recorded; Goal stays open until independent acceptance", "RECONSIDER_GOAL",
                             "await"))
            else:
                gf.append(_f(gid, "FALSE_COMPLETION" if status == "complete_claimed" else "FALSE_CLOSURE", gid,
                             "breaks_invariant", "; ".join(texts), "REOPEN_AND_REQUIRE_EVIDENCE",
                             sha256_obj([status, texts])))
                out_goals.append(_goal_row(g, "VIOLATION", [], gf))
                findings += gf
                continue
        elif status != "active":
            out_goals.append(_goal_row(g, "NOT_ACTIVE", [], []))
            continue

        # ---- boundaries
        gacts_all = by_goal_actions.get(gid, [])
        held = set()
        valid_bounds = []
        for b in by_goal_bounds.get(gid, []):
            miss = _boundary_valid(b, {x["id"] for x in gacts_all} | {x["id"] for x in by_goal_deps.get(gid, [])})
            if miss:
                gf.append(_f(gid, "UNATTRIBUTABLE_BOUNDARY", b["id"], "defect",
                             "boundary lacks: " + ",".join(miss), "COMPLETE_BOUNDARY_FIELDS", sha256_obj([b["id"], miss])))
            else:
                valid_bounds.append(b)
                held.update(b["affected_actions"])

        sat = []
        gacts = by_goal_actions.get(gid, [])
        eligible_unscheduled = []
        for a in gacts:
            st = a.get("status")
            if st in ("done", "failed"):
                continue
            aid = a["id"]
            # rights
            if a.get("executor") and ent and a["executor"] not in ent:
                gf.append(_f(gid, "CONTEXT_RIGHTS_VIOLATION", aid, "defect",
                             f"executor {a['executor']} not entitled in {ctx}", "REASSIGN_ENTITLED",
                             sha256_obj([aid, a["executor"]])))
                continue
            # duplicate effect
            if aid in dup_ids:
                gf.append(_f(gid, "DUPLICATE_EFFECT_RISK", aid, "defect",
                             "idempotency key already live in another action", "SUPPRESS_DUPLICATE",
                             sha256_obj([aid, a.get("idempotency_key")])))
                continue
            if aid in held:
                continue  # affected work is held by an attributable boundary
            # prerequisites
            prereq_ok = all((action_by_id.get(p) or {}).get("status") == "done" for p in a.get("prereqs") or [])
            # protected-effect release
            rel_ok = (not a.get("release_required")) or bool(a.get("release_ref"))
            if a.get("release_required") and not rel_ok:
                gf.append(_f(gid, "RELEASE_MISSING_UNDECLARED", aid, "defect",
                             "protected effect without D007 release and without a boundary", "REQUEST_D007_RELEASE",
                             sha256_obj([aid, "norel"]), protected=True))
                continue
            cost = a.get("effect_cost_usd", 0) or 0
            fund_ok = not (cost and (funding_exhausted or
                                     (g.get("budget_usd") is not None and (g.get("spent_usd", 0) + cost) > g["budget_usd"])))
            if not fund_ok:
                gf.append(_f(gid, "FUNDING_LIMIT_UNDECLARED", aid, "defect",
                             "action cost exceeds funding limit and no boundary declared", "HOLD_FOR_FUNDING",
                             sha256_obj([aid, "fund", cost]), protected=True))
                continue
            if st == "running":
                hb = parse_ts(a.get("lease_heartbeat_at"))
                if hb is not None and now_s - hb <= pol["heartbeat_ttl_s"]:
                    sat.append("EXECUTING")
                else:
                    cp = (a.get("checkpoint") or {}).get("step", 0)
                    gf.append(_f(gid, "STALLED_EXECUTION", aid, "defect",
                                 f"lease heartbeat stale (>{pol['heartbeat_ttl_s']}s); checkpoint step {cp}",
                                 "RESUME_FROM_CHECKPOINT", sha256_obj([aid, cp, a.get("lease_heartbeat_at")])))
            elif st == "scheduled":
                tr = a.get("trigger") or {}
                trig_ok = bool(tr.get("id")) and tr.get("enabled") is True and tr.get("verified") is True
                due = parse_ts(a.get("due_at"))
                if not prereq_ok:
                    continue  # waits on prerequisite action; its own state satisfies the invariant
                if not trig_ok:
                    gf.append(_f(gid, "UNBOUND_SCHEDULE", aid, "defect",
                                 "scheduled action has no enabled verified trigger", "SCHEDULE_ELIGIBLE_ACTION",
                                 sha256_obj([aid, tr])))
                elif due is not None and now_s - due > pol["schedule_grace_s"]:
                    gf.append(_f(gid, "MISSED_SCHEDULE", aid, "defect",
                                 f"overdue by {now_s - due}s beyond grace", "RESUME_FROM_CHECKPOINT",
                                 sha256_obj([aid, a.get("due_at"), (a.get("checkpoint") or {}).get("step", 0)])))
                else:
                    sat.append("SCHEDULED")
                    if not a.get("executor"):
                        gf.append(_f(gid, "AWAITING_CAPACITY", aid, "info",
                                     "scheduled; no executor yet, waits for freed capacity (redeploy)",
                                     "RECONSIDER_GOAL", "cap"))
            elif st == "ready":
                if prereq_ok:
                    eligible_unscheduled.append(aid)

        if eligible_unscheduled:
            gf.append(_f(gid, "ELIGIBLE_ACTION_UNSCHEDULED", ",".join(eligible_unscheduled), "defect",
                         "eligible action has no schedule/executor"
                         + ("; Goal has an authority boundary, unaffected work must continue" if valid_bounds else ""),
                         "SCHEDULE_ELIGIBLE_ACTION", sha256_obj([gid, eligible_unscheduled])))

        # ---- dependencies
        for d in by_goal_deps.get(gid, []):
            did = d["id"]
            st = d.get("status")
            if st == "consumed":
                continue
            if did in held or ("__dep__:" + did) in held:
                continue  # dependency is the affected work of an attributable boundary
            landed = d.get("landed")
            if st == "landed" and landed:
                exp = d.get("expected_sha256")
                if exp and landed.get("sha256") != exp:
                    gf.append(_f(gid, "RETURN_SHA_MISMATCH", did, "defect",
                                 "landed return does not match expected sha; not consumed", "ROUTE_LEDGER_NEXT_ROUTE",
                                 sha256_obj([did, landed.get("sha256")])))
                else:
                    gf.append(_f(gid, "RETURN_LANDED_UNCONSUMED", did, "defect",
                                 f"return at {landed.get('path')} landed, not consumed", "CONSUME_RETURN_EXACT_PATH",
                                 sha256_obj([did, landed.get("sha256")])))
                continue
            rcpt = d.get("dispatch_receipt") or {}
            verified = bool(rcpt.get("path")) and isinstance(rcpt.get("sha256"), str) and len(rcpt["sha256"]) == 64 \
                and bool(d.get("owner")) and bool(d.get("expected_path"))
            if not verified:
                gf.append(_f(gid, "UNVERIFIED_DEPENDENCY", did, "defect",
                             "dependency lacks dispatch receipt/owner/expected path; claimed, not verified",
                             "ROUTE_LEDGER_NEXT_ROUTE", sha256_obj([did, "unverified"])))
                continue
            due = parse_ts(d.get("due_at"))
            if due is not None and now_s > due:
                attempts = len(d.get("route_attempts") or [])
                if attempts >= pol["max_route_attempts"]:
                    gf.append(_f(gid, "MISSING_RETURN_ROUTES_EXHAUSTED", did, "defect",
                                 f"{attempts} routes tried; owner action required", "DECLARE_BOUNDARY_OWNER_ACTION",
                                 sha256_obj([did, attempts, "exh"])))
                else:
                    gf.append(_f(gid, "MISSING_RETURN", did, "defect",
                                 f"return from {d['owner']} overdue by {now_s - due}s; attempt {attempts + 1}",
                                 "ROUTE_LEDGER_NEXT_ROUTE", sha256_obj([did, attempts, d.get("due_at")])))
            else:
                sat.append("EXTERNAL_DEPENDENCY")

        if valid_bounds:
            # a boundary satisfies the invariant only if it holds affected work and nothing else is idle
            sat.append("AUTHORITY_BOUNDARY")

        # ---- orphan / no next action
        has_any_open = any(a.get("status") not in ("done", "failed") for a in gacts) or \
            any(d.get("status") != "consumed" for d in by_goal_deps.get(gid, [])) or bool(valid_bounds)
        if not has_any_open:
            gf.append(_f(gid, "NO_NEXT_ACTION", gid, "breaks_invariant",
                         "active incomplete Goal with no action, dependency or boundary", "RECONSIDER_GOAL",
                         sha256_obj([gid, "orphan", len([a for a in gacts if a.get('status') == 'done'])])))

        if stale_state:
            gf.append(_f(gid, "STATE_STALE_UNVERIFIED", gid, "info",
                         f"state older than {pol['max_state_age_s']}s; classification UNVERIFIED", "RECONSIDER_GOAL",
                         sha256_obj([gid, state["as_of"]])))

        order = {n: i for i, n in enumerate(SATISFIERS)}
        sat = sorted(set(sat), key=lambda n: order[n])
        # An idle eligible action next to a boundary is overreach: boundary alone does not satisfy.
        if "AUTHORITY_BOUNDARY" in sat and eligible_unscheduled and len(sat) == 1:
            sat = []
        gstate = sat[0] if sat else "VIOLATION"
        if gstate == "VIOLATION" and not any(f["severity"] == "breaks_invariant" for f in gf):
            # make sure a violating Goal always carries at least one recovery path
            if not gf:
                gf.append(_f(gid, "NO_NEXT_ACTION", gid, "breaks_invariant", "no satisfying state", "RECONSIDER_GOAL",
                             sha256_obj([gid, "nosat"])))
        out_goals.append(_goal_row(g, gstate, sat, gf))
        findings += gf

    # ---- recovery items with idempotency / duplicate-effect protection
    recovery, suppressed = [], []
    seen = set()
    for f in findings:
        if f["code"] in ("STATE_STALE_UNVERIFIED", "AWAITING_ACCEPTANCE", "AWAITING_CAPACITY"):
            continue  # informational: classification flagged UNVERIFIED, no effect to route
        key = sha256_obj(["gpi-recovery", f["goal"], f["code"], f["subject"], f["_fp"]])
        item = {"idempotency_key": key, "goal": f["goal"], "code": f["code"], "subject": f["subject"],
                "pathway": f["pathway"], "pathway_basis": PATHWAYS[f["pathway"]],
                "protected_effect": f["protected_effect"],
                "requires": ("D007 release" if f["protected_effect"] else None)}
        if key in seen:
            continue
        seen.add(key)
        (suppressed if key in ledger else recovery).append(item)

    counts = {}
    for gr in out_goals:
        counts[gr["state"]] = counts.get(gr["state"], 0) + 1
    active_incomplete = [gr for gr in out_goals if gr["state"] in SATISFIERS or gr["state"] == "VIOLATION"]
    violations = [gr for gr in active_incomplete if gr["state"] == "VIOLATION"]
    return {
        "schema": "goal_persistence_candidate/v1",
        "checker_version": VERSION,
        "authority": "NON_AUTHORISING_CANDIDATE",
        "writes": "none (Worker alone writes Capsule, TRACE, queue state)",
        "as_of": state["as_of"],
        "evaluated_at": fmt_ts(now_s),
        "valid_until": fmt_ts(now_s + pol["valid_for_s"]),
        "input_state_sha256": sha256_obj(state),
        "policy": pol,
        "summary": {"counts": dict(sorted(counts.items())),
                    "active_incomplete": len(active_incomplete),
                    "violations": len(violations),
                    "invariant_holds": len(violations) == 0,
                    "recovery_items": len(recovery), "suppressed_duplicates": len(suppressed)},
        "goals": out_goals,
        "recovery": recovery,
        "suppressed": suppressed,
    }


def _goal_row(g, state, sat, gf):
    rows = []
    for f in gf:
        r = {k: v for k, v in f.items() if k != "_fp"}
        rows.append(r)
    return {"goal": g["id"], "context": g.get("context"), "work_object": g.get("work_object"),
            "state": state, "satisfied_by": sat, "findings": rows}


def dumps_candidate(cand) -> bytes:
    return canon_bytes(cand)
