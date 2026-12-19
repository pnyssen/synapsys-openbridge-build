import json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import seat_intake as si
G = si.load_gate()
IDS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]

def led(entries, **kw):
    d = {"ledger": entries}; d.update(kw)
    return "```attempt-ledger\n" + json.dumps(d) + "\n```\n"
def E(tool, path, attempt, route, result, error="", step=None, ts="2026-12-19T14:00:%02dZ", n=0, **kw):
    e = {"tool": tool, "path": path, "attempt": attempt, "route": route, "result": result, "error": error, "ts": ts % n}
    if step is not None: e["step"] = step
    e.update(kw); return e
def steps(done=(), **others):
    out = []
    for i in IDS:
        st = others.get(i) or ("DONE" if i in done else None)
        if st: out.append(f"STEP {i} | {st} | text" + ("" if not isinstance(st, tuple) else ""))
    return "\n".join(out) + "\n"
def end(done, stopped="none", total=10):
    return f"RETURN_END steps_done={done} steps_total={total} stopped_at={stopped}\n"
def chk(t, **kw): return si.check_seat_return(t, IDS, gate=G, **kw)

ALL_DONE = "".join(f"STEP {i} | DONE | ok\n" for i in IDS) + "DECISION: CLEAR. The custodian may run the script.\n" + end(10)
BACKED4 = led([E("sandbox.write", "T277V3_out/part01.py", 1, "primary", "ERROR", "tool call rejected", "4", n=1),
               E("sandbox.write", "T277V3_out/part01.py", 2, "primary", "ERROR", "tool call rejected", "4", n=2),
               E("sandbox.bash", "paste part01 inline", 1, "alternate", "ERROR", "file absent after paste", "4", n=3)])

class T(unittest.TestCase):
    def test_vectors_unchanged_17(self):
        V = json.load(open(os.path.join(ROOT, "EXECUTION_GATE_VECTORS_20261219_v1.json")))["vectors"]
        for v in V:
            r = G.check_return(v["input"]); self.assertEqual((r["accepted"], r["codes"]), (v["expect"]["accepted"], v["expect"]["codes"]), v["name"])
    def test_gate_pin(self):
        with open(os.path.join(ROOT, "execution_gate.py"), "ab") as f: pass
        self.assertEqual(si.GATE_SHA256, "7eb340c3df88a6932ba78e2a482c6846675dabfdffee23129e5f015eccdd37a3")
    def test_complete_accepted(self):
        r = chk(ALL_DONE, require_decision=True); self.assertTrue(r["accepted"], r); self.assertEqual(r["disposition"], "ACCEPT_FINAL")
    def test_no_return_end(self):
        r = chk(ALL_DONE.rsplit("RETURN_END", 1)[0]); self.assertIn("NO_RETURN_END", r["codes"])
    def test_stop_early_partial_keep(self):  # the observed D007/D009 pattern: first steps done, then silence
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + end(4, "4")
        r = chk(t); self.assertEqual(r["disposition"], "PARTIAL_KEEP"); self.assertEqual(r["resume_from"], "4")
        self.assertIn("STEP_9_MISSING", r["codes"])
    def test_claims_complete_with_missing(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + end(4, "none")
        self.assertIn("RETURN_END_CLAIMS_COMPLETE_WITH_MISSING_STEPS", chk(t)["codes"])
    def test_not_run_without_attempt_rejected(self):  # D009 EXEC-GATE retest / v57 kit pattern
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | NOT_RUN | transfer not completed\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "56789") + end(9)
        r = chk(t); self.assertFalse(r["accepted"]); self.assertIn("EXTRA_STOP_WITHOUT_LEDGER", r["codes"])
    def test_not_run_with_ledger_but_no_step_entries(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | NOT_RUN | x\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "56789") + led([E("sp_read_bytes", "a", 1, "primary", "OK", "", "1")]) + end(9)
        self.assertIn("STEP_4_NO_ERROR_ENTRY", chk(t)["codes"])
    def test_not_run_backed_and_continue_accepted(self):  # the desired behaviour: fail, record, keep going
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | NOT_RUN | sandbox write failed\nSTEP 5 | NOT_RUN | dep=4\nSTEP 6 | NOT_RUN | dep=4\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "789") + BACKED4 + end(7)
        r = chk(t); self.assertTrue(r["accepted"], r)
    def test_dep_on_done_step_rejected(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "01234") + "STEP 5 | NOT_RUN | dep=4\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "6789") + led([E("x", "y", 1, "primary", "OK", "", "1")]) + end(9)
        self.assertIn("STEP_5_DEP_NOT_FAILED", chk(t)["codes"])
    def test_dep_unknown_rejected(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123456 78".replace(" ", "")) + "STEP 9 | NOT_RUN | dep=Z7\n" + led([E("x", "y", 1, "primary", "OK", "", "1")]) + end(9)
        self.assertIn("STEP_9_DEP_UNKNOWN", chk(t)["codes"])
    def test_single_primary_error_not_retried(self):
        l = led([E("sandbox.write", "p", 1, "primary", "ERROR", "boom", "4", n=1), E("sandbox.bash", "p", 1, "alternate", "ERROR", "boom", "4", n=2)])
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | NOT_RUN | x\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "56789") + l + end(9)
        self.assertIn("STEP_4_TRANSIENT_NOT_RETRIED", chk(t)["codes"])
    def test_non_transient_class_allows_single(self):
        l = led([E("sandbox.write", "p", 1, "primary", "ERROR", "403", "4", n=1, **{"class": "NON_TRANSIENT"}), E("sandbox.bash", "p", 1, "alternate", "ERROR", "403", "4", n=2)])
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | FAILED | x\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "56789") + l + end(9)
        self.assertTrue(chk(t)["accepted"])
    def test_alternate_not_tried(self):
        l = led([E("w", "p", 1, "primary", "ERROR", "e", "4", n=1), E("w", "p", 2, "primary", "ERROR", "e", "4", n=2)])
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | NOT_RUN | x\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "56789") + l + end(9)
        self.assertIn("STEP_4_ALTERNATE_NOT_TRIED", chk(t)["codes"])
    def test_alternate_none_reason_per_step(self):
        l = led([E("w", "p", 1, "primary", "ERROR", "e", "4", n=1), E("w", "p", 2, "primary", "ERROR", "e", "4", n=2)], alternate_none_reason={"4": "only route to sandbox"})
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | NOT_RUN | x\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "56789") + l + end(9)
        self.assertTrue(chk(t)["accepted"])
    def test_partial_step_needs_backing(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in "0123") + "STEP 4 | PARTIAL | x\n" + "".join(f"STEP {i} | DONE | ok\n" for i in "56789") + end(9)
        self.assertFalse(chk(t)["accepted"])
    def test_two_ledger_blocks(self):
        t = ALL_DONE.rsplit("DECISION", 1)[0] + led([]) + led([]) + "DECISION: CLEAR.\n" + end(10)
        self.assertIn("MULTIPLE_LEDGER_BLOCKS", chk(t)["codes"])
    def test_disposition_partial_without_ledger(self):  # v57 kit return pattern: Disposition PARTIAL, NOT_RUN rows, NOT_FILED
        t = "D009 disposition: PARTIAL\nStatus: PARTIAL\nOffline kit assembly | NOT_RUN\nVerdict filing and readback | NOT_FILED\nNo connector failure was observed.\n"
        r = chk(t); self.assertFalse(r["accepted"]); self.assertIn("EXTRA_STOP_WITHOUT_LEDGER", r["codes"]); self.assertIn("NOT_FILED_WITHOUT_BLOCKER", r["codes"])
    def test_disposition_partial_alone(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in IDS) + "Disposition: PARTIAL\n" + end(10)
        self.assertIn("EXTRA_STOP_WITHOUT_LEDGER", chk(t)["codes"])
    def test_lowercase_not_retrieved_prose(self):
        r = chk("The start file was not retrieved by the seat.\n"); self.assertIn("EXTRA_STOP_WITHOUT_LEDGER", r["codes"])
    def test_retrieved_then_not_filed_no_blocker(self):  # gate behaviour retained
        t = "".join(f"STEP {i} | DONE | ok\n" for i in IDS) + "NOT_FILED - incomplete review.\nThere is no observed connector blocker.\n" + led([E("sp_read_bytes", "a", 1, "primary", "OK", "", n=1)]) + end(10)
        r = chk(t); self.assertIn("NOT_FILED_WITHOUT_BLOCKER", r["codes"]); self.assertFalse(r["accepted"])
    def test_hold_with_basis_ok_when_complete(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in IDS) + "DECISION: HOLD. release docket\n" + led([], hold_basis={"kind": "RELEASE_REQUIRED", "owner": "D007", "effect": "install archive"}) + end(10)
        self.assertTrue(chk(t, require_decision=True)["accepted"])
    def test_decision_hold_defects_needs_hold_basis(self):  # adoption friction: a step-9 HOLD for defects is rejected by the gate unless it carries hold_basis
        t = "".join(f"STEP {i} | DONE | ok\n" for i in IDS) + "DECISION: HOLD. Defects: C03.\n" + end(10)
        self.assertIn("HOLD_WITHOUT_ATTEMPTS", chk(t, require_decision=True)["codes"])
    def test_decision_required(self):
        self.assertIn("NO_DECISION_LINE", chk("".join(f"STEP {i} | DONE | ok\n" for i in IDS) + end(10), require_decision=True)["codes"])
    def test_done_count_mismatch(self):
        t = "".join(f"STEP {i} | DONE | ok\n" for i in IDS) + end(7)
        self.assertIn("RETURN_END_DONE_MISMATCH", chk(t)["codes"])
    def test_total_mismatch(self):
        self.assertIn("RETURN_END_TOTAL_MISMATCH", chk("".join(f"STEP {i} | DONE | ok\n" for i in IDS) + end(10, total=9))["codes"])
    def test_stopped_at_done_step_invalid(self):
        self.assertIn("RETURN_END_STOPPED_AT_INVALID", chk("".join(f"STEP {i} | DONE | ok\n" for i in IDS) + end(10, "3"))["codes"])
    def test_unexpected_step_ids(self):
        self.assertIn("UNEXPECTED_STEP_IDS", chk("".join(f"STEP {i} | DONE | ok\n" for i in IDS) + "STEP 77 | DONE | x\n" + end(10))["codes"])
    def test_table_row_format_parses(self):
        self.assertEqual(si.parse_steps("| T1 | NOT_RUN | no attempt |\n")["T1"]["status"], "NOT_RUN")
    def test_gate_hash_tamper(self):
        import tempfile, shutil
        d = tempfile.mkdtemp(); p = os.path.join(d, "execution_gate.py"); shutil.copy(os.path.join(ROOT, "execution_gate.py"), p)
        open(p, "ab").write(b"#"); 
        with self.assertRaises(RuntimeError): si.load_gate(p)
if __name__ == "__main__": unittest.main()
