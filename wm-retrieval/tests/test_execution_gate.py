import json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from wm_retrieval.execution_gate import check_return, claims

def led(entries, **extra):
    d = {"ledger": entries}; d.update(extra)
    return "\n```attempt-ledger\n" + json.dumps(d) + "\n```\n"
def E(tool="sp_v2.sp_read_bytes", path="a/b.md", attempt=1, route="primary", result="ERROR", error="HTTP 503", ts="2026-12-19T12:00:00Z"):
    return {"tool": tool, "path": path, "attempt": attempt, "route": route, "result": result, "error": error if result == "ERROR" else "", "ts": ts}

class RealCases(unittest.TestCase):
    def test_case1_premature_stop_no_blocker(self):  # seat reported a boundary without invoking the connector
        t = "Disposition: UNAVAILABLE. I cannot retrieve the file; reporting boundary."
        r = check_return(t); self.assertFalse(r["accepted"]); self.assertIn("NO_LEDGER_BLOCK", r["codes"]); self.assertIn("STOP_WITHOUT_ATTEMPTS", r["codes"])
    def test_case2_retrieval_success_then_not_filed(self):  # D007/D009: retrieved fine, then NOT_FILED, 'no connector blocker'
        t = "NOT_FILED - incomplete review.\nThere is no observed connector blocker. The substantive review remains unfinished." + led(
            [E(result="OK", path="p/start.md"), E(result="OK", path="p/selftest.txt", ts="2026-12-19T12:01:00Z")])
        r = check_return(t); self.assertFalse(r["accepted"])
        self.assertIn("NOT_FILED_WITHOUT_BLOCKER", r["codes"]); self.assertIn("PREMATURE_STOP_NO_BLOCKER", r["codes"])
    def test_case2b_vague_blocker_text_rejected(self):
        t = "NOT_FILED" + led([E(result="OK"), E(result="ERROR", attempt=2, ts="2026-12-19T12:01:00Z")], blocker={"ref": 1, "class": "X", "observed": "incomplete review"})
        self.assertIn("BLOCKER_REASON_VAGUE", check_return(t)["codes"])
    def test_case3_hold_without_attempts(self):
        r = check_return("Part D - Combined release: HOLD"); self.assertFalse(r["accepted"]); self.assertIn("HOLD_WITHOUT_ATTEMPTS", r["codes"])

class ImplicitStops(unittest.TestCase):
    def test_prose_stop_without_token_is_gated(self):  # the seat wording: no status token at all
        for t in ("I cannot retrieve the file, so I am reporting a boundary.", "The connector was unable to read the path.", "The file is unavailable."):
            r = check_return(t); self.assertFalse(r["accepted"], t); self.assertIn("NO_LEDGER_BLOCK", r["codes"])
    def test_prose_stop_with_full_ledger_accepted(self):
        t = "I could not retrieve the file after retries." + led([E(), E(attempt=2, ts="2026-12-19T12:00:05Z"), E(tool="ms.read", route="alternate", ts="2026-12-19T12:00:10Z", error="HTTP 403")])
        self.assertTrue(check_return(t)["accepted"])
    def test_ordinary_prose_not_gated(self):
        self.assertTrue(check_return("Retrieved the file; bytes and sha256 match. Review complete and filed.")["accepted"])

class Accepts(unittest.TestCase):
    def test_no_stop_claim_not_gated(self):
        self.assertTrue(check_return("Reviewed and filed. All parts PASS.")["accepted"])
    def test_retrieval_stop_with_full_ledger(self):
        t = "NOT_RETRIEVED" + led([E(), E(attempt=2, ts="2026-12-19T12:00:05Z"), E(tool="ms_graph.read_resource", route="alternate", attempt=1, ts="2026-12-19T12:00:10Z", error="HTTP 403")])
        r = check_return(t); self.assertTrue(r["accepted"], r["codes"])
    def test_not_filed_with_observed_blocker(self):
        t = "NOT_FILED" + led([E(tool="sp_v2.sp_write", path="05/x.md", error="423 locked"), E(tool="sp_v2.sp_write", path="05/x.md", attempt=2, ts="2026-12-19T12:00:05Z", error="423 locked"),
                              E(tool="ms_graph.upload", route="alternate", ts="2026-12-19T12:00:10Z", error="403 forbidden")],
                             blocker={"ref": 2, "class": "NON_TRANSIENT", "observed": "403 forbidden on alternate upload after 423 on primary"})
        r = check_return(t); self.assertTrue(r["accepted"], r["codes"])
    def test_hold_for_release_needs_no_attempts(self):
        t = "HOLD" + led([], hold_basis={"kind": "RELEASE_REQUIRED", "owner": "D007", "effect": "delete root WO folders"})
        r = check_return(t); self.assertTrue(r["accepted"], r["codes"])
    def test_non_transient_single_attempt_ok_with_alternate_none_reason(self):
        t = "UNAVAILABLE" + led([E(error="404 not found")], blocker={"class": "NON_TRANSIENT"}, alternate_none_reason="only route; file absent per parent listing")
        r = check_return(t); self.assertTrue(r["accepted"], r["codes"])

class Rejects(unittest.TestCase):
    def test_transient_not_retried(self):
        t = "NOT_RETRIEVED" + led([E(), E(tool="ms.read", route="alternate", ts="2026-12-19T12:00:05Z")])
        self.assertIn("TRANSIENT_NOT_RETRIED", check_return(t)["codes"])
    def test_alternate_not_tried(self):
        t = "NOT_RETRIEVED" + led([E(), E(attempt=2, ts="2026-12-19T12:00:05Z")])
        self.assertIn("ALTERNATE_ROUTE_NOT_TRIED", check_return(t)["codes"])
    def test_all_ok_but_claims_retrieval_failure(self):
        t = "UNAVAILABLE" + led([E(result="OK"), E(result="OK", attempt=2, ts="2026-12-19T12:00:05Z"), E(result="OK", tool="ms.read", route="alternate", ts="2026-12-19T12:00:06Z")])
        c = check_return(t)["codes"]; self.assertIn("NO_FAILED_PRIMARY_ATTEMPT", c)
    def test_blocker_ref_points_at_ok_entry(self):
        t = "NOT_FILED" + led([E(result="OK")], blocker={"ref": 0, "class": "X", "observed": "file locked by another process"})
        self.assertIn("BLOCKER_NOT_BACKED_BY_ERROR_ENTRY", check_return(t)["codes"])
    def test_blocker_ref_out_of_range(self):
        t = "NOT_FILED" + led([E()], blocker={"ref": 5, "class": "X", "observed": "locked"})
        self.assertIn("BLOCKER_NOT_BACKED_BY_ERROR_ENTRY", check_return(t)["codes"])
    def test_ledger_not_json(self):
        self.assertIn("LEDGER_NOT_JSON", check_return("HOLD\n```attempt-ledger\n{nope\n```")["codes"])
    def test_attempt_sequence_gap(self):
        t = "HOLD" + led([E(attempt=1), E(attempt=3, ts="2026-12-19T12:00:05Z")])
        self.assertIn("ENTRY_1_ATTEMPT_SEQUENCE", check_return(t)["codes"])
    def test_timestamp_regression_and_bad_ts(self):
        t = "HOLD" + led([E(ts="2026-12-19T12:05:00Z"), E(attempt=2, ts="2026-12-19T12:00:00Z")])
        self.assertIn("ENTRY_1_TS_REGRESSION", check_return(t)["codes"])
        self.assertIn("ENTRY_0_BAD_TS", check_return("HOLD" + led([E(ts="yesterday")]))["codes"])
    def test_error_without_text(self):
        e = E(); e["error"] = ""
        self.assertIn("ENTRY_0_ERROR_WITHOUT_TEXT", check_return("HOLD" + led([e]))["codes"])
    def test_hold_basis_missing_owner(self):
        t = "HOLD" + led([], hold_basis={"kind": "RELEASE_REQUIRED", "owner": "", "effect": "x"})
        self.assertIn("HOLD_WITHOUT_ATTEMPTS", check_return(t)["codes"])
    def test_hold_basis_does_not_excuse_retrieval_stop(self):
        t = "HOLD UNAVAILABLE" + led([], hold_basis={"kind": "RELEASE_REQUIRED", "owner": "D007", "effect": "x"})
        self.assertIn("STOP_WITHOUT_ATTEMPTS", check_return(t)["codes"])
        self.assertIn("HOLD_WITHOUT_ATTEMPTS", check_return(t)["codes"])  # a hold_basis never excuses a mixed retrieval stop
    def test_claims_not_matched_inside_words(self):
        self.assertEqual(claims("ON_HOLD_LIST and HOLDING and UNAVAILABLE_X"), [])
if __name__ == "__main__":
    unittest.main()
