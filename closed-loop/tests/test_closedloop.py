import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from closedloop import *

class Clock:
    def __init__(s): s.t = 0
    def now(s): return s.t
    def sleep(s, n): s.t += n

DATA = b"prompt v5.9 safe qualification payload"
REF = sha256(DATA)
PRE = sha256(b"prestate")

class Source:
    def __init__(s, data=DATA, fail=0): s.data, s.fail = data, fail
    def read_bytes(s, p):
        if s.fail:
            s.fail -= 1; raise ConnectorError("timeout")
        return s.data

class Exec:
    def __init__(s, **f):
        s.state, s.applies, s.f = PRE, 0, f
        s.returned = {}
    def observe(s, t):
        if s.f.get("observe_fail", 0):
            s.f["observe_fail"] -= 1; raise ConnectorError("obs")
        return s.state
    def apply(s, tx, t, ref):
        s.applies += 1
        if s.f.get("bad_deploy"): s.state = "corrupt"
        else: s.state = ref
        if s.f.get("err_after_mutation") and s.applies == 1: raise ConnectorError("lost receipt")
        if not s.f.get("no_return"):
            s.returned[tx] = s.f.get("bad_return") or {"tx": tx, "sha256": ref}
    def return_for(s, tx): return s.returned.get(tx)
    def rollback(s, t, pre): s.state = PRE if not s.f.get("rollback_fails") else "corrupt"

class Assure:
    def __init__(s, ok=True): s.ok = ok
    def verdict(s, tx): return {"lane": "D009", "independent": True, "verdict": "PASS"} if s.ok else None

class Adv:
    def __init__(s): s.done = {}
    def advance(s, wo, tx): s.done.setdefault(wo, []).append(tx)

def mk(tmp=None, src=None, ex=None, assure=True, execs=True, journal=None):
    c = Clock()
    j = journal or Journal(c, tmp)
    ex = ex or Exec()
    adv = Adv()
    e = Engine(j, src or Source(), {"loader_repin": ex} if execs else {}, {"loader_repin": "D007 native runtime"},
               Assure(assure), adv, c, registry={"D009": "id-d009"})
    return e, ex, adv, j

def tx(n="T1", wo="WO-1", ref=REF):
    return Tx(n, wo, "loader", PRE, ref, "p/prompt.txt", "loader_repin")

def decide(e, t):
    return e.record_decision(t.id, "Phil", "approve repin", "chat:msg-1",
                             {"target": t.target, "sha256": t.new_ref})

class T(unittest.TestCase):
    def test01_normal_progression(self):
        e, ex, adv, j = mk(); t = tx(); decide(e, t)
        self.assertEqual(e.run(t), "ACCEPTED")
        self.assertEqual(adv.done, {"WO-1": ["T1"]})
        m = e.metrics(); self.assertEqual((m["accepted"], m["duplicate_applies"], m["unsupported_completion_claims"]), (1, 0, 0))

    def test02_connector_interrupt_retrieval(self):
        e, ex, adv, j = mk(src=Source(fail=2)); t = tx(); decide(e, t)
        self.assertEqual(e.run(t), "ACCEPTED"); self.assertEqual(e.metrics()["connector_retries"], 2)
        e, *_ = mk(src=Source(fail=9)); decide(e, t)
        with self.assertRaises(Boundary): e.run(t)

    def test03_interrupt_after_mutation_before_receipt(self):
        e, ex, adv, j = mk(ex=Exec(err_after_mutation=True)); t = tx(); decide(e, t)
        self.assertEqual(e.run(t), "ACCEPTED"); self.assertEqual(ex.applies, 1)
        self.assertTrue(any(x.get("via") == "RECONCILED_AFTER_ERROR" for x in j.entries))

    def test03b_crash_restart_reconciles_not_reapplies(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "j.jsonl")
            e, ex, adv, j = mk(tmp=p); t = tx(); decide(e, t)
            j.append(t.id, "APPROVAL_CONSUMED"); j.append(t.id, "APPLY_STARTED"); ex.state = REF  # crash after mutation
            e2, _, adv2, j2 = mk(tmp=p, ex=ex)
            self.assertEqual(e2.run(t), "ACCEPTED"); self.assertEqual(ex.applies, 0)
            self.assertTrue(any(x.get("via") == "RECONCILED_OBSERVED" for x in j2.entries))

    def test04_duplicate_approval_and_execution(self):
        e, ex, adv, j = mk(); t = tx(); decide(e, t); decide(e, t)
        e.run(t); e.run(t); e.run(t)
        self.assertEqual(ex.applies, 1); self.assertEqual(adv.done["WO-1"], ["T1"])
        self.assertEqual(len(j.of("T1", "APPROVAL_CONSUMED")), 1)
        self.assertEqual(e.metrics()["duplicates_suppressed"], 3)

    def test05_missing_native_executor(self):
        e, ex, adv, j = mk(execs=False); t = tx(); decide(e, t)
        with self.assertRaises(Boundary) as c: e.run(t)
        self.assertEqual(c.exception.executor, "D007 native runtime")
        self.assertIn("register or attach", c.exception.intervention)
        self.assertFalse(adv.done)

    def test06_stale_source_wrong_hash(self):
        e, ex, adv, j = mk(src=Source(data=b"stale")); t = tx(); decide(e, t)
        with self.assertRaises(Boundary) as c: e.run(t)
        self.assertIn("refile", c.exception.intervention); self.assertEqual(ex.applies, 0)

    def test07_missing_mandatory_assurance(self):
        e, ex, adv, j = mk(assure=False); t = tx(); decide(e, t)
        with self.assertRaises(Boundary) as c: e.run(t)
        self.assertEqual(c.exception.executor, "D009"); self.assertEqual(ex.applies, 0)
        t2 = Tx("T2", "WO-2", "loader", PRE, REF, "p", "loader_repin", requires_assurance=False)
        decide(e, t2); self.assertEqual(e.run(t2), "ACCEPTED")

    def test08_failed_deploy_rollback(self):
        e, ex, adv, j = mk(ex=Exec(bad_deploy=True)); t = tx(); decide(e, t)
        self.assertEqual(e.run(t), "ROLLED_BACK"); self.assertEqual(ex.state, PRE); self.assertFalse(adv.done)
        e, ex, adv, j = mk(ex=Exec(bad_deploy=True, rollback_fails=True)); decide(e, t)
        with self.assertRaises(Boundary) as c: e.run(t)
        self.assertEqual(c.exception.operation, "rollback")

    def test09_missing_return(self):
        e, ex, adv, j = mk(ex=Exec(no_return=True)); t = tx(); decide(e, t)
        self.assertEqual(e.run(t), "ACCEPTED")
        rb = j.of("T1", "READBACK_OK")[0]; self.assertEqual(rb["evidence"], "observed")
        self.assertTrue(j.of("T1", "RETURN_MISSING")[0]["reconciled_by_observation"])
        # never mutated and no return: boundary, not completion claim
        class Dead(Exec):
            def apply(s, *a): s.applies += 1
        e, ex, adv, j = mk(ex=Dead(no_return=True)); decide(e, t)
        with self.assertRaises(Boundary): e.run(t)
        self.assertFalse(adv.done)

    def test10_continuation_after_acceptance(self):
        e, ex, adv, j = mk(); a, b, c = tx("A", "WO-A"), tx("B", "WO-B", ref=sha256(b"x")), tx("C", "WO-C")
        for t in (a, b, c): decide(e, t)
        self.assertEqual(e.run_queue([a, b, c]), {"A": "ACCEPTED", "B": "BOUNDARY:source verification", "C": "ACCEPTED"})

    def test11_decision_attribution_and_no_fabricated_time(self):
        e, ex, adv, j = mk(); t = tx()
        with self.assertRaises(ValueError): e.record_decision("T1", "", "x", "r", {})
        d = decide(e, t); self.assertIsNone(d["decided_at"])
        d2 = e.record_decision("T9", "Phil", "x", "r", {"a": 1}, decided_at="2026-12-19T08:47:31Z")
        self.assertEqual(d2["decided_at"], "2026-12-19T08:47:31Z")
        with self.assertRaises(Boundary) as c: e.run(tx("T5"))
        self.assertEqual(c.exception.executor, "Steward")

    def test12_two_consecutive_qualification_cycles(self):
        e, ex, adv, j = mk(src=Source(fail=1), ex=Exec(err_after_mutation=True)); 
        for n in ("Q1", "Q2"):
            t = tx(n, "WO-" + n); decide(e, t); self.assertEqual(e.run(t), "ACCEPTED")
        m = e.metrics()
        self.assertEqual((m["accepted"], m["steward_boundaries"], m["manual_relays"], m["duplicate_applies"], m["unsupported_completion_claims"]), (2, 0, 0, 0, 0))

    def test13_assurance_fail_verdict_blocks(self):
        e, ex, adv, j = mk(); t = tx(); decide(e, t)
        e.assurance.verdict = lambda tx: {"lane": "D009", "independent": True, "verdict": "FAIL"}
        with self.assertRaises(Boundary): e.run(t)
        self.assertEqual(ex.applies, 0)

    def test14_approval_consumed_once_across_boundary_resume(self):
        e, ex, adv, j = mk(assure=False); t = tx(); decide(e, t)
        for _ in range(2):
            with self.assertRaises(Boundary): e.run(t)
        self.assertEqual(len(j.of("T1", "APPROVAL_CONSUMED")), 1)

GOOD = {"sha256": "abc", "wo": "WO-H", "processing_evidence": {"ref": "RET-1"}}

class Carrier:
    def __init__(s, mode="ok"): s.mode, s.sent = mode, 0
    def dispatch(s, tx, rcpt, sha): s.sent += 1; return "H-%s" % tx
    def consumption(s, hid):
        m = s.mode
        if m == "none": return None
        r = dict(GOOD)
        if m == "wrong_sha": r["sha256"] = "zzz"
        if m == "wrong_wo": r["wo"] = "WO-OTHER"
        if m == "no_evidence": r.pop("processing_evidence")
        if m == "hash_only": r = {"sha256": "abc"}
        if m == "payload_name_only": r["recipient"] = "D009"
        return r
    def attest(s, hid, receipt):
        m = s.mode
        if m in ("no_attest", "payload_name_only", "hash_only"): return None
        if m == "wrong_identity": return {"identity": "id-other", "dispatch_id": hid}
        if m == "wrong_dispatch": return {"identity": "id-d009", "dispatch_id": "H-other"}
        return {"identity": "id-d009", "dispatch_id": hid}

class H(unittest.TestCase):
    def test_f01_consumed_completes_once(self):
        e, ex, adv, j = mk(); c = Carrier()
        self.assertEqual(e.handoff("H1", "D009", "abc", c, "WO-H"), "CONSUMED")
        self.assertEqual(e.handoff("H1", "D009", "abc", c, "WO-H"), "CONSUMED"); self.assertEqual(c.sent, 1)
        self.assertEqual(len(j.of("H1", "HANDOFF_CONSUMED")), 1)
        self.assertEqual(e.metrics()["false_handoff_completions"], 0)

    def test_f01_no_consumption_is_boundary_not_completion(self):
        for mode in ("none", "wrong_sha", "wrong_wo", "no_evidence", "hash_only", "payload_name_only", "no_attest", "wrong_identity", "wrong_dispatch"):
            e, ex, adv, j = mk(); c = Carrier(mode)
            with self.assertRaises(Boundary) as b: e.handoff("H1", "D009", "abc", c, "WO-H")
            self.assertIn("consumption", b.exception.operation)
            self.assertFalse(j.has("H1", "HANDOFF_CONSUMED"))

    def test_f01_dispatch_retry_after_boundary_does_not_resend(self):
        e, ex, adv, j = mk(); c = Carrier("none")
        with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
        c.mode = "ok"; self.assertEqual(e.handoff("H1", "D009", "abc", c, "WO-H"), "CONSUMED"); self.assertEqual(c.sent, 1)

class A(unittest.TestCase):
    """D009 A01-A12 offline test requirements (not executed assurance)."""
    def test_a03_observation_alone_causes_no_effect(self):
        e, ex, adv, j = mk(ex=Exec()); ex.state = REF; t = tx()   # target already looks applied; no decision
        with self.assertRaises(Boundary) as c: e.run(t)
        self.assertEqual((c.exception.operation, ex.applies), ("approval", 0)); self.assertFalse(adv.done)

    def test_a04_ambiguous_receipts_cannot_complete(self):
        for rcpt in ({"processing_evidence": {"r": 1}}, {"sha256": "abc"}, {"sha256": "abc", "wo": "WO-H", "processing_evidence": {}}, {"sha256": None, "wo": "WO-H", "processing_evidence": {"r": 1}}):
            e, ex, adv, j = mk(); c = Carrier(); c.consumption = lambda h, r=rcpt: r
            with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
            self.assertFalse(j.has("H1", "HANDOFF_CONSUMED"))

    def test_d007_recipient_attestation_comes_from_carrier_not_payload(self):
        e, ex, adv, j = mk(); c = Carrier("payload_name_only")   # payload names D009, carrier attests nobody
        with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
        self.assertIn("attestation", j.of("H1", "HANDOFF_RECEIPT_REJECTED")[0]["reason"])
        e, ex, adv, j = mk(); c = Carrier("wrong_identity")
        with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")

    def test_d007_hash_or_file_existence_alone_is_not_consumption(self):
        e, ex, adv, j = mk(); c = Carrier("hash_only")
        with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
        self.assertIn("processing evidence", j.of("H1", "HANDOFF_RECEIPT_REJECTED")[0]["reason"])

    def test_d007_receipt_bound_to_work_object_and_registry(self):
        e, ex, adv, j = mk(); c = Carrier("wrong_wo")
        with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
        e, ex, adv, j = mk(); c = Carrier()
        with self.assertRaises(Boundary) as b: e.handoff("H2", "UNREGISTERED", "abc", c, "WO-H")
        self.assertEqual(b.exception.operation, "handoff recipient"); self.assertEqual(c.sent, 0)
        e, ex, adv, j = mk(); self.assertEqual(e.handoff("H3", "D009", "abc", Carrier(), "WO-H"), "CONSUMED")
        r = j.of("H3", "HANDOFF_CONSUMED")[0]; self.assertEqual(r["attestation"]["identity"], "id-d009")

    def test_d007_empty_registry_identity_and_unattested_completion_metric(self):
        e, ex, adv, j = mk(); e.registry = {"D009": ""}; c = Carrier()
        c.attest = lambda hid, r: {"identity": "", "dispatch_id": hid}   # empty identity must not match an empty registry entry
        with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
        self.assertFalse(j.has("H1", "HANDOFF_CONSUMED"))
        j.append("HX", "HANDOFF_CONSUMED", receipt={"sha256": "abc"})   # injected: receipt but no attestation
        self.assertEqual(e.metrics()["false_handoff_completions"], 1)

    def test_a05_unavailable_evidence_stays_unresolved(self):
        e, ex, adv, j = mk(ex=Exec(observe_fail=99)); t = tx(); decide(e, t)
        with self.assertRaises(Boundary): e.run(t)
        self.assertFalse(j.has("T1", "ACCEPTED")); self.assertFalse(adv.done)

    def test_a06_delivery_is_not_consumption(self):
        e, ex, adv, j = mk(); c = Carrier("none")
        with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
        self.assertTrue(j.has("H1", "HANDOFF_DISPATCHED")); self.assertFalse(j.has("H1", "HANDOFF_CONSUMED"))

    def test_a07_unverified_return_never_full(self):
        for bad in ({"tx": "OTHER", "sha256": REF}, {"tx": "T1", "sha256": "zzz"}, {"tx": "T1"}):
            e, ex, adv, j = mk(ex=Exec(bad_return=bad)); t = tx(); decide(e, t)
            self.assertEqual(e.run(t), "ACCEPTED")
            self.assertEqual(j.of("T1", "ACCEPTED")[0]["level"], "PARTIAL"); self.assertEqual(e.metrics()["full_accepted"], 0)
        e, ex, adv, j = mk(); t = tx(); decide(e, t); e.run(t)
        self.assertEqual(j.of("T1", "ACCEPTED")[0]["level"], "FULL")

    def test_a07b_unverified_return_with_bad_deploy_rolls_back(self):
        e, ex, adv, j = mk(ex=Exec(bad_deploy=True, bad_return={"tx": "T1"})); t = tx(); decide(e, t)
        self.assertEqual(e.run(t), "ROLLED_BACK"); self.assertEqual(ex.state, PRE)

    def test_a08_evidence_not_attributed_across_work_objects(self):
        e, ex, adv, j = mk(); a, b = tx("A", "WO-A"), tx("B", "WO-B"); decide(e, a)
        with self.assertRaises(Boundary) as c: e.run(b)       # A's decision does not authorise B
        self.assertEqual(c.exception.operation, "approval")
        e.run(a); self.assertEqual(adv.done, {"WO-A": ["A"]})

    def test_a09_handoff_crash_restart_no_duplicate_dispatch(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "j.jsonl"); c = Carrier("none")
            e, ex, adv, j = mk(tmp=p)
            with self.assertRaises(Boundary): e.handoff("H1", "D009", "abc", c, "WO-H")
            e2, _, _, j2 = mk(tmp=p); c.mode = "ok"
            self.assertEqual(e2.handoff("H1", "D009", "abc", c, "WO-H"), "CONSUMED"); self.assertEqual(c.sent, 1)

    def test_a12_fixture_cycles_are_never_native(self):
        e, ex, adv, j = mk()
        for n in ("Q1", "Q2"):
            ex.state = PRE; t = tx(n, "WO-" + n); decide(e, t); e.run(t)
        m = e.metrics(); self.assertEqual((m["consecutive_full_cycles"], m["native_cycles"]), (2, 0))
        e.native = True; self.assertEqual(e.metrics()["native_cycles"], 2)
        ex.state = PRE; t = tx("Q3", "WO-Q3"); e.executors["loader_repin"].f["bad_return"] = {"tx": "x"}; decide(e, t); e.run(t)
        self.assertEqual(e.metrics()["consecutive_full_cycles"], 0)

if __name__ == "__main__":
    unittest.main()
