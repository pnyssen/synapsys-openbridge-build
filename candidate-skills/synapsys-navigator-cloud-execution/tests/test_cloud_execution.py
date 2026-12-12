"""Executable acceptance tests A01-A10 (offline). Mapping to the mission is in README.md.
Nothing here calls a provider, spends money or touches a protected system."""
import json
import threading

import pytest

from nce_acceptor import IndependentAcceptor
from nce_adapters import FakeAdapter, OpaqueAdapter
from nce_clock import FakeClock
from nce_crypto import Signer, Verifier, canonical_json, redact, sha256_hex
from nce_engine import Backpressure, Engine, SourceIdentityError
from nce_selector import Demand, Resource, plan_motion, select
from nce_store import Store

CFG = "cfg-v1"
F = frozenset


def res(rid, cluster, ffe, ctx=("CTX-A",), cost=0, cfg=CFG, ops=("run",), caps=("build",), health=1.0, available=True, conc=1):
    return Resource(rid, cluster, "act-" + rid, F(caps), F(ctx), F(ops), cfg, ffe, cost, health, available, conc)


class Env:
    def __init__(self, tmp_path, resources=None, **cfg):
        self.clock = FakeClock()
        self.store = Store(str(tmp_path / "s.db"))
        self.resources = resources or [res("nyssen-1", "nyssen", (0.9, 0.4, 0.6)), res("synapsys-1", "synapsys", (0.4, 0.9, 0.6))]
        self.adapters = {r.resource_id: FakeAdapter(r.resource_id) for r in self.resources}
        self.rel_signer, self.acc_signer = Signer("d007"), Signer("d009")
        self.rel_ver, self.acc_ver = Verifier(), Verifier()
        self.rel_ver.trust(self.rel_signer.key_id, "D007_RELEASE", self.rel_signer.public_raw)
        self.acc_ver.trust(self.acc_signer.key_id, "INDEPENDENT_ACCEPTOR", self.acc_signer.public_raw)
        self.cfg = cfg
        self.engine = self.new_engine()
        self.engine.register_criteria("c1", {"expect": "POSITIVE"})
        self.acceptor = IndependentAcceptor("independent-acceptor", self.acc_signer, self.store)
        self.clock.advance(1)

    def new_engine(self):
        return Engine(self.store, self.clock, lambda: self.resources, self.adapters, self.rel_ver, self.acc_ver, cfg=self.cfg)

    def job(self, step="s1", goal="g1", **kw):
        d = dict(context_id="CTX-A", goal_id=goal, step_id=step, capability="build", state_revision="r1", config_digest=CFG, criteria_id="c1")
        d.update(kw)
        return self.engine.submit(**d)[0]

    def accept(self, job_id, check=None):
        m = self.acceptor.review(job_id, check or (lambda raw, p: "ACCEPT" if b"POSITIVE" in raw else "REJECT"))
        return m, (self.engine.consume_acceptance(m) if m and "body" in m else (False, "NO_MARKER"))

    def release(self, **over):
        b = dict(release_id="rel-1", context_id="CTX-A", actor_id="act-nyssen-1", ops=["run"], target="vps:canary",
                 source_sha256=sha256_hex(b"src"), expires_at=self.clock.now() + 600, max_effects=1, max_cost_nano=1000, rollback_ref="git:revert:abc")
        b.update(over)
        return {"body": b, "key_id": self.rel_signer.key_id, "sig": self.rel_signer.sign(b)}


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


# ---------------------------------------------------------------- A01 source identity / config
def test_A01_raw_digest_required_wrapper_digest_refused(env):
    src = b"payload-bytes"
    wrapper = sha256_hex(canonical_json({"body": src.decode()}))
    with pytest.raises(SourceIdentityError):
        env.job(source_bytes=src, source_sha256=wrapper)
    jid = env.job(source_bytes=src, source_sha256=sha256_hex(src))
    assert jid


def test_A01_config_digest_mismatch_and_cross_context_refused(env):
    sel = select(Demand("CTX-A", "build", "other-cfg"), env.resources)
    assert sel.resource is None and set(sel.rejected.values()) == {"CONFIG_DIGEST_MISMATCH"}
    sel = select(Demand("CTX-B", "build", CFG), env.resources)
    assert sel.resource is None and set(sel.rejected.values()) == {"NOT_ENTITLED_FOR_CONTEXT"}


# ---------------------------------------------------------------- A02 selection / re-selection / motion
def test_A02_form_heavy_to_nyssen_flow_heavy_to_synapsys(env):
    assert select(Demand("CTX-A", "build", CFG, profile=(1, 0.1, 0)), env.resources).resource.resource_id == "nyssen-1"
    assert select(Demand("CTX-A", "build", CFG, profile=(0.1, 1, 0)), env.resources).resource.resource_id == "synapsys-1"


def test_A02_change_of_availability_reroutes_and_no_eligible_holds_locally(env):
    jid = env.job(profile=(1, 0.1, 0))
    env.resources[0] = res("nyssen-1", "nyssen", (0.9, 0.4, 0.6), available=False)
    assert env.engine.run_one("w").status == "RETURNED"
    assert env.store.one("SELECT resource_id FROM jobs WHERE job_id=?", (jid,))["resource_id"] == "synapsys-1"
    env.resources[:] = []
    j2 = env.job(step="s2")
    env.engine.run_one("w")
    row = env.store.one("SELECT state,hold_reason FROM jobs WHERE job_id=?", (j2,))
    assert (row["state"], row["hold_reason"]) == ("HELD", "NO_ELIGIBLE_RESOURCE")


def test_A02_transient_failure_reselects_without_duplicate_effect(env):
    env.adapters["nyssen-1"].fail_next = ["transient"]
    jid = env.job(profile=(1, 0.1, 0))
    assert env.engine.run_one("w").status == "REQUEUED"
    assert env.engine.run_one("w").status == "RETURNED"
    assert env.store.one("SELECT resource_id FROM jobs WHERE job_id=?", (jid,))["resource_id"] == "synapsys-1"
    assert sum(sum(a.effects.values()) for a in env.adapters.values()) == 1


def test_A02_circuit_breaker_after_repeated_failures(env):
    env.adapters["nyssen-1"].fail_next = ["transient", "transient"]
    env.job(step="a", profile=(1, 0.1, 0)); env.job(step="b", profile=(1, 0.1, 0))
    for _ in range(4):
        env.engine.run_one("w")
    j3 = env.job(step="c", profile=(1, 0.1, 0))
    env.engine.run_one("w")
    assert env.store.one("SELECT resource_id FROM jobs WHERE job_id=?", (j3,))["resource_id"] == "synapsys-1"


def test_A02_tridirectional_motion(env):
    d = Demand("CTX-A", "build", CFG, profile=(1, 0.1, 0))
    assert plan_motion(d, "nyssen-1", env.resources)[0] == "neutral"            # healthy incumbent preserved
    assert plan_motion(d, "synapsys-1", env.resources)[0] == "forward"          # clearly better candidate
    gone = [r for r in env.resources if r.resource_id != "nyssen-1"]
    assert plan_motion(d, "nyssen-1", gone)[0] == "backward"                    # incumbent ineligible -> fall back
    assert plan_motion(d, "x", [])[0] == "hold"


# ---------------------------------------------------------------- A03 release at the effect boundary
def _prot(env, **over):
    return env.job(step="p", effect_class="consequential", required_ops=("run",), target="vps:canary",
                   source_bytes=b"src", release=env.release(**over) if over is not None else None)


def test_A03_valid_exact_release_runs(env):
    jid = _prot(env)
    assert env.engine.run_one("w").status == "RETURNED"


def test_A03_no_release_is_local_hold_not_failure(env):
    jid = env.job(step="p", effect_class="consequential", source_bytes=b"src", target="vps:canary")
    env.engine.run_one("w")
    assert env.store.one("SELECT hold_reason FROM jobs WHERE job_id=?", (jid,))["hold_reason"] == "AWAITING_RELEASE"
    assert sum(a.calls for a in env.adapters.values()) == 0


@pytest.mark.parametrize("over,reason", [
    (dict(expires_at=0), "EXPIRED"), (dict(target="vps:prod"), "TARGET_MISMATCH"), (dict(actor_id="someone-else"), "ACTOR_MISMATCH"),
    (dict(context_id="CTX-B"), "CONTEXT_MISMATCH"), (dict(ops=["shell"]), "OPERATION_NOT_IN_SCOPE"),
    (dict(source_sha256="0" * 64), "SOURCE_DIGEST_MISMATCH"), (dict(max_cost_nano=-1), "COST_ABOVE_RELEASE_CAP"),
    (dict(rollback_ref=""), "NO_ROLLBACK_REF")])
def test_A03_release_scope_violations_refused(env, over, reason):
    jid = _prot(env, **over)
    out = env.engine.run_one("w")
    assert out.status == "HELD:RELEASE_REFUSED" and reason in out.detail, out
    assert sum(a.calls for a in env.adapters.values()) == 0


def test_A03_forged_release_and_replay_beyond_max_effects_refused(env):
    forger = Signer("evil")
    rel = env.release()
    rel["sig"] = forger.sign(rel["body"])
    j = env.job(step="p", effect_class="consequential", required_ops=("run",), target="vps:canary", source_bytes=b"src", release=rel)
    assert "BAD_SIGNATURE" in env.engine.run_one("w").detail
    ok = env.release()                                           # max_effects=1
    env.job(step="p1", effect_class="consequential", required_ops=("run",), target="vps:canary", source_bytes=b"src", release=ok)
    env.job(step="p2", effect_class="consequential", required_ops=("run",), target="vps:canary", source_bytes=b"src", release=ok, state_revision="r2")
    outs = [env.engine.run_one("w").status for _ in range(2)]
    assert outs == ["RETURNED", "HELD:RELEASE_REFUSED"]


# ---------------------------------------------------------------- A04 secrets
def test_A04_receipts_redact_secrets_and_keep_digests(env):
    secret = "sk-" + "live-" + "ABCDEFGH12345678"  # synthetic, assembled at runtime
    env.adapters["nyssen-1"].produce = lambda req: json.dumps({"classification": "POSITIVE", "api_key": secret, "note": "Bearer " + "abcdefghijkl1234"}).encode()
    jid = env.job(profile=(1, 0.1, 0))
    env.engine.run_one("w")
    body = env.store.one("SELECT body FROM receipts WHERE job_id=?", (jid,))["body"]
    assert secret not in body and ("Bearer " + "abcdefghijkl1234") not in body
    assert "return_raw_sha256" in body and len(json.loads(body)["return_raw_sha256"]) == 64
    assert "[REDACTED]" in json.dumps(redact({"token": "x", "n": {"password": "y"}}))


def test_A04_receipt_is_durable_before_cleanup(env):
    jid = env.job(profile=(1, 0.1, 0))
    env.engine.run_one("w")
    kinds = env.store.ledger_kinds(jid)
    assert kinds.index("RETURNED") < kinds.index("CLEANED_AFTER_RECEIPT")
    assert env.adapters["nyssen-1"].cleaned


# ---------------------------------------------------------------- A06 rollback requirement (offline scope)
def test_A06_effect_without_rollback_reference_never_starts(env):
    j = _prot(env, rollback_ref=None)
    assert env.engine.run_one("w").status == "HELD:RELEASE_REFUSED"


# ---------------------------------------------------------------- A07 native consistency
def test_A07_single_winner_under_concurrency_no_duplicate_effect(env):
    env.adapters["nyssen-1"].latency = 0.05
    env.job(profile=(1, 0.1, 0))
    outs = []
    ts = [threading.Thread(target=lambda i=i: outs.append(env.engine.run_one(f"w{i}").status)) for i in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert outs.count("RETURNED") == 1
    assert sum(sum(a.effects.values()) for a in env.adapters.values()) == 1


def test_A07_duplicate_submission_is_idempotent(env):
    a = env.engine.submit(context_id="CTX-A", goal_id="g", step_id="s", capability="build", state_revision="r", config_digest=CFG)
    b = env.engine.submit(context_id="CTX-A", goal_id="g", step_id="s", capability="build", state_revision="r", config_digest=CFG)
    assert a[0] == b[0] and (a[1], b[1]) == (True, False)


def test_A07_zombie_worker_result_fenced_out_after_takeover(env):
    jid = env.job(profile=(1, 0.1, 0))
    env.engine._start_effect("slow")                            # worker 1 starts, then stalls past its lease
    env.clock.advance(120)
    assert env.engine.recover()[0][1] == "REQUEUED"             # adapter says NOT_STARTED -> safe requeue, epoch bumped
    assert env.engine.run_one("fast").status == "RETURNED"
    stale = env.adapters["nyssen-1"].completed
    res_ = next(iter(stale.values()))
    assert env.engine._complete(jid, 1, "nyssen-1", res_).status == "ZOMBIE"
    assert "ZOMBIE_RESULT_REJECTED" in env.store.ledger_kinds(jid)


def test_A07_restart_recovers_completed_effect_without_second_effect(env):
    jid = env.job(profile=(1, 0.1, 0))
    env.adapters["nyssen-1"].fail_next = ["crash_after_effect"]
    with pytest.raises(SystemExit):
        env.engine.run_one("w")                                 # process dies after the effect, before recording
    env.clock.advance(120)
    env.engine = env.new_engine()                               # restart: new engine, same durable store
    assert env.engine.recover() == [(jid, "RETURNED")]
    assert sum(env.adapters["nyssen-1"].effects.values()) == 1


def test_A07_ambiguous_ack_with_no_status_goes_to_local_hold_keeping_reservation(env):
    env.resources[:] = [res("o1", "odoo", (0.5, 0.5, 0.5), cost=10)]
    env.adapters = {"o1": OpaqueAdapter("o1", cost_nano=10)}
    env.engine = env.new_engine(); env.engine.set_budget("CTX-A", 100)
    env.adapters["o1"].fail_next = ["ambiguous_after_effect"]
    jid = env.job()
    assert env.engine.run_one("w").status == "HELD:AMBIGUOUS_ACK"
    b = env.store.one("SELECT * FROM budgets WHERE context_id='CTX-A'")
    assert b["reserved_nano"] == 10                              # unknown liability stays reserved
    env.clock.advance(120)
    assert env.engine.recover() == []                            # HELD jobs are not blindly retried
    assert env.adapters["o1"].calls == 1


def test_A07_unknown_status_after_expiry_holds_instead_of_retrying(env):
    env.resources[:] = [res("o1", "odoo", (0.5, 0.5, 0.5))]
    env.adapters = {"o1": OpaqueAdapter("o1")}
    env.engine = env.new_engine()
    jid = env.job()
    env.engine._start_effect("w")
    env.clock.advance(120)
    assert env.engine.recover() == [(jid, "HELD")]
    assert env.adapters["o1"].calls == 0


def test_A07_cost_cap_funding_hold_and_settlement(env):
    env.resources[:] = [res("o1", "odoo", (0.5, 0.5, 0.5), cost=60)]
    env.adapters = {"o1": FakeAdapter("o1", cost_nano=40)}
    env.engine = env.new_engine(); env.engine.set_budget("CTX-A", 100)
    j1, j2 = env.job(step="a"), env.job(step="b")
    assert env.engine.run_one("w").status == "RETURNED"
    b = env.store.one("SELECT * FROM budgets WHERE context_id='CTX-A'")
    assert (b["reserved_nano"], b["charged_nano"]) == (0, 40)   # hold 60 released, actual 40 charged
    assert env.engine.run_one("w").status == "RETURNED"          # 40+40=80 <= 100
    j3 = env.job(step="c")
    env.engine.run_one("w")                                      # 80 + hold 60 > 100
    assert env.store.one("SELECT hold_reason FROM jobs WHERE job_id=?", (j3,))["hold_reason"] == "FUNDING"


def test_A07_cost_overrun_is_unknown_liability_hold(env):
    env.resources[:] = [res("o1", "odoo", (0.5, 0.5, 0.5), cost=10)]
    env.adapters = {"o1": FakeAdapter("o1", cost_nano=999)}
    env.engine = env.new_engine(); env.engine.set_budget("CTX-A", 10_000)
    jid = env.job()
    assert env.engine.run_one("w").status == "HELD:COST_OVERRUN"
    assert env.store.one("SELECT reserved_nano FROM budgets WHERE context_id='CTX-A'")["reserved_nano"] == 10


def test_A07_bounded_retries_then_hold(env):
    env.resources[:] = [res(f"r{i}", "odoo", (0.5, 0.5, 0.5)) for i in range(5)]
    env.adapters = {r.resource_id: FakeAdapter(r.resource_id) for r in env.resources}
    for a in env.adapters.values():
        a.fail_next = ["transient"]
    env.engine = env.new_engine()
    jid = env.job()
    outs = [env.engine.run_one("w").status for _ in range(3)]
    assert outs == ["REQUEUED", "REQUEUED", "HELD:MAX_ATTEMPTS"]


def test_A07_single_flight_per_resource_and_backpressure(env):
    env.resources[:] = [res("o1", "odoo", (0.5, 0.5, 0.5), conc=1)]
    env.adapters = {"o1": FakeAdapter("o1", latency=0.1)}
    env.engine = env.new_engine()
    for i in range(3):
        env.job(step=f"s{i}")
    outs = []
    ts = [threading.Thread(target=lambda i=i: outs.append(env.engine.run_one(f"w{i}").status)) for i in range(3)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert env.adapters["o1"].max_in_flight == 1 and outs.count("RETURNED") >= 1 and "BUSY" in outs
    tiny = Env(env.store.path.replace("s.db", "") and __import__("pathlib").Path(env.store.path).parent / "t", max_queue=1) if False else None


def test_A07_queue_full_refuses_rather_than_drops(tmp_path):
    e = Env(tmp_path, max_queue=2)
    e.job(step="a"); e.job(step="b")
    with pytest.raises(Backpressure):
        e.job(step="c")


def test_A07_ledger_chain_detects_tamper(env):
    env.job(profile=(1, 0.1, 0)); env.engine.run_one("w")
    assert env.store.verify_chain()[0]
    with env.store.tx() as c:
        c.execute("UPDATE ledger SET payload=replace(payload,'job_','jXb_') WHERE seq=2")
    assert not env.store.verify_chain()[0]


# ---------------------------------------------------------------- A08 independent acceptance
def _returned(env, **kw):
    jid = env.job(profile=(1, 0.1, 0), **kw)
    env.engine.run_one("w")
    return jid


def test_A08_independent_signed_acceptance_settles(env):
    jid = _returned(env)
    m, out = env.accept(jid)
    assert out == (True, "SETTLED")


def test_A08_builder_producer_and_untrusted_acceptors_refused(env):
    jid = _returned(env)
    for acceptor_id in ("builder", "act-nyssen-1", "w"):
        s = env.acc_signer
        m = env.acceptor.review(jid, lambda raw, p: "ACCEPT")
        m["body"]["acceptor_id"] = acceptor_id
        m["sig"] = s.sign(m["body"])
        assert env.engine.consume_acceptance(m) == (False, "INDEPENDENCE_VIOLATION")
    rogue = Signer("rogue")
    m = env.acceptor.review(jid, lambda raw, p: "ACCEPT")
    m["key_id"], m["sig"] = rogue.key_id, rogue.sign(m["body"])
    assert env.engine.consume_acceptance(m)[1] == "BAD_SIGNATURE_OR_UNTRUSTED_ACCEPTOR"


def test_A08_altered_wrong_job_wrapper_hash_and_replay_refused(env):
    j1 = _returned(env)
    j2 = env.job(step="s2", profile=(1, 0.1, 0)); env.engine.run_one("w")
    m = env.acceptor.review(j1, lambda raw, p: "ACCEPT")
    altered = json.loads(json.dumps(m)); altered["body"]["verdict"] = "ACCEPT"; altered["body"]["receipt_sha256"] = "0" * 64
    assert env.engine.consume_acceptance(altered)[1] == "BAD_SIGNATURE_OR_UNTRUSTED_ACCEPTOR"
    wrong = json.loads(json.dumps(m)); wrong["body"]["job_id"] = j2; wrong["sig"] = env.acc_signer.sign(wrong["body"])
    assert env.engine.consume_acceptance(wrong)[1] == "RECEIPT_DIGEST_MISMATCH"
    wrapped = json.loads(json.dumps(m)); wrapped["body"]["return_raw_sha256"] = sha256_hex(canonical_json({"body": "x"})); wrapped["sig"] = env.acc_signer.sign(wrapped["body"])
    assert env.engine.consume_acceptance(wrapped)[1] == "RETURN_DIGEST_MISMATCH"
    assert env.engine.consume_acceptance(m) == (True, "SETTLED")
    assert env.engine.consume_acceptance(m)[1].startswith("JOB_STATE_")        # replay


def test_A08_criteria_must_be_registered_before_the_effect(env):
    jid = env.job(step="late", profile=(1, 0.1, 0), criteria_id="c-late")
    env.engine.run_one("w")
    env.clock.advance(1)
    env.engine.register_criteria("c-late", {"expect": "POSITIVE"})                # registered after effect -> invalid
    m = env.acceptor.review(jid, lambda raw, p: "ACCEPT")
    assert env.engine.consume_acceptance(m)[1] == "CRITERIA_NOT_PRE_REGISTERED_OR_MISMATCH"


def test_A08_abstain_and_reject_produce_no_acceptance(env):
    jid = _returned(env)
    assert env.acceptor.review(jid, lambda raw, p: "ABSTAIN")["verdict"] == "ABSTAIN"
    assert env.store.one("SELECT state FROM jobs WHERE job_id=?", (jid,))["state"] == "AWAITING_ACCEPTANCE"


# ---------------------------------------------------------------- A09 cycles, continuation, interventions
def plan(goal_origin="offline_synthetic", ctx="CTX-A"):
    return dict(context_id=ctx, config_digest=CFG, origin=goal_origin, steps=[
        dict(step_id="design", capability="build", profile=[1, 0.2, 0], criteria_id="c1"),
        dict(step_id="deliver", capability="build", depends_on=["design"], profile=[0.2, 1, 0], criteria_id="c1"),
        dict(step_id="learn", capability="build", depends_on=["deliver"], profile=[0.3, 0.3, 1], criteria_id="c1")])


def drive(env, goal_id, max_loops=50):
    for _ in range(max_loops):
        out = env.engine.run_one("w")
        pending = env.store.read("SELECT job_id FROM jobs WHERE state='AWAITING_ACCEPTANCE'")
        for r in pending:
            env.accept(r["job_id"])
        if out.status == "IDLE" and not pending:
            return


def test_A09_automatic_continuation_and_deterministic_attributable_next_jobs(env):
    env.engine.start_goal("goal-1", plan())
    drive(env, "goal-1")
    rep = env.engine.goal_report("goal-1")
    assert rep["complete"] and rep["interventions"] == 0 and [j["step"] for j in rep["jobs"]] == ["design", "deliver", "learn"]
    assert all(j["native_exec_id"] for j in rep["jobs"])
    assert len({j["native_exec_id"] for j in rep["jobs"]}) == 3
    # next job is bound to the predecessor's receipt digest: replaying advance() creates nothing new
    assert env.engine.advance("goal-1") == []
    assert env.store.one("SELECT predecessor FROM jobs WHERE step_id='deliver'")["predecessor"]
    assert rep["unattended_mechanism"] and not rep["unattended_independently_accepted_real"]


def test_A09_two_consecutive_mechanism_cycles_but_zero_real_accepted(env):
    for g in ("goal-1", "goal-2"):
        env.engine.start_goal(g, dict(plan(), config_digest=CFG))
        drive(env, g)
    reps = [env.engine.goal_report(g) for g in ("goal-1", "goal-2")]
    assert all(r["unattended_mechanism"] for r in reps)
    assert sum(r["unattended_independently_accepted_real"] for r in reps) == 0   # synthetic fixtures never count as acceptance


def test_A09_real_flag_needs_real_origin_d009_role_and_zero_interventions(tmp_path):
    e = Env(tmp_path)
    e.acc_ver.revoke(e.acc_signer.key_id)
    e.acc_ver.trust(e.acc_signer.key_id, "D009_ACCEPTOR", e.acc_signer.public_raw)   # registered by D009/D007 custody
    e.engine.start_goal("real-1", plan("real_work_object"))
    drive(e, "real-1")
    assert e.engine.goal_report("real-1")["unattended_independently_accepted_real"]
    e.engine.start_goal("real-2", plan("real_work_object"))
    j = e.engine.run_one("w"); e.engine.record_intervention("real-2", j.job_id, "acceptance_tap", "Steward")
    drive(e, "real-2")
    r2 = e.engine.goal_report("real-2")
    assert r2["complete"] and r2["interventions"] == 1 and not r2["unattended_independently_accepted_real"]


def test_A09_real_origin_with_non_d009_acceptor_is_not_real_acceptance(env):
    env.engine.start_goal("g", plan("real_work_object"))
    drive(env, "g")
    r = env.engine.goal_report("g")
    assert r["unattended_mechanism"] and not r["unattended_independently_accepted_real"]


def test_A09_recovery_mid_goal_then_continuation_after_restart(env):
    env.engine.start_goal("g", plan())
    drive_one = env.engine.run_one("w"); env.accept(drive_one.job_id)
    env.adapters["synapsys-1"].fail_next = ["crash_after_effect"]
    with pytest.raises(SystemExit):
        env.engine.run_one("w")
    env.clock.advance(120)
    env.engine = env.new_engine()
    done = env.engine.recover()
    assert done and done[0][1] == "RETURNED"
    drive(env, "g")
    rep = env.engine.goal_report("g")
    assert rep["complete"] and sum(sum(a.effects.values()) for a in env.adapters.values()) == 3


# ---------------------------------------------------------------- reuse by a distinct Context (config only)
def test_reuse_second_context_runs_unchanged_engine_with_own_resources_budget_and_denials(tmp_path):
    odoo = res("odoo-b", "odoo", (0.5, 0.9, 0.5), ctx=("CTX-B",), cost=5)
    e = Env(tmp_path, resources=[res("nyssen-1", "nyssen", (0.9, 0.4, 0.6)), odoo])
    e.engine.set_budget("CTX-B", 100)
    e.adapters["odoo-b"].cost_nano = 5
    e.engine.start_goal("b-goal", plan(ctx="CTX-B"))
    drive(e, "b-goal")
    rep = e.engine.goal_report("b-goal")
    assert rep["complete"] and {j["resource"] for j in rep["jobs"]} == {"odoo-b"}       # CTX-A-only resource denied for CTX-B
    assert e.store.one("SELECT charged_nano FROM budgets WHERE context_id='CTX-B'")["charged_nano"] == 15


# ---------------------------------------------------------------- Evolve: measured correction changes later selection
def test_evolve_rejections_shift_selection_and_acceptances_preserve_it(env):
    # near-tie demand: nyssen-1 wins marginally on fit alone
    first = env.job(step="e0", profile=(1, 0.9, 0))
    env.engine.run_one("w")
    assert env.store.one("SELECT resource_id FROM jobs WHERE job_id=?", (first,))["resource_id"] == "nyssen-1"
    for i in range(1, 6):                                      # independent acceptor keeps rejecting nyssen-1's results
        j = env.job(step=f"e{i}", profile=(1, 0.9, 0), state_revision=f"r{i}")
        env.engine.run_one("w")
        row = env.store.one("SELECT resource_id FROM jobs WHERE job_id=?", (j,))
        if row["resource_id"] == "nyssen-1":
            assert env.engine.record_rejection(j, "failed criteria")
    last = env.job(step="after", profile=(1, 0.9, 0), state_revision="rz")
    env.engine.run_one("w")
    assert env.store.one("SELECT resource_id FROM jobs WHERE job_id=?", (last,))["resource_id"] == "synapsys-1"
    assert "REJECTED_LEARNED" in env.store.ledger_kinds()
    # acceptance of the replacement is recorded and keeps it preferred
    env.accept(last)
    stats = {r["resource_id"]: (r["accepted"], r["rejected"]) for r in env.store.read("SELECT * FROM outcomes")}
    assert stats["synapsys-1"][0] == 1 and stats["nyssen-1"][1] >= 1


def test_evolve_no_evidence_means_no_preference_and_rejection_requires_pending_job(env):
    d = Demand("CTX-A", "build", CFG, profile=(1, 0.1, 0))
    assert select(d, env.resources).resource.resource_id == "nyssen-1"           # unchanged without evidence
    assert env.engine.record_rejection("job_missing", "x") is False


def test_evolve_influence_is_bounded_a_strong_fit_is_not_overridden(env):
    with env.store.tx() as c:
        c.execute("INSERT INTO outcomes VALUES('nyssen-1','build',0,50)")      # terrible record
    j = env.job(step="strong", profile=(1, 0.1, 0))                           # clearly Form-heavy
    env.engine.run_one("w")
    assert env.store.one("SELECT resource_id FROM jobs WHERE job_id=?", (j,))["resource_id"] == "nyssen-1"
