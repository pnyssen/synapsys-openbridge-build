"""OFFLINE FIXTURE RUNTIME. Not the Worker, not n8n, not Odoo.

Simulates the existing pathways named in checker.PATHWAYS against a canonical state file so the
ten acceptance tests can run offline. Evidence from this module is `offline-fixture` only and can
never satisfy the operational gate.

Single writer inside the fixture: `Store.put` (stands in for the Worker, the only state writer).
All state is re-read from the file on every pass; nothing is carried in memory between cycles.
"""
import copy
import json
import os
import tempfile

from .canon import parse_ts, fmt_ts, sha256_obj
from .checker import check


class Crash(Exception):
    """Injected interruption (process/runtime loss)."""


class Store:
    def __init__(self, path):
        self.path = path

    def get(self):
        with open(self.path, "rb") as fh:
            return json.loads(fh.read().decode())

    def put(self, state):
        d = os.path.dirname(self.path) or "."
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".st-")
        with os.fdopen(fd, "wb") as fh:
            fh.write((json.dumps(state, sort_keys=True, indent=1) + "\n").encode())
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)


def _by_id(items, i):
    for x in items:
        if x["id"] == i:
            return x
    raise KeyError(i)


def ckpt_sha(aid, step):
    return sha256_obj(["ckpt", aid, step])


def last_valid_checkpoint(a):
    """Highest step whose recorded sha matches recomputation and whose predecessors are valid."""
    best = 0
    for c in sorted(a.get("checkpoints") or [], key=lambda c: c["step"]):
        if c["step"] == best + 1 and c["sha256"] == ckpt_sha(a["id"], c["step"]):
            best = c["step"]
        else:
            break
    return best


def run_steps(store, aid, executor, now, hooks=None):
    """Execute remaining steps of one action from its last valid checkpoint.
    Effects are idempotent by key; a crash between effect and checkpoint never duplicates the effect."""
    hooks = hooks or {}
    st = store.get()
    a = _by_id(st["actions"], aid)
    a["status"], a["executor"], a["lease_heartbeat_at"] = "running", executor, fmt_ts(now)
    store.put(st)
    start = last_valid_checkpoint(a)
    a.setdefault("resumes", []).append({"executor": executor, "from_step": start})
    store.put(st)
    total = a.get("steps_total", 1)
    for step in range(start + 1, total + 1):
        hk = hooks.get("before_effect")
        if hk:
            hk(aid, step)
        st = store.get()
        a = _by_id(st["actions"], aid)
        key = f"{a.get('idempotency_key') or aid}:{step}"
        if not any(e["key"] == key for e in st.setdefault("effect_log", [])):
            st["effect_log"].append({"key": key, "action": aid, "step": step, "executor": executor,
                                     "at": fmt_ts(now)})
            if a.get("effect_cost_usd"):
                g = _by_id(st["goals"], a["goal"])
                g["spent_usd"] = round(g.get("spent_usd", 0) + a["effect_cost_usd"] / total, 6)
                st.setdefault("funding", {})["spent_usd"] = round(
                    st["funding"].get("spent_usd", 0) + a["effect_cost_usd"] / total, 6)
        store.put(st)  # effect durable BEFORE checkpoint
        hk = hooks.get("before_checkpoint")
        if hk:
            hk(aid, step)
        st = store.get()
        a = _by_id(st["actions"], aid)
        if not any(c["step"] == step for c in a.setdefault("checkpoints", [])):
            a["checkpoints"].append({"step": step, "sha256": ckpt_sha(aid, step)})
        a["checkpoint"] = {"step": step}
        a["lease_heartbeat_at"] = fmt_ts(now)
        store.put(st)
    st = store.get()
    a = _by_id(st["actions"], aid)
    a["status"] = "done"
    prod = a.get("produces")
    if prod:
        g = _by_id(st["goals"], a["goal"])
        comp = g.setdefault("completion", {"evidence": []})
        comp.setdefault("evidence", [])
        if not any(e["kind"] == prod for e in comp["evidence"]):
            comp["evidence"].append({"kind": prod, "path": f"fixture/{aid}/{prod}.out",
                                     "sha256": sha256_obj(["out", aid, prod]), "by": executor})
        g.setdefault("producers", [])
        if executor not in g["producers"]:
            g["producers"].append(executor)
    store.put(st)


def _pick_executor(st, goal, prefer=None, exclude=()):
    ent = (st.get("contexts", {}).get(goal.get("context")) or {}).get("entitled_executors") or []
    if prefer and prefer in ent and prefer not in exclude:
        return prefer
    for e in ent:
        if e not in exclude:
            return e
    return None


# ---- recovery pathway handlers (fixture stand-ins; each mutates state through the single writer)
def h_resume(store, item, now, ctx):
    st = store.get()
    a = _by_id(st["actions"], item["subject"])
    g = _by_id(st["goals"], a["goal"])
    ex = _pick_executor(st, g, prefer=ctx.get("executor"), exclude=ctx.get("unavailable", ()))
    if not ex:
        return False
    store.put(st)
    run_steps(store, a["id"], ex, now, ctx.get("hooks"))
    return True


def h_consume(store, item, now, ctx):
    st = store.get()
    d = _by_id(st["dependencies"], item["subject"])
    land = d["landed"]
    d["status"] = "consumed"
    d["consumed_at"] = fmt_ts(now)
    st.setdefault("returns_consumed", []).append(land["sha256"])
    g = _by_id(st["goals"], d["goal"])
    orr = d.get("on_return") or {}
    comp = g.setdefault("completion", {"evidence": []})
    if orr.get("acceptance"):
        comp["accepted_by"] = d["owner"]
        comp["acceptance_evidence"] = {"path": land["path"], "sha256": land["sha256"]}
    if orr.get("evidence_kind"):
        comp.setdefault("evidence", []).append({"kind": orr["evidence_kind"], "path": land["path"],
                                                 "sha256": land["sha256"], "by": d["owner"]})
    store.put(st)
    return True


def h_route_next(store, item, now, ctx):
    st = store.get()
    d = _by_id(st["dependencies"], item["subject"])
    routes = d.get("routes") or []
    n = len(d.setdefault("route_attempts", []))
    route = routes[n] if n < len(routes) else "owner_escalation"
    d["route_attempts"].append({"route": route, "at": fmt_ts(now)})
    d["due_at"] = fmt_ts(now + st.get("policy", {}).get("route_ttl_s", 1800))
    if d.get("landed") and d.get("status") == "landed":
        d["landed"] = None
        d["status"] = "open"
    store.put(st)
    return True


def h_declare_boundary(store, item, now, ctx):
    st = store.get()
    d = _by_id(st["dependencies"], item["subject"])
    st.setdefault("boundaries", []).append({
        "id": f"B-{d['id']}", "goal": d["goal"], "effect": f"await return from {d['owner']}",
        "owner": d["owner"], "intervention": f"supply return at {d['expected_path']}",
        "expected_result": "return landed with expected sha", "restart_condition": "return landed and verified",
        "authority_ref": ctx.get("authority_ref", d.get("authority_ref", "AUTH-FIXTURE")),
        "affected_actions": list(d.get("blocks") or []) or ["__dep__:" + d["id"]], "raised_at": fmt_ts(now)})
    d["boundary_declared"] = True
    store.put(st)
    return True


def h_reopen(store, item, now, ctx):
    st = store.get()
    g = _by_id(st["goals"], item["subject"])
    g["status"] = "active"
    g["reopened_reason"] = item["code"]
    comp = g.setdefault("completion", {"evidence": []})
    comp.pop("claimed_by", None)
    comp.pop("accepted_by", None)
    comp.pop("acceptance_evidence", None)
    store.put(st)
    return True


def h_close(store, item, now, ctx):
    st = store.get()
    g = _by_id(st["goals"], item["subject"])
    g["status"] = "closed"
    freed = g.pop("resources", [])
    pool = st.setdefault("redeploy_pool", [])
    pool.extend(freed)
    store.put(st)
    return True


def h_schedule(store, item, now, ctx):
    st = store.get()
    for aid in str(item["subject"]).split(","):
        a = _by_id(st["actions"], aid)
        g = _by_id(st["goals"], a["goal"])
        a["status"] = "scheduled"
        a["trigger"] = {"id": f"trg-{aid}", "enabled": True, "verified": True}
        a["due_at"] = fmt_ts(now)
        if not a.get("executor"):
            a["executor"] = _pick_executor(st, g, prefer=ctx.get("executor"))
    store.put(st)
    return True


def h_reconsider(store, item, now, ctx):
    st = store.get()
    g = _by_id(st["goals"], item["goal"])
    plan = g.get("plan") or []
    if not plan:
        st.setdefault("boundaries", []).append({
            "id": f"B-PLAN-{g['id']}", "goal": g["id"], "effect": "no remaining plan items",
            "owner": "Navigator", "intervention": "plan next action for Work Object",
            "expected_result": "Work Object carries next eligible action", "restart_condition": "plan item added",
            "authority_ref": g["authority_ref"], "affected_actions": ["__plan__"], "raised_at": fmt_ts(now)})
        store.put(st)
        return True
    item0 = plan.pop(0)
    t = item0["type"]
    if t == "action":
        a = {k: v for k, v in item0.items() if k != "type"}
        a.update({"goal": g["id"], "status": "scheduled", "trigger": {"id": f"trg-{a['id']}", "enabled": True,
                                                                           "verified": True},
                  "due_at": fmt_ts(now + item0.get("delay_s", 0))})
        a.pop("delay_s", None)
        a["executor"] = a.get("executor") or _pick_executor(st, g, prefer=ctx.get("executor"))
        st["actions"].append(a)
    elif t == "dependency":
        d = {k: v for k, v in item0.items() if k != "type"}
        d.update({"goal": g["id"], "status": "open",
                  "dispatch_receipt": {"path": f"handoff/{d['owner']}/{d['id']}/MANIFEST.json",
                                       "sha256": sha256_obj(["dispatch", d["id"]])},
                  "due_at": fmt_ts(now + d.pop("ttl_s", 3600)), "route_attempts": []})
        st["dependencies"].append(d)
    elif t == "claim":
        g["status"] = "complete_claimed"
        comp = g.setdefault("completion", {"evidence": []})
        comp["claimed_by"] = ctx.get("executor") or (g.get("producers") or ["producer"])[-1]
        acc = item0.get("acceptance")
        if acc:
            d = {k: v for k, v in acc.items() if k != "type"}
            d.update({"goal": g["id"], "status": "open",
                      "dispatch_receipt": {"path": f"handoff/{d['owner']}/{d['id']}/MANIFEST.json",
                                           "sha256": sha256_obj(["dispatch", d["id"]])},
                      "due_at": fmt_ts(now + d.pop("ttl_s", 3600)), "route_attempts": []})
            st["dependencies"].append(d)
    store.put(st)
    return True


HANDLERS = {
    "RESUME_FROM_CHECKPOINT": h_resume,
    "CONSUME_RETURN_EXACT_PATH": h_consume,
    "ROUTE_LEDGER_NEXT_ROUTE": h_route_next,
    "DECLARE_BOUNDARY_OWNER_ACTION": h_declare_boundary,
    "REOPEN_AND_REQUIRE_EVIDENCE": h_reopen,
    "CLOSE_AND_REDEPLOY": h_close,
    "SCHEDULE_ELIGIBLE_ACTION": h_schedule,
    "RECONSIDER_GOAL": h_reconsider,
}
# pathways routed to a human/owner or protected: the fixture records them but never self-executes.
ROUTED_ONLY = {"REQUEST_D007_RELEASE", "HOLD_FOR_FUNDING", "REASSIGN_ENTITLED", "SUPPRESS_DUPLICATE",
               "COMPLETE_BOUNDARY_FIELDS", "REJECT_ADMISSION"}


def run_scheduled(store, now, ctx):
    """Existing execution cycle: run due, eligible, scheduled actions (any executor already entitled)."""
    did = False
    st = store.get()
    cand = check(st, fmt_ts(now))
    blocked = {f["subject"] for gr in cand["goals"] for f in gr["findings"]
               if f["code"] in ("DUPLICATE_EFFECT_RISK", "CONTEXT_RIGHTS_VIOLATION", "RELEASE_MISSING_UNDECLARED",
                                "FUNDING_LIMIT_UNDECLARED")}
    ready = []
    for a in st["actions"]:
        if a["status"] != "scheduled" or a["id"] in blocked:
            continue
        g = _by_id(st["goals"], a["goal"])
        if g["status"] not in ("active", "complete_claimed"):
            continue
        tr = a.get("trigger") or {}
        if not (tr.get("enabled") and tr.get("verified")):
            continue
        if parse_ts(a.get("due_at")) > now:
            continue
        if any(_by_id(st["actions"], p)["status"] != "done" for p in a.get("prereqs") or []):
            continue
        if a.get("release_required") and not a.get("release_ref"):
            continue
        if any(a["id"] in b.get("affected_actions", []) for b in st.get("boundaries", [])
               if b["goal"] == a["goal"]):
            continue
        ent = (st["contexts"].get(g["context"]) or {}).get("entitled_executors") or []
        if a.get("executor") not in ent:
            continue
        ready.append(a["id"])
    for aid in ready:
        a = _by_id(store.get()["actions"], aid)
        try:
            run_steps(store, aid, a["executor"], now, ctx.get("hooks"))
        except Crash:
            if not ctx.get("isolate_crashes"):
                raise
        did = True
    return did


def redeploy(store, now, ctx):
    st = store.get()
    pool = st.get("redeploy_pool") or []
    did = False
    for a in st["actions"]:
        if pool and a["status"] in ("ready", "scheduled") and not a.get("executor"):
            a["executor"] = pool.pop(0)
            a["status"] = "scheduled"
            a["trigger"] = {"id": f"trg-{a['id']}", "enabled": True, "verified": True}
            a["due_at"] = fmt_ts(now)
            a.setdefault("redeployed_from_pool", True)
            did = True
    if did:
        store.put(st)
    return did


def run_cycle(path, now, ctx=None, max_passes=12):
    """One execution cycle: fresh read, check, apply recovery via existing pathways, run due work,
    repeat until quiescent (event-driven continuation: a landed return flows on within the cycle)."""
    ctx = ctx or {}
    store = Store(path)
    log = []
    productive = False
    for p in range(max_passes):
        st = store.get()
        st["as_of"] = fmt_ts(now)
        store.put(st)
        before = sha256_obj(_progress_view(store.get()))
        cand = check(store.get(), fmt_ts(now))
        applied = []
        for item in cand["recovery"]:
            h = HANDLERS.get(item["pathway"])
            if item["pathway"] in ROUTED_ONLY or h is None:
                applied.append({"pathway": item["pathway"], "code": item["code"], "routed_only": True})
                continue
            if h(store, item, now, ctx):
                applied.append({"pathway": item["pathway"], "code": item["code"], "subject": item["subject"]})
                st2 = store.get()
                st2.setdefault("recovery_ledger", []).append(
                    {"key": item["idempotency_key"], "issued_at": fmt_ts(now), "pathway": item["pathway"]})
                store.put(st2)
        ran = run_scheduled(store, now, ctx)
        rd = redeploy(store, now, ctx)
        after = sha256_obj(_progress_view(store.get()))
        log.append({"pass": p, "applied": applied, "ran_scheduled": ran, "redeployed": rd})
        if after != before:
            productive = True
        if after == before and not ran and not rd:
            break
    final = check(store.get(), fmt_ts(now))
    return {"passes": log, "productive": productive, "final": final}


def _progress_view(st):
    """State digest excluding bookkeeping that changes every pass (as_of, ledger)."""
    v = copy.deepcopy(st)
    v.pop("as_of", None)
    v.pop("recovery_ledger", None)
    return v


def land_return(path, dep_id, ret_path, ret_sha, now):
    """Event: an owner return landed at its exact path (stands in for the lane/n8n/Worker landing check)."""
    store = Store(path)
    st = store.get()
    d = _by_id(st["dependencies"], dep_id)
    d["landed"] = {"path": ret_path, "sha256": ret_sha, "at": fmt_ts(now)}
    d["status"] = "landed"
    store.put(st)
