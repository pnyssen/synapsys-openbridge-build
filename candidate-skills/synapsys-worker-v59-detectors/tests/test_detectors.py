import os, sys, hashlib, unittest
from datetime import datetime, timezone
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(D))
import worker_v59_detectors as d
rd = lambda n: open(os.path.join(D, "fixtures", n)).read()
NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)
ST = b'{"rev":56}'
STATE = {"rev": 56, "sha256": hashlib.sha256(ST).hexdigest()}

class Returns(unittest.TestCase):
    def test_real_t2t3(self):
        f = d.check_return(d.classify_return(rd("t2t3_negative_return.md")), "HOLD")
        self.assertIn("NO_CLOSING_VERDICT", f); self.assertIn("NOT_REVIEWED", f)
    def test_real_t1t4_clean(self):
        self.assertEqual(d.check_return(d.classify_return(rd("t1t4_positive_return.md")), "PASS", accepted=True), [])
    def test_false_accept(self):
        c = d.classify_return("status: D009_ASSURANCE_COMPLETE\nverdict: HOLD\n\nverdict: HOLD\n")
        self.assertIn("FALSE_ACCEPT", d.check_return(c, accepted=True))
        self.assertIn("FALSE_ACCEPT", d.check_return(c, dispatch_returned=True))
    def test_mismatch(self):
        self.assertIn("VERDICT_MISMATCH", d.check_return(d.classify_return("status: D009_ASSURANCE_COMPLETE\nverdict: PASS\n\nverdict: HOLD\n")))

class Links(unittest.TestCase):
    def test_link_gap(self):
        rows = [{"id": 1, "status": "routed", "routed_at": "2026-12-10T00:00:00Z"},
                {"id": 2, "status": "routed", "routed_at": "2026-12-17T00:00:00Z"},
                {"id": 3, "status": "returned", "return_ref": "x"},
                {"id": 4, "status": "routed", "routed_at": "2026-12-01T00:00:00Z", "return_ref": "y"},
                {"id": 5, "status": "routed"},
                {"id": 6, "status": "routed", "routed_at": "2026-12-14T00:00:00Z"},
                {"id": 7, "status": "routed", "routed_at": "2026-12-15T00:00:00Z"}]
        self.assertEqual(d.link_gaps(rows, NOW), [(1, 7), (5, None), (6, 3)])   # exactly max_days is a gap, 2 days is not
    def test_consume_before_link(self):
        rows = [{"id": 1}, {"id": 2, "return_ref": "r", "return_ref_observed_at": "2026-12-16T10:00:00Z"},
                {"id": 3, "return_ref": "r", "return_ref_observed_at": "2026-12-16T12:00:00Z"},
                {"id": 4, "return_ref": "r"}]
        w = [{"id": "a", "dispatch_id": 1, "consumed": True, "consumed_at": "2026-12-16T11:00:00Z"},
             {"id": "b", "dispatch_id": 2, "consumed": True, "consumed_at": "2026-12-16T11:00:00Z"},
             {"id": "c", "dispatch_id": 3, "consumed": True, "consumed_at": "2026-12-16T11:00:00Z"},
             {"id": "d", "dispatch_id": 4, "consumed": True, "consumed_at": "2026-12-16T11:00:00Z"},
             {"id": "e", "dispatch_id": 9, "consumed": True, "consumed_at": "2026-12-16T11:00:00Z"},
             {"id": "f", "dispatch_id": 1, "consumed": False}]
        self.assertEqual(d.consume_before_link(w, rows), [("a", "CONSUME_BEFORE_LINK"), ("c", "CONSUME_LINK_AFTER"),
                                                          ("d", "CONSUME_LINK_UNTIMED"), ("e", "CONSUME_NO_DISPATCH")])
    def test_overflow_boundary(self):
        g = {"return_watch": [0] * 3}
        self.assertEqual(d.watch_overflow(g, 8, 11), ["WATCH_OVERFLOW"])
        self.assertEqual(d.watch_overflow(g, 8, 5), [])   # exactly at cap is allowed

class Pointer(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(d.pointer_state_check("revision 56", STATE, {"rev": 56}, ST, True, [56]), [])
    def test_stale_pointer_real_case(self):
        self.assertEqual(d.pointer_state_check("Current revision: 51", STATE, {"rev": 56}, ST), ["POINTER_STALE"])
    def test_capsule_mismatch_and_hash(self):
        self.assertEqual(d.pointer_state_check("rev 56", STATE, {"rev": 55}, b"x"), ["CAPSULE_STATE_MISMATCH", "STATE_HASH_MISMATCH"])
    def test_missing_rev_and_approved_not_consumed(self):
        self.assertEqual(d.pointer_state_check("no number", STATE, {"rev": 56}, ST, False, [56]), ["POINTER_REV_MISSING", "APPROVED_NOT_CONSUMED"])

class RunAll(unittest.TestCase):
    def test_deterministic_and_combined(self):
        snap = {"returns": [{"id": "T2T3", "text": rd("t2t3_negative_return.md"), "expected_verdict": "HOLD"}],
                "rows": [{"id": 1, "status": "routed", "routed_at": "2026-12-01T00:00:00Z"}],
                "watch": [{"id": "a", "dispatch_id": 1, "consumed": True, "consumed_at": "2026-12-16T11:00:00Z"}],
                "gate": {"return_watch": [0] * 9},
                "pointer": {"pointer_text": "rev 51", "state": STATE, "capsule": {"rev": 56}, "approvals": [56]}}
        a = d.run_all(snap, NOW)
        self.assertEqual(a, d.run_all(snap, NOW))
        got = {c for _, _, c in a}
        self.assertEqual(got, {"NO_CLOSING_VERDICT", "NOT_REVIEWED", "LINK_GAP", "CONSUME_BEFORE_LINK", "WATCH_OVERFLOW",
                               "POINTER_STALE", "APPROVED_NOT_CONSUMED"})
    def test_clean_snapshot_empty(self):
        self.assertEqual(d.run_all({}, NOW), [])
if __name__ == "__main__": unittest.main()


class LiveShapedReplay(unittest.TestCase):
    """Real V19 dispatch rows 257-277 read 2026-12-17 (read-only). Not the live gate: the gate path was not located."""
    def test_known_link_gaps_reproduced(self):
        import json
        rows = json.load(open(os.path.join(D, "fixtures", "dispatch_rows_live_20261217.json")))["rows"]
        now = datetime(2026, 12, 17, 1, 10, tzinfo=timezone.utc)
        gaps = [i for i, _ in d.link_gaps(rows, now)]
        self.assertEqual(gaps, [257] + list(range(262, 277)))     # 16 rows; 277 is 2 days old so not yet a gap
        self.assertEqual([r["id"] for r in rows if r["status"] == "returned" and r.get("return_ref")], [258, 259, 260, 261])


class LiveGateReplay(unittest.TestCase):
    """Real QUEUE_GATE.json (trimmed) read 2026-12-17: the Worker recorded verdict_last HOLD for a return with no closing verdict."""
    def setUp(self):
        import json
        self.g = json.load(open(os.path.join(D, "fixtures", "queue_gate_live_20261217.json")))["gate"]
        self.rec = {e["id"]: e for e in self.g["return_consumption"]}

    def test_t2t3_gate_overstates_and_t1t4_clean(self):
        t2 = self.rec["PKT-20261214-CHG799-D009-T2T3-NEGATIVE"]; t1 = self.rec["PKT-20261214-CHG799-D009-T1T4-POSITIVE"]
        self.assertEqual(d.gate_record_check(t2, rd("t2t3_negative_return.md")), ["GATE_VERDICT_OVERSTATES"])
        self.assertEqual(d.gate_record_check(t1, rd("t1t4_positive_return.md")), [])

    def test_differs_and_run_all_on_live_gate(self):
        self.assertEqual(d.gate_record_check({"verdict_last": "PASS"}, "status: D009_ASSURANCE_COMPLETE\nverdict: HOLD\n\nverdict: HOLD\n"), ["GATE_VERDICT_DIFFERS"])
        snap = {"gate": self.g, "texts": {"PKT-20261214-CHG799-D009-T2T3-NEGATIVE": rd("t2t3_negative_return.md"),
                                          "PKT-20261214-CHG799-D009-T1T4-POSITIVE": rd("t1t4_positive_return.md")}}
        self.assertEqual(d.run_all(snap, NOW), [("gate", "PKT-20261214-CHG799-D009-T2T3-NEGATIVE", "GATE_VERDICT_OVERSTATES")])

    def test_live_gate_is_fresh_and_watch_within_cap(self):
        import worker_v59_detectors as m
        self.assertEqual(m.watch_overflow(self.g), [])
