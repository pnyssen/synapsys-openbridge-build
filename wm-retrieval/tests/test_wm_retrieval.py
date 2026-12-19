import base64, hashlib, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wm_retrieval import paths, failures as F, events, measures, closure
from wm_retrieval.resolver import Resolver, TransportError, verify_mcp_result

DATA = b"SYNAPSYS SEAT RETRIEVAL SELF-TEST\n"
SHA = hashlib.sha256(DATA).hexdigest()
REL = "05_AI_RETURNS_HASHED/X/f.txt"
def resp(data=DATA, sha=None):
    return {"content_base64": base64.b64encode(data).decode(), "sha256": sha or hashlib.sha256(data).hexdigest(), "item_id": "i1"}

class Fake:
    """script: list of outcomes consumed per read_bytes call; Exception => raised, dict => returned."""
    def __init__(self, script, listing=None):
        self.script, self.calls, self.listing = list(script), [], listing
    def read_bytes(self, p):
        self.calls.append(p)
        if len(self.calls) > 100: raise RuntimeError("unbounded retry loop")
        o = self.script.pop(0) if self.script else resp()
        if isinstance(o, Exception): raise o
        return o
    def list(self, p):
        if self.listing is None: raise TransportError("no list", F.UNCLASSIFIED)
        return self.listing
def R(sp, **kw):
    return Resolver({"sp_v2.read_bytes": sp}, identity="claude_code", sleep=lambda s: None, **kw)

class PathTests(unittest.TestCase):
    def test_strip_prefix(self): self.assertEqual(paths.to_relative("SynapSys-Control/11_WORKING_MEMORY/05_A/b.md"), "05_A/b.md")
    def test_strip_double_and_slashes(self): self.assertEqual(paths.to_relative("/SynapSys-Control/11_WORKING_MEMORY/SynapSys-Control/11_WORKING_MEMORY/a/b"), "a/b")
    def test_relative_first(self): self.assertEqual(paths.candidates("SynapSys-Control/11_WORKING_MEMORY/a/b.md")[0], ("sp_v2.read_bytes", "a/b.md"))
    def test_ms_route_skipped_for_refused_ext(self):
        for n in ("a/x.zip", "a/x.tgz", "a/SHA256SUMS"):
            self.assertFalse(any(r == "ms.read_resource" for r, _ in paths.candidates(n)), n)
        self.assertTrue(any(r == "ms.read_resource" for r, _ in paths.candidates("a/x.md")))

class ResolverTests(unittest.TestCase):
    def test_first_attempt_ok_verified(self):
        r = R(Fake([resp()])).retrieve(REL, len(DATA), SHA)
        self.assertTrue(r.ok); self.assertEqual(r.data, DATA); self.assertEqual(r.receipt["attempts"], 1)
    def test_session_terminated_retries_same_route_then_ok(self):          # KF-01
        sp = Fake([TransportError("session terminated"), resp()])
        r = R(sp).retrieve(REL, len(DATA), SHA)
        self.assertTrue(r.ok); self.assertEqual(sp.calls[0], sp.calls[1]); self.assertEqual(r.receipt["attempts"], 2)
    def test_wrong_root_prefix_toggles(self):                              # KF-02
        sp = Fake([TransportError("404 itemNotFound"), resp()], listing=[{"name": "f.txt"}])
        r = R(sp, refresh_ids=lambda: None).retrieve(REL, len(DATA), SHA)
        self.assertTrue(r.ok)
    def test_not_found_confirmed_by_listing(self):                         # KF-03 never claims absence from a read miss alone
        sp = Fake([TransportError("404 not found")] * 4, listing=[{"name": "other.txt"}])
        r = R(sp).retrieve(REL)
        self.assertFalse(r.ok); self.assertEqual(r.receipt["trail"][-1][3], "ABSENT")
        self.assertEqual(len(sp.calls), 1)   # stops at the confirmed absence, no blind retries
        self.assertEqual(r.receipt["trail"][-2][2], "NOT_FOUND")
    def test_search_lag_style_miss_but_listed_is_not_absent(self):         # KF-04
        refreshed = []
        sp = Fake([TransportError("404 not found"), resp()], listing=[{"name": "f.txt", "size": len(DATA)}])
        r = R(sp, refresh_ids=lambda: refreshed.append(1)).retrieve(REL, len(DATA), SHA)
        self.assertTrue(r.ok); self.assertEqual(refreshed, [1])
    def test_hash_mismatch_rereads_once_then_fails_with_evidence(self):    # KF-05
        bad = resp(b"other bytes")
        r = R(Fake([bad] * 6)).retrieve(REL, None, SHA)
        self.assertFalse(r.ok); self.assertIn("HASH_MISMATCH", [t[2] for t in r.receipt["trail"]])
    def test_partial_transfer_recovered_on_reread(self):                   # KF-06
        r = R(Fake([resp(DATA[:5]), resp()])).retrieve(REL, len(DATA), SHA)
        self.assertTrue(r.ok); self.assertEqual(r.receipt["attempts"], 2)
    def test_partial_transfer_caught_by_byte_count_alone(self):
        sp = Fake([resp(DATA[:5]), resp()])
        r = R(sp).retrieve(REL, len(DATA), None)
        self.assertTrue(r.ok); self.assertEqual(r.receipt["attempts"], 2); self.assertEqual(sp.calls[0], sp.calls[1])
        r2 = R(Fake([resp(DATA[:5])] * 6)).retrieve(REL, len(DATA), None)
        self.assertFalse(r2.ok)
    def test_listed_but_unreadable_is_bounded(self):
        n = []
        sp = Fake([TransportError("404 not found")] * 200, listing=[{"name": "f.txt"}])
        r = R(sp, max_attempts=4, refresh_ids=lambda: n.append(1)).retrieve(REL)
        self.assertFalse(r.ok); self.assertLessEqual(len(sp.calls), 4); self.assertLessEqual(len(n), 4)
    def test_transport_lying_hash_is_caught(self):                         # trust bytes not claims
        r = R(Fake([resp(sha="0"*64)] * 6)).retrieve(REL)
        self.assertFalse(r.ok)
    def test_rate_limit_bounded_backoff(self):                             # KF-07
        sleeps = []
        sp = Fake([TransportError("429 Too Many Requests")] * 2 + [resp()])
        r = Resolver({"sp_v2.read_bytes": sp}, "claude_code", sleep=sleeps.append).retrieve(REL, len(DATA), SHA)
        self.assertTrue(r.ok); self.assertEqual(sleeps, [0.5, 1])
    def test_attempts_are_bounded(self):
        sp = Fake([TransportError("weird failure")] * 50)
        r = R(sp, max_attempts=3).retrieve(REL)
        self.assertFalse(r.ok); self.assertLessEqual(len(sp.calls), 3)
    def test_unclassified_is_logged_as_unclassified(self):                 # KF-08
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "e.jsonl")
            R(Fake([TransportError("flux capacitor")] * 6), log_path=log).retrieve(REL)
            self.assertEqual(events.load(log)[0]["failure_class"], F.UNCLASSIFIED)
    def test_refused_extension_falls_to_sp_route_only(self):               # KF-09
        sp, ms = Fake([resp()]), Fake([TransportError("refused")])
        r = Resolver({"ms.read_resource": ms, "sp_v2.read_bytes": sp}, "claude_code", sleep=lambda s: None).retrieve("a/x.zip", len(DATA), SHA)
        self.assertTrue(r.ok); self.assertEqual(ms.calls, [])
    def test_event_written_for_every_retrieval(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "e.jsonl")
            R(Fake([resp()]), log_path=log).retrieve(REL, len(DATA), SHA)
            R(Fake([TransportError("session terminated"), resp()]), log_path=log).retrieve(REL, len(DATA), SHA)
            ev = events.load(log)
            self.assertEqual([e["actual_result"] for e in ev], ["SUCCESS", "RECOVERED"])
            self.assertTrue(ev[0]["first_attempt_success"]); self.assertFalse(ev[1]["first_attempt_success"])
            self.assertEqual(ev[1]["failure_mechanism"], F.TRANSIENT)
    def test_verify_mcp_result(self):
        v = verify_mcp_result(resp(), len(DATA), SHA); self.assertTrue(v["sha_ok"] and v["bytes_ok"])
        self.assertFalse(verify_mcp_result(resp(), 1, SHA)["bytes_ok"])

class ClassifyTests(unittest.TestCase):
    def test_known(self):
        self.assertEqual(F.classify("Session terminated"), F.TRANSIENT)
        self.assertEqual(F.classify("HTTP 404"), F.NOTFOUND)
        self.assertEqual(F.classify("xyz"), F.UNCLASSIFIED)
    def test_observed_2026_12_19_gaps_now_classified(self):   # regression for the 12 Odoo MCP errors and the sp_search 403
        self.assertEqual(F.classify("Request-sent"), F.TRANSPORT_STATE)
        self.assertEqual(F.classify("Idle"), F.TRANSPORT_STATE)
        self.assertEqual(F.classify("Client error '403 Forbidden' for url"), F.PERMISSION)
        self.assertEqual(F.RECOVERY[F.PERMISSION], "change_route_no_retry")

def ev(**kw):
    base = dict(attempted_outcome="a", actual_result="SUCCESS", tool="t", source="s", identity="claude_code", first_attempt_success=True, ts="2026-12-19T12:00:00Z")
    base.update(kw); return events.make_event(**base)

class MeasureTests(unittest.TestCase):
    def test_no_events_is_insufficient_not_zero(self):
        m = measures.compute([])
        for k, v in m.items():
            if isinstance(v, dict): self.assertEqual(v["value"], measures.INSUFF, k)
    def test_no_composite_health_score(self):
        self.assertNotIn("health_score", measures.compute([]))
    def test_first_attempt_rate(self):
        es = [ev() for _ in range(4)] + [ev(actual_result="RECOVERED", first_attempt_success=False, failure_mechanism="SESSION_TERMINATED", failure_class="SESSION_TERMINATED", recovery_action="retry", autonomous=True, elapsed_ms=100)]
        m = measures.compute(es)
        self.assertAlmostEqual(m["first_attempt_success_rate"]["value"], 0.8)
        self.assertEqual(m["autonomous_recovery_rate"]["value"], measures.INSUFF)  # n=1 failure
    def test_recorded_grade_excluded_by_default(self):
        es = [ev(evidence_grade="RECORDED") for _ in range(9)]
        self.assertEqual(measures.compute(es)["first_attempt_success_rate"]["value"], measures.INSUFF)
        self.assertEqual(measures.compute(es, grades=("OBSERVED", "RECORDED"))["first_attempt_success_rate"]["value"], 1.0)
    def test_recurring_defects_counted(self):
        f = lambda t: ev(ts=t, actual_result="RECOVERED", first_attempt_success=False, failure_mechanism="SESSION_TERMINATED", failure_class="SESSION_TERMINATED", recovery_action="r", autonomous=True)
        m = measures.compute([f("2026-12-19T12:00:01Z"), f("2026-12-19T12:00:02Z"), f("2026-12-19T12:00:03Z")] + [ev() for _ in range(3)])
        self.assertEqual(m["recurring_known_defects"]["value"], 2)
    def test_cost_measure_needs_metered_cost(self):
        self.assertEqual(measures.compute([ev() for _ in range(9)])["accepted_outcomes_per_dollar"]["value"], measures.INSUFF)
    def test_env_variance(self):
        es = [ev(env="a") for _ in range(3)] + [ev(env="b", first_attempt_success=False, actual_result="RECOVERED", failure_mechanism="X", failure_class="X", recovery_action="r", autonomous=True) for _ in range(3)]
        self.assertAlmostEqual(measures.compute(es)["cross_environment_variance"]["value"], 0.25)

class ClosureTests(unittest.TestCase):
    def setUp(self):
        self.reg = closure.new_register()
        closure.record_failure(self.reg, "SESSION_TERMINATED", "e0", "2026-12-19T10:00:00Z")
    def test_fix_without_passing_regression_test_rejected(self):
        with self.assertRaises(ValueError): closure.record_fix(self.reg, "SESSION_TERMINATED", "FIX1", "", True, "2026-12-19T12:00:00Z")
        with self.assertRaises(ValueError): closure.record_fix(self.reg, "SESSION_TERMINATED", "FIX1", "t", False, "2026-12-19T12:00:00Z")
    def test_fix_built_is_not_closed(self):
        closure.record_fix(self.reg, "SESSION_TERMINATED", "FIX1", "test_session_terminated_retries_same_route_then_ok", True, "2026-12-19T12:00:00Z")
        closure.evaluate(self.reg, [])
        self.assertEqual(self.reg["SESSION_TERMINATED"]["status"], closure.FIX_BUILT)
    def _fixed(self):
        closure.record_fix(self.reg, "SESSION_TERMINATED", "FIX1", "tst", True, "2026-12-19T12:00:00Z")
    def test_closed_only_by_later_observed_exercise(self):
        self._fixed()
        later = ev(ts="2026-12-19T13:00:00Z", actual_result="RECOVERED", first_attempt_success=False, failure_mechanism="SESSION_TERMINATED", failure_class="SESSION_TERMINATED", recovery_action="retry", autonomous=True, exercised_mechanism="SESSION_TERMINATED", fix_id="FIX1")
        closure.evaluate(self.reg, [later]); self.assertEqual(self.reg["SESSION_TERMINATED"]["status"], closure.CLOSED)
    def test_earlier_event_or_recorded_grade_does_not_close(self):
        self._fixed()
        early = ev(ts="2026-12-19T11:00:00Z", exercised_mechanism="SESSION_TERMINATED", fix_id="FIX1", autonomous=True)
        rec = ev(ts="2026-12-19T13:00:00Z", exercised_mechanism="SESSION_TERMINATED", fix_id="FIX1", evidence_grade="RECORDED", autonomous=True)
        closure.evaluate(self.reg, [early, rec]); self.assertEqual(self.reg["SESSION_TERMINATED"]["status"], closure.FIX_BUILT)
    def test_reopen_on_recurrence_failure(self):
        self._fixed()
        ok = ev(ts="2026-12-19T13:00:00Z", exercised_mechanism="SESSION_TERMINATED", fix_id="FIX1", autonomous=True)
        bad = ev(ts="2026-12-19T14:00:00Z", actual_result="FAILED", first_attempt_success=False, failure_mechanism="SESSION_TERMINATED", failure_class="SESSION_TERMINATED", recovery_action="none", autonomous=False, fix_id="FIX1")
        closure.evaluate(self.reg, [ok, bad]); self.assertEqual(self.reg["SESSION_TERMINATED"]["status"], closure.FIX_BUILT)
    def test_measure_verified_improvements(self):
        self._fixed()
        later = ev(ts="2026-12-19T13:00:00Z", exercised_mechanism="SESSION_TERMINATED", fix_id="FIX1", autonomous=True)
        closure.evaluate(self.reg, [later])
        self.assertEqual(measures.compute([later], self.reg)["verified_improvements_per_failure"]["value"], 1.0)
    def test_propagation_exercised_only_with_observed_event(self):
        lanes = {"D007": {"delivered_ref": "p#h", "acknowledged": True}, "D009": {"delivered_ref": "p#h"}, "Navigator": {}}
        e = ev(identity="D007", fix_id="FIX1")
        p = closure.propagation_record(lanes, [e], "FIX1")["lanes"]
        self.assertEqual((p["D007"]["state"], p["D009"]["state"], p["Navigator"]["state"]), ("EXERCISED", "DELIVERED", "NOT_DELIVERED"))
        p2 = closure.propagation_record(lanes, [ev(identity="D007", fix_id="FIX1", evidence_grade="RELAYED")], "FIX1")["lanes"]
        self.assertEqual(p2["D007"]["state"], "ACKNOWLEDGED")

class EventTests(unittest.TestCase):
    def test_invalid_rejected(self):
        with self.assertRaises(ValueError): events.make_event(attempted_outcome="a", actual_result="RECOVERED", tool="t", source="s", identity="i")
        with self.assertRaises(ValueError): events.make_event(bogus=1)
    def test_bad_result_value_rejected(self):
        with self.assertRaises(ValueError): events.make_event(attempted_outcome="a", actual_result="MAYBE", tool="t", source="s", identity="i", failure_mechanism="X", recovery_action="r")
    def test_corrupt_log_line_detected(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "e.jsonl")
            with open(p, "w") as f: f.write("{not json}\n")
            with self.assertRaises(ValueError): events.load(p)
if __name__ == "__main__":
    unittest.main(verbosity=1)
