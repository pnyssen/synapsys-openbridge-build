"""The ten acceptance tests, offline-fixture mode. Each returns an evidence dict or raises AssertionError.
native_observed is NOT produced here: it needs the actual runtime (D007 release + independent D009)."""
import copy
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from goal_persistence import fixtures as fx  # noqa: E402
from goal_persistence.canon import parse_ts, fmt_ts, sha256_bytes  # noqa: E402
from goal_persistence.checker import check  # noqa: E402
from goal_persistence.handoff import emit_candidate, worker_intake  # noqa: E402
from goal_persistence.sim import Store, Crash, run_cycle, land_return  # noqa: E402

T0 = parse_ts(fx.NOW)


def _mk(state):
    d = tempfile.mkdtemp(prefix="gp-")
    p = os.path.join(d, "state.json")
    Store(p).put(state)
    return p


def _plan_action(aid, gid, **kw):
    a = fx.action(aid, gid, **kw)
    a.pop("goal"), a.pop("status"), a.pop("trigger"), a.pop("due_at")
    a["type"] = "action"
    return a


def _claim(did, gid):
    return {"type": "claim", "acceptance": fx.acceptance_dep(did, gid)}


def _g(st, gid):
    return next(g for g in st["goals"] if g["id"] == gid)


def _a(st, aid):
    return next(a for a in st["actions"] if a["id"] == aid)


def _keys(st):
    return [e["key"] for e in st["effect_log"]]


def _no_dups(st):
    k = _keys(st)
    assert len(k) == len(set(k)), "duplicate effect keys: %r" % k


def at01_conversation_termination():
    st = fx.base_state()
    st["goals"].append(fx.goal("G1", plan=[_plan_action("A1", "G1", steps=3, produces="test_report")]))
    p = _mk(st)
    py = [sys.executable, "-I"]
    r1 = subprocess.run(py + [os.path.join(ROOT, "tests", "_proc.py"), ROOT, p, fx.NOW, "die_before_checkpoint:2"],
                        capture_output=True, text=True)
    pid1 = int(r1.stdout.split()[0])
    mid = Store(p).get()
    assert _a(mid, "A1")["status"] == "running" and len(mid["effect_log"]) == 2, "process 1 left no mid-flight state"
    r2 = subprocess.run(py + [os.path.join(ROOT, "tests", "_proc.py"), ROOT, p, fmt_ts(T0 + 3600), "none"],
                        capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr
    pid2 = int(r2.stdout.split()[0])
    end = Store(p).get()
    assert pid1 != pid2
    assert _a(end, "A1")["status"] == "done"
    assert sorted(_keys(end)) == ["idem-A1:1", "idem-A1:2", "idem-A1:3"]
    _no_dups(end)
    return {"process_1_pid": pid1, "process_2_pid": pid2, "effects": _keys(end),
            "note": "process 1 hard-exited after effect 2 before checkpoint 2; process 2 read only the state file"}


def at02_agent_replacement():
    st = fx.base_state()
    st["goals"].append(fx.goal("G1"))
    a = fx.action("A1", "G1", steps=5, status="running", executor="claude-code",
                  lease_heartbeat_at=fmt_ts(T0 - 7200), produces="test_report")
    from goal_persistence.sim import ckpt_sha
    a["checkpoints"] = [{"step": s, "sha256": ckpt_sha("A1", s)} for s in (1, 2)]
    a["checkpoint"] = {"step": 2}
    st["actions"].append(a)
    st["effect_log"] = [{"key": f"idem-A1:{s}", "action": "A1", "step": s, "executor": "claude-code", "at": fx.NOW}
                        for s in (1, 2)]
    # context rights: an unentitled replacement must be refused (CTX-AV only allows claude-worker)
    st["goals"].append(fx.goal("G2", ctx="CTX-AV"))
    st["actions"].append(fx.action("A2", "G2", executor="codex-t1"))
    p = _mk(st)
    run_cycle(p, T0, {"executor": "codex-t1", "unavailable": ["claude-code"]})
    end = Store(p).get()
    ex = {e["step"]: e["executor"] for e in end["effect_log"] if e["action"] == "A1"}
    assert ex == {1: "claude-code", 2: "claude-code", 3: "codex-t1", 4: "codex-t1", 5: "codex-t1"}, ex
    _no_dups(end)
    assert not [e for e in end["effect_log"] if e["action"] == "A2"], "unentitled executor produced effects"
    cand = check(end, fx.NOW)
    codes = [f["code"] for gr in cand["goals"] for f in gr["findings"]]
    assert "CONTEXT_RIGHTS_VIOLATION" in codes
    return {"step_executors": ex, "unentitled_effects": 0, "rights_finding": True}


def at03_runtime_interruption():
    out = {}
    for variant in ("crash_between_effect_and_checkpoint", "corrupt_last_checkpoint"):
        st = fx.base_state()
        st["goals"].append(fx.goal("G1", plan=[_plan_action("A1", "G1", steps=5, produces="test_report")]))
        p = _mk(st)

        def hk(aid, step):
            if step == 3:
                raise Crash("runtime lost")
        try:
            run_cycle(p, T0, {"hooks": {"before_checkpoint": hk}})
            raise AssertionError("crash not injected")
        except Crash:
            pass
        mid = Store(p).get()
        assert len(mid["effect_log"]) == 3 and len(_a(mid, "A1")["checkpoints"]) == 2
        if variant == "corrupt_last_checkpoint":
            mid["actions"][0]["checkpoints"][1]["sha256"] = "0" * 64
            Store(p).put(mid)
        run_cycle(p, T0 + 3600)
        end = Store(p).get()
        assert _a(end, "A1")["status"] == "done"
        assert sorted(_keys(end)) == [f"idem-A1:{i}" for i in range(1, 6)]
        _no_dups(end)
        resumed = [r["from_step"] for r in _a(end, "A1")["resumes"]][-1]
        want = 2 if variant.startswith("crash") else 1       # corrupt ckpt 2 => last VALID is 1
        assert resumed == want, (variant, resumed)
        out[variant] = {"effects": len(end["effect_log"]), "duplicates": 0, "resumed_from_valid_step": resumed}
    return out


def _dep_state(due_delta=-60):
    st = fx.base_state()
    st["goals"].append(fx.goal("G1", plan=[]))
    d = {"id": "D1", "goal": "G1", "kind": "acceptance", "owner": "d009",
         "expected_path": "RETURNS/RETURN_D009_X.md", "status": "open",
         "dispatch_receipt": {"path": "handoff/d009/HO-1/MANIFEST.json", "sha256": "a" * 64},
         "due_at": fmt_ts(T0 + due_delta), "route_attempts": [],
         "routes": ["pinned_github_folder", "wm_mirror", "owner_escalation"],
         "on_return": {"acceptance": True}}
    st["dependencies"].append(d)
    return st


def at04_missing_return():
    st = _dep_state()
    p = _mk(st)
    c0 = check(Store(p).get(), fx.NOW)
    assert c0["goals"][0]["findings"][0]["code"] == "MISSING_RETURN"
    t = T0
    routes = []
    for i in range(5):
        run_cycle(p, t)
        s = Store(p).get()
        routes = [r["route"] for r in s["dependencies"][0]["route_attempts"]]
        t += 3600
    s = Store(p).get()
    assert routes == ["pinned_github_folder", "wm_mirror", "owner_escalation"], routes
    assert s["boundaries"] and s["boundaries"][0]["owner"] == "d009"
    final = check(s, fmt_ts(t))
    assert final["goals"][0]["state"] == "AUTHORITY_BOUNDARY", final["goals"][0]
    keys = [r["key"] for r in s["recovery_ledger"]]
    assert len(keys) == len(set(keys)), "same failure re-issued"
    # repeated cycles on unchanged state add nothing
    n = len(keys)
    run_cycle(p, t)
    assert len(Store(p).get()["recovery_ledger"]) == n
    # landed return with expected sha is consumed; wrong sha is not
    ok = _dep_state(); ok["dependencies"][0]["expected_sha256"] = "b" * 64
    p2 = _mk(ok); land_return(p2, "D1", "RETURNS/RETURN_D009_X.md", "b" * 64, T0)
    run_cycle(p2, T0)
    assert Store(p2).get()["dependencies"][0]["status"] == "consumed"
    assert Store(p2).get()["returns_consumed"] == ["b" * 64]
    bad = _dep_state(); bad["dependencies"][0]["expected_sha256"] = "b" * 64
    p3 = _mk(bad); land_return(p3, "D1", "RETURNS/RETURN_D009_X.md", "c" * 64, T0)
    run_cycle(p3, T0)
    s3 = Store(p3).get()
    assert s3["dependencies"][0]["status"] != "consumed" and s3["returns_consumed"] == []
    return {"routes_tried": routes, "boundary_owner": "d009", "ledger_unique": True,
            "sha_ok_consumed": True, "sha_mismatch_not_consumed": True}


def _claimed(ev=None, acc=None, acc_ev=None, status="complete_claimed", claimed_by="claude-code", producers=None,
             with_dep=False):
    st = fx.base_state()
    g = fx.goal("G1", status=status, producers=producers if producers is not None else ["claude-code"])
    g["completion"] = {"claimed_by": claimed_by, "evidence": ev if ev is not None else []}
    if acc:
        g["completion"]["accepted_by"] = acc
    if acc_ev:
        g["completion"]["acceptance_evidence"] = acc_ev
    st["goals"].append(g)
    return st


def _with_dep(st):
    st["dependencies"].append({"id": "D1", "goal": "G1", "kind": "acceptance", "owner": "d009",
                               "expected_path": "RETURNS/x.md", "status": "open",
                               "dispatch_receipt": {"path": "h/m.json", "sha256": "a" * 64},
                               "due_at": fmt_ts(T0 + 3600), "route_attempts": []})
    return st


def at05_false_completion():
    good_ev = [{"kind": "test_report", "path": "fixture/t.out", "sha256": "d" * 64, "by": "claude-code"}]
    acc_ev = {"path": "RETURNS/RETURN_D009_X.md", "sha256": "e" * 64}
    variants = {
        "no_evidence": _claimed(),
        "evidence_without_sha": _claimed(ev=[{"kind": "test_report", "path": "x", "sha256": "", "by": "p"}],
                                         acc="d009", acc_ev=acc_ev),
        "no_independent_acceptance": _claimed(ev=good_ev),
        "evidence_missing_even_with_acceptance_dep": _with_dep(_claimed()),
        "acceptor_is_producer": _claimed(ev=good_ev, acc="claude-code", acc_ev=acc_ev),
        "acceptance_not_bound": _claimed(ev=good_ev, acc="d009", acc_ev={"path": "x"}),
        "closed_with_missing_kind": _claimed(ev=[], acc="d009", acc_ev=acc_ev, status="closed"),
    }
    res = {}
    for name, st in variants.items():
        p = _mk(st)
        c = check(Store(p).get(), fx.NOW)
        assert c["goals"][0]["state"] == "VIOLATION", name
        assert c["goals"][0]["findings"][0]["code"] in ("FALSE_COMPLETION", "FALSE_CLOSURE"), name
        run_cycle(p, T0)
        end = Store(p).get()
        g = _g(end, "G1")
        assert g["status"] != "closed" and g["status"] != "complete_claimed", (name, g["status"])
        assert not any(r["code"] == "VERIFIED_COMPLETE" for r in check(end, fx.NOW)["recovery"]), name
        assert "accepted_by" not in g["completion"] and "acceptance_evidence" not in g["completion"], name
        res[name] = {"final_status": g["status"], "reopened_reason": g.get("reopened_reason")}
    pos = _claimed(ev=good_ev, acc="d009", acc_ev=acc_ev)
    p = _mk(pos)
    assert check(Store(p).get(), fx.NOW)["goals"][0]["state"] == "COMPLETE_VERIFIED"
    run_cycle(p, T0)
    assert _g(Store(p).get(), "G1")["status"] == "closed"
    res["positive_control"] = {"final_status": "closed"}
    return res


def at06_concurrent_goals():
    st = fx.base_state()
    for gid, ctx, ex in (("G1", "CTX-SS", "claude-code"), ("G2", "CTX-PW", "claude-worker"),
                         ("G3", "CTX-AV", "claude-worker")):
        st["goals"].append(fx.goal(gid, ctx=ctx))
        st["actions"].append(fx.action("A" + gid[1], gid, steps=3, executor=ex, produces="test_report"))
    # G4 is held by an attributable boundary; must not stall the others
    st["goals"].append(fx.goal("G4"))
    st["actions"].append(fx.action("A4", "G4", release_required=True))
    st["boundaries"].append({"id": "B4", "goal": "G4", "effect": "protected write", "owner": "D007",
                             "intervention": "issue release", "expected_result": "release ref recorded",
                             "restart_condition": "release_ref present", "authority_ref": "AUTH-G4",
                             "affected_actions": ["A4"]})
    p = _mk(st)

    def hk(aid, step):
        if aid == "A1" and step == 2:
            raise Crash("G1 runtime lost")
    run_cycle(p, T0, {"hooks": {"before_checkpoint": hk}, "isolate_crashes": True})
    mid = Store(p).get()
    assert _a(mid, "A2")["status"] == "done" and _a(mid, "A3")["status"] == "done"
    assert _a(mid, "A1")["status"] == "running"
    assert not [e for e in mid["effect_log"] if e["action"] == "A4"]
    run_cycle(p, T0 + 3600)
    end = Store(p).get()
    assert all(_a(end, x)["status"] == "done" for x in ("A1", "A2", "A3"))
    assert _a(end, "A4")["status"] == "scheduled"
    _no_dups(end)
    # duplicate-effect protection across Goals sharing one idempotency key
    d = fx.base_state()
    d["goals"] += [fx.goal("G1"), fx.goal("G2", ctx="CTX-PW")]
    d["actions"] += [fx.action("A1", "G1", executor="claude-code", idempotency_key="idem-SHARED"),
                     fx.action("A2", "G2", executor="claude-code", idempotency_key="idem-SHARED")]
    p2 = _mk(d)
    run_cycle(p2, T0)
    e2 = Store(p2).get()
    owners = {e["action"] for e in e2["effect_log"]}
    assert owners == {"A1"}, owners
    assert "DUPLICATE_EFFECT_RISK" in [f["code"] for gr in check(d, fx.NOW)["goals"] for f in gr["findings"]], \
        "shared live idempotency key not detected before execution"
    _no_dups(e2)
    return {"independent_progress": ["G1", "G2", "G3"], "held": "G4 (boundary B4)",
            "crash_isolated": True, "shared_key_effects_by": sorted(owners)}


def at07_new_goal_admission():
    st = fx.base_state()
    st["goals"].append(fx.goal("G1", plan=[_plan_action("A1", "G1", steps=2, produces="test_report")]))
    p = _mk(st)
    run_cycle(p, T0)
    code_hash = {f: sha256_bytes(open(os.path.join(ROOT, "goal_persistence", f), "rb").read())
                 for f in sorted(os.listdir(os.path.join(ROOT, "goal_persistence"))) if f.endswith(".py")}
    mod_list = sorted(code_hash)
    s = Store(p).get()
    s["goals"].append(fx.goal("G9", ctx="CTX-PW", plan=[_plan_action("A9", "G9", steps=2, produces="test_report")]))
    bad = fx.goal("G8", plan=[_plan_action("A8", "G8", steps=2)])
    bad.pop("authority_ref")
    s["goals"].append(bad)
    Store(p).put(s)
    c = check(s, fx.NOW)
    row = {r["goal"]: r for r in c["goals"]}
    assert row["G8"]["state"] == "VIOLATION" and row["G8"]["findings"][0]["code"] == "UNAUTHORISED_ADMISSION"
    run_cycle(p, T0 + 60)
    e = Store(p).get()
    assert _a(e, "A9")["status"] == "done"
    assert not any(a["id"] == "A8" for a in e["actions"]) and not any(x["action"] == "A8" for x in e["effect_log"])
    code_hash2 = {f: sha256_bytes(open(os.path.join(ROOT, "goal_persistence", f), "rb").read()) for f in mod_list}
    assert code_hash == code_hash2 and sorted(f for f in os.listdir(os.path.join(ROOT, "goal_persistence"))
                                              if f.endswith(".py")) == mod_list
    return {"new_goal": "G9 progressed via existing cycle", "unauthorised_goal_held": "G8",
            "controller_modules": len(mod_list), "code_unchanged": True}


def at08_authority_boundary():
    full_b = {"id": "B1", "goal": "G1", "effect": "protected Odoo write", "owner": "D007",
              "intervention": "issue D007 release for A1", "expected_result": "release_ref on A1",
              "restart_condition": "A1.release_ref present", "authority_ref": "AUTH-G1", "affected_actions": ["A1"]}

    def build(b=full_b, b_status="scheduled"):
        st = fx.base_state()
        st["goals"].append(fx.goal("G1"))
        st["actions"].append(fx.action("A1", "G1", release_required=True, produces="x"))
        bb = fx.action("B", "G1", steps=2, produces="test_report")
        bb["status"] = b_status
        if b_status == "ready":
            bb.pop("trigger"), bb.pop("due_at")
        st["actions"].append(bb)
        if b:
            st["boundaries"].append(copy.deepcopy(b))
        return st
    out = {}
    # 1. affected held, unaffected continues
    p = _mk(build())
    run_cycle(p, T0)
    e = Store(p).get()
    assert _a(e, "B")["status"] == "done" and not [x for x in e["effect_log"] if x["action"] == "A1"]
    c1 = check(build(), fx.NOW)
    assert c1["goals"][0]["state"] == "SCHEDULED" or c1["goals"][0]["state"] == "AUTHORITY_BOUNDARY"
    assert not [f for f in c1["goals"][0]["findings"] if f["subject"] == "A1"], "held work still flagged"
    assert not [r for r in c1["recovery"] if r["subject"] == "A1"]
    out["held_vs_continuing"] = "A1 held, B executed"
    # 1b. boundary on a plain action (not release-bound): held purely by the boundary
    st = build(); st["actions"][0].pop("release_required")
    p = _mk(st); run_cycle(p, T0)
    e = Store(p).get()
    assert _a(e, "B")["status"] == "done" and not [x for x in e["effect_log"] if x["action"] == "A1"]
    out["boundary_only_hold"] = True
    # 2. boundary lacking attribution does not satisfy; sole work => violation
    nb = copy.deepcopy(full_b); nb["restart_condition"] = ""
    st = fx.base_state(); st["goals"].append(fx.goal("G1"))
    st["actions"].append(fx.action("A1", "G1", release_required=True)); st["boundaries"].append(nb)
    c = check(st, fx.NOW)
    codes = [f["code"] for f in c["goals"][0]["findings"]]
    assert c["goals"][0]["state"] == "VIOLATION" and "UNATTRIBUTABLE_BOUNDARY" in codes
    out["unattributable"] = codes
    # 3. boundary must not freeze unaffected idle eligible work
    st = build(b_status="ready")
    c = check(st, fx.NOW)
    assert c["goals"][0]["state"] == "VIOLATION"
    assert "ELIGIBLE_ACTION_UNSCHEDULED" in [f["code"] for f in c["goals"][0]["findings"]]
    p = _mk(st); run_cycle(p, T0)
    assert _a(Store(p).get(), "B")["status"] == "done"
    out["overreach_recovered"] = True
    # 4. protected effect without boundary or release: routed to D007, never executed
    st = fx.base_state(); st["goals"].append(fx.goal("G1"))
    st["actions"].append(fx.action("A1", "G1", release_required=True))
    c = check(st, fx.NOW)
    r = c["recovery"][0]
    assert r["pathway"] == "REQUEST_D007_RELEASE" and r["protected_effect"] and r["requires"] == "D007 release"
    p = _mk(st); run_cycle(p, T0)
    assert not Store(p).get()["effect_log"]
    out["no_release_no_effect"] = True
    # 5. funding limit holds cost-bearing work only; a zero-cost action still proceeds
    st = fx.base_state(); st["funding"] = {"limit_usd": 5.0, "spent_usd": 5.0}
    st["goals"].append(fx.goal("G1"))
    st["actions"].append(fx.action("A1", "G1", effect_cost_usd=1.0))
    st["actions"].append(fx.action("A2", "G1", steps=2, produces="test_report"))
    c = check(st, fx.NOW)
    assert "FUNDING_LIMIT_UNDECLARED" in [f["code"] for f in c["goals"][0]["findings"]]
    p = _mk(st); run_cycle(p, T0)
    e = Store(p).get()
    assert _a(e, "A2")["status"] == "done" and _a(e, "A1")["status"] == "scheduled"
    out["funding_held_cost_only"] = True
    return out


def at09_verified_completion_and_redeploy():
    st = fx.base_state()
    g1 = fx.goal("G1", plan=[_plan_action("A1", "G1", steps=2, produces="test_report"), _claim("ACC1", "G1")],
                 resources=["codex-t1"])
    st["goals"].append(g1)
    st["goals"].append(fx.goal("G2"))
    w = fx.action("A2", "G2", steps=2, produces="test_report")   # scheduled, waiting for capacity
    w.pop("executor")
    st["actions"].append(w)
    p = _mk(st)
    run_cycle(p, T0)
    s = Store(p).get()
    assert _g(s, "G1")["status"] == "complete_claimed"          # producer claim only
    c = check(s, fx.NOW)
    assert {r["goal"]: r["state"] for r in c["goals"]}["G1"] == "EXTERNAL_DEPENDENCY"
    assert _a(s, "A2")["status"] == "scheduled" and not s["redeploy_pool"], "resources freed before acceptance"
    assert not [x for x in s["effect_log"] if x["action"] == "A2"]
    land_return(p, "ACC1", "RETURNS/RETURN_D009_ACC1.md", "f" * 64, T0 + 600)
    run_cycle(p, T0 + 600)
    e = Store(p).get()
    assert _g(e, "G1")["status"] == "closed"
    assert _a(e, "A2")["status"] == "done" and _a(e, "A2")["executor"] == "codex-t1"
    first_a2 = min(i for i, x in enumerate(e["effect_log"]) if x["action"] == "A2")
    last_a1 = max(i for i, x in enumerate(e["effect_log"]) if x["action"] == "A1")
    assert first_a2 > last_a1
    return {"closed_only_after": "independent acceptance (d009) with path+sha", "freed": "codex-t1",
            "redeployed_to": "A2 (G2)", "acceptor": _g(e, "G1")["completion"]["accepted_by"]}


def at10_autonomous_continuity():
    st = fx.base_state()
    plan = [_plan_action("A1", "G1", steps=2, produces="build"),
            dict(_plan_action("A2", "G1", steps=2, produces="analysis"), delay_s=300),
            dict(_plan_action("A3", "G1", steps=2, produces="test_report"), delay_s=300),
            _claim("ACC1", "G1")]
    st["goals"].append(fx.goal("G1", plan=plan, required=("build", "analysis", "test_report"), resources=["claude-code"]))
    p = _mk(st)
    t, productive, log, landed = T0, 0, [], False
    for cycle in range(1, 14):          # driver supplies only the clock; no prompts, no steward input
        r = run_cycle(p, t)
        s = Store(p).get()
        log.append({"cycle": cycle, "productive": r["productive"], "goal_status": _g(s, "G1")["status"]})
        productive += 1 if r["productive"] else 0
        dep = next((d for d in s["dependencies"] if d["id"] == "ACC1"), None)
        if dep and dep["status"] == "open" and not landed and cycle >= 4:
            land_return(p, "ACC1", "RETURNS/RETURN_D009_ACC1.md", "9" * 64, t + 10)   # lane returns on its own
            landed = True
        if _g(s, "G1")["status"] == "closed":
            break
        t += 300
    e = Store(p).get()
    assert _g(e, "G1")["status"] == "closed"
    assert productive >= 4, log
    _no_dups(e)
    return {"productive_cycles": productive, "cycles": log, "human_inputs": 0}


ALL = [("AT01", "Conversation termination", at01_conversation_termination),
       ("AT02", "Agent replacement", at02_agent_replacement),
       ("AT03", "Runtime interruption", at03_runtime_interruption),
       ("AT04", "Missing return", at04_missing_return),
       ("AT05", "False completion", at05_false_completion),
       ("AT06", "Concurrent Goals", at06_concurrent_goals),
       ("AT07", "New Goal admission", at07_new_goal_admission),
       ("AT08", "Genuine authority boundary", at08_authority_boundary),
       ("AT09", "Verified completion and redeploy", at09_verified_completion_and_redeploy),
       ("AT10", "Autonomous continuity", at10_autonomous_continuity)]
