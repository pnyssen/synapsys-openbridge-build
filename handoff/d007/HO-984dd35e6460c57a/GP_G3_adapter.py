"""G3 read-only state adapter: raw canonical sources -> goal_persistence_state/v1.

PURE transform. It performs NO I/O and holds NO credentials: an entitled lane reads the sources
read-only (Odoo search_read, WM sp_read, handoff manifests) and passes the parsed documents in.
Unknown stays unknown: nothing is inferred into a satisfier. In particular an Odoo Work Object's
x_expected_return_ref or x_next_action text is NOT a dependency or an action; only a verified
dispatch receipt, a bound trigger, a lease, or a structured boundary can satisfy the invariant.
"""
from .canon import parse_ts, fmt_ts, sha256_obj

REG_STATUS = {"active": "active", "complete": "closure_unverified", "draft": "inactive", "archived": "inactive"}


def _ctx(row):
    c = row.get("x_context_id")
    return c[1] if isinstance(c, (list, tuple)) and len(c) > 1 else None


def build_state(src, now):
    now_s = parse_ts(now)
    rep = {"unknown": [], "closure_unverified": [], "inactive": 0, "expected_return_without_dispatch": [],
           "waiting_packets_without_delivery": [], "lanes_without_lease_registry": True}
    goals, actions, deps, bounds = [], [], [], []
    code_to_goal = {}
    for r in src.get("work_objects", []):
        code = r["x_work_object_code"]
        kind = REG_STATUS.get(r.get("x_status"), "inactive")
        if kind == "closure_unverified":
            rep["closure_unverified"].append(code)   # register 'complete' carries no independent acceptance evidence
            kind = "inactive"
        if kind == "inactive":
            rep["inactive"] += 1
            goals.append({"id": code, "context": _ctx(r), "work_object": code, "status": "inactive"})
            continue
        auth = r.get("x_authority_state") or None
        g = {"id": code, "context": _ctx(r), "work_object": code, "status": "active", "authority_ref": auth,
             "required_evidence": [], "completion": {"evidence": []}, "producers": []}
        goals.append(g)
        code_to_goal[code] = g
        if r.get("x_expected_return_ref"):
            rep["expected_return_without_dispatch"].append(code)
    returned = {}
    for rc in (src.get("queue_gate") or {}).get("return_consumption", []):
        returned[rc["expected_return"]] = rc["sha256"]
    present = src.get("returns_present") or {}
    for h in src.get("handoffs", []):
        wo = h.get("work_object")
        if wo not in code_to_goal:
            rep["unknown"].append("handoff %s names no active Work Object" % h.get("id"))
            continue
        d = {"id": h["id"], "goal": wo, "kind": h.get("kind", "return"), "owner": h["owner"],
             "expected_path": h["expected_return"], "status": "open",
             "dispatch_receipt": {"path": "handoff/%s/%s/MANIFEST.json" % (h["owner"], h["id"]),
                                  "sha256": h["manifest_sha256"]},
             "due_at": h.get("due_at"), "route_attempts": h.get("route_attempts", []),
             "routes": h.get("routes", [])}
        p = present.get(h["expected_return"])
        if p and h["expected_return"] in returned and returned[h["expected_return"]] == p["sha256"]:
            d["status"] = "consumed"
        elif p:
            d["status"] = "landed"
            d["landed"] = {"path": h["expected_return"], "sha256": p["sha256"]}
        deps.append(d)
    for pid in ((src.get("queue_gate") or {}).get("work_waiting") or {}).get("ids", []):
        if not any(h.get("packet_id") == pid for h in src.get("handoffs", [])):
            rep["waiting_packets_without_delivery"].append(pid)
    for t in src.get("triggers", []):
        if t.get("work_object") in code_to_goal:
            actions.append({"id": "TRG-" + t["id"], "goal": t["work_object"], "status": "scheduled",
                            "executor": t.get("executor"), "due_at": t["next_run_at"],
                            "trigger": {"id": t["id"], "enabled": t.get("enabled"), "verified": t.get("verified")},
                            "steps_total": 1, "idempotency_key": "trg:" + t["id"]})
    for l in src.get("leases", []):
        if l.get("goal") in code_to_goal:
            actions.append({"id": l["action"], "goal": l["goal"], "status": "running", "executor": l["executor"],
                            "lease_heartbeat_at": l["heartbeat_at"], "checkpoint": {"step": l.get("step", 0)},
                            "steps_total": l.get("steps_total", 1), "idempotency_key": l.get("idempotency_key", l["action"])})
    for b in src.get("boundaries", []):
        if b.get("goal") in code_to_goal:
            bounds.append(dict(b))
    if not src.get("triggers"):
        rep["unknown"].append("no verified Worker/n8n trigger supplied: SCHEDULED cannot be established")
    if not src.get("contexts"):
        rep["unknown"].append("context entitlements not supplied: rights checks skipped")
    qg = src.get("queue_gate") or {}
    state = {"schema": "goal_persistence_state/v1", "as_of": fmt_ts(now_s),
             "policy": src.get("policy", {}), "contexts": src.get("contexts", {}),
             "funding": src.get("funding", {}), "goals": goals, "actions": actions, "dependencies": deps,
             "boundaries": bounds, "returns_consumed": sorted(set(returned.values())), "recovery_ledger":
             src.get("recovery_ledger", []), "effect_log": [], "redeploy_pool": []}
    if not src.get("funding"):
        rep["unknown"].append("funding meter UNKNOWN: funding limits not evaluated")
    rep["source_identities"] = {
        "queue_gate_sha256": sha256_obj(qg) if qg else None,
        "work_objects": len(src.get("work_objects", [])), "handoffs": len(src.get("handoffs", [])),
        "triggers": len(src.get("triggers", [])), "leases": len(src.get("leases", []))}
    return state, rep
