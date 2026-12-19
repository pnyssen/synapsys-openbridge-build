"""Live return consumption: the REAL filed D009 returns (bytes verified against the Worker record) and mutated variants."""
import json, os, sys, unittest
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H); sys.path.insert(0, ROOT)
import return_consumer as R
L = ROOT + "/evidence/live_returns/"
def rb(n):
    with open(L + n, "rb") as f: return f.read()
T2 = rb("RETURN_D009_CHG799_T2T3_NEGATIVE_20261214_V1.md"); T1 = rb("RETURN_D009_CHG799_T1T4_POSITIVE_20261214_V1.md")
W2 = {"id": "T2T3", "bytes": 874, "sha256": "e99430709b13308adcb7d002630b7e754f874882e0fa9dc8495338592b863985"}
W1 = {"id": "T1T4", "bytes": 2061, "sha256": "944f19ce077ad8db098787233bf1db12c6c5ba02c5c57c6dd14a7ff0cb804f52"}
class C(unittest.TestCase):
    def test_real_t2t3_a_refusal_recorded_as_hold_is_flagged_not_trusted_as_assurance(s):
        r = R.consume(W2, T2); s.assertEqual(r["status"], "RETURN_PRESENT_VERIFIED"); s.assertEqual((r["verdict_first"], r["verdict_last"]), ("HOLD", "HOLD"))
        s.assertEqual(set(r["flags"]), {"VERDICT_WITHOUT_REVIEW", "NO_CLOSING_VERDICT", "EXPECTED_HASH_PLACEHOLDER"})
    def test_real_t1t4_pass_is_present_but_a_static_pass_is_flagged(s):
        r = R.consume(W1, T1); s.assertEqual((r["status"], r["verdict_last"], r["report_status"]), ("RETURN_PRESENT_VERIFIED", "PASS", "D009_ASSURANCE_COMPLETE")); s.assertEqual(r["flags"], ["PASS_WITHOUT_EXECUTION_STATEMENT"])
    def test_task275_header_excerpt_complete_label_with_hold_verdict(s):
        p = R.parse_return(rb("RETURN_D009_TASK275_HEADER_EXCERPT.txt").split(b"\n", 1)[1]); s.assertIn("COMPLETION_LABEL_OVERSTATES", R.false_completion(p))
    def test_wrong_bytes_or_unretrievable_never_read_as_present_or_absent(s):
        s.assertEqual(R.consume(W1, T1 + b"x")["status"], "MISMATCH"); s.assertEqual(R.consume(W1, None)["status"], "UNVERIFIED_NOT_RETRIEVED")
    def test_clean_pass_with_execution_has_no_flags(s):
        b = b"# R\n\nstatus: D009_ASSURANCE_COMPLETE\nverdict: PASS\n\n## Reviewer text\n\nexecuted: 12 passed: 12\n\nverdict: PASS"
        s.assertEqual(R.false_completion(R.parse_return(b)), [])
    def test_first_last_verdict_difference_flagged(s):
        b = b"# R\n\nstatus: X\nverdict: PASS\n\n## Reviewer text\n\nexecuted 3 tests\n\nverdict: HOLD"; s.assertIn("VERDICT_FIRST_LAST_DIFFER", R.false_completion(R.parse_return(b)))
if __name__ == "__main__": unittest.main()
