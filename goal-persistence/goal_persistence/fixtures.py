"""Realistic canonical-state fixtures (shape follows Odoo Work Object / Goal Anchor / WM state).
Names mirror the real ecosystem (CTX ids, lanes, handoff paths) but carry no live data."""
import copy

NOW = "2026-12-19T06:00:00Z"
CTX = {
    "CTX-SS": {"entitled_executors": ["claude-code", "codex-t1", "claude-worker"]},
    "CTX-PW": {"entitled_executors": ["claude-code", "claude-worker"]},
    "CTX-AV": {"entitled_executors": ["claude-worker"]},
}


def base_state(as_of=NOW):
    return {"schema": "goal_persistence_state/v1", "as_of": as_of,
            "policy": {"route_ttl_s": 1800},
            "contexts": copy.deepcopy(CTX),
            "funding": {"limit_usd": 5.0, "spent_usd": 0.0},
            "goals": [], "actions": [], "dependencies": [], "boundaries": [],
            "returns_consumed": [], "recovery_ledger": [], "effect_log": [], "redeploy_pool": []}


def goal(gid, ctx="CTX-SS", plan=None, required=("test_report",), **kw):
    g = {"id": gid, "context": ctx, "work_object": f"WO-{gid}", "status": "active",
         "authority_ref": f"AUTH-{gid}", "required_evidence": list(required), "budget_usd": 2.0,
         "spent_usd": 0.0, "plan": plan or [], "completion": {"evidence": []}, "resources": []}
    g.update(kw)
    return g


def action(aid, gid, steps=3, executor="claude-code", status="scheduled", due=NOW, produces=None, **kw):
    a = {"id": aid, "goal": gid, "status": status, "executor": executor, "steps_total": steps,
         "idempotency_key": f"idem-{aid}", "checkpoints": [], "prereqs": [],
         "trigger": {"id": f"trg-{aid}", "enabled": True, "verified": True}, "due_at": due}
    if produces:
        a["produces"] = produces
    a.update(kw)
    return a


def acceptance_dep(did, gid, owner="d009"):
    return {"type": "dependency", "id": did, "kind": "acceptance", "owner": owner,
            "expected_path": f"RETURNS/RETURN_{owner.upper()}_{did}.md", "ttl_s": 7200,
            "routes": ["pinned_github_folder", "wm_mirror", "owner_escalation"],
            "on_return": {"acceptance": True}}
