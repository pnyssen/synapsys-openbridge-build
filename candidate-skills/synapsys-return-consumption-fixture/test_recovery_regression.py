"""Recovery regression for the failure: a return marked consumed although its dispatch record was never updated.
Offline, in-memory fault injection only. Run: python3 -I test_recovery_regression.py"""
import itertools, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from dispatch_projection import DispatchTable, project, h

def row(i, tid): return {"id": i, "x_task_id": tid, "x_dispatch_status": "routed", "x_return_ref": False, "x_returned_at": False}
def packet(k, i, tid):
    f = h.FIX[k]; return ({"id": f["pid"], "expected_return": f["slot"], "dispatch_task_id": i, "task_id": tid}, f["psha"])

class FlakyTable(DispatchTable):
    """mode per write attempt: 'ok', 'raise' (transient error), 'drop' (reports 1 row, persists nothing)."""
    def __init__(self, rows, modes=()):
        super().__init__(rows); self.modes = list(modes); self.attempts = 0
    def update_if(self, rid, expect, values):
        self.attempts += 1; m = self.modes.pop(0) if self.modes else "ok"
        if m == "raise": raise ConnectionError("injected")
        if m == "drop": return 1
        return super().update_if(rid, expect, values)

class R(unittest.TestCase):
    def cycle(self, table, state, k="T1T4", i=264, tid="T1T4"):
        pkt, ps = packet(k, i, tid); return project(pkt, ps, h.mk(k)[1], state, h.NOW, table)
    def key(self, k="T1T4"): f = h.FIX[k]; return (f["pid"], f["psha"], f["slot"])

    def test_r01_write_exception_is_not_consumed_and_recovers(self):
        t, s = FlakyTable([row(264, "T1T4")], ["raise"]), h.new_state()
        o = self.cycle(t, s)
        self.assertEqual((o["dispatch_state"], self.key() in s["consumed"], t.get(264)["x_return_ref"]), ("WRITE_FAILED_RETRY", False, False))
        o = self.cycle(t, s)
        self.assertEqual((o["dispatch_state"], self.key() in s["consumed"], len(t.writes)), ("LINKED", True, 1))
    def test_r02_repeated_failures_then_single_write(self):
        t, s = FlakyTable([row(264, "T1T4")], ["raise", "raise", "drop"]), h.new_state(budget=99)
        states = [self.cycle(t, s)["dispatch_state"] for _ in range(5)]
        self.assertEqual(states, ["WRITE_FAILED_RETRY", "WRITE_FAILED_RETRY", "WRITE_NOT_VERIFIED", "LINKED", "NO_WRITE"])
        self.assertEqual(len(t.writes), 1); self.assertEqual(t.get(264)["x_dispatch_status"], "review")
    def test_r03_silent_drop_detected_by_readback(self):
        t, s = FlakyTable([row(264, "T1T4")], ["drop"]), h.new_state()
        o = self.cycle(t, s)
        self.assertEqual((o["dispatch_state"], o["needs_you"], self.key() in s["consumed"]), ("WRITE_NOT_VERIFIED", True, False))
    def test_r04_recovery_after_worker_restart_no_duplicate(self):
        t = FlakyTable([row(264, "T1T4")], ["raise"]); self.cycle(t, h.new_state())
        s2 = h.new_state(); self.cycle(t, s2); o = self.cycle(t, h.new_state())   # third worker also has empty state
        self.assertEqual((o["dispatch_state"], len(t.writes)), ("ALREADY_LINKED_NOOP", 1))
    def test_r05_cas_lost_same_return_lands_elsewhere_becomes_noop(self):
        t, s = DispatchTable([row(264, "T1T4")]), h.new_state(); pkt, ps = packet("T1T4", 264, "T1T4")
        stale = dict(t.get(264)); orig = t.get
        t.rows[264]["x_return_ref"] = "%s sha256 %s" % (h.FIX["T1T4"]["slot"], h.FIX["T1T4"]["rsha"]); t.rows[264]["x_dispatch_status"] = "review"
        t.get = lambda rid: dict(stale)
        o = project(pkt, ps, h.mk("T1T4")[1], s, h.NOW, t); t.get = orig
        self.assertEqual((o["dispatch_state"], self.key() in s["consumed"], len(t.writes)), ("CAS_LOST_NO_WRITE", False, 0))
        o = project(pkt, ps, h.mk("T1T4")[1], s, h.NOW, t)
        self.assertEqual((o["dispatch_state"], self.key() in s["consumed"], len(t.writes)), ("ALREADY_LINKED_NOOP", True, 0))
    def test_r06_other_valid_return_landing_during_outage_is_never_overwritten(self):
        t, s = FlakyTable([row(264, "T1T4")], ["raise"]), h.new_state()
        self.cycle(t, s)                                                          # T1T4 fails, not consumed
        self.cycle(t, s, k="T2T3", i=264, tid="T1T4")                             # a different valid return claims the record
        mine = t.get(264)["x_return_ref"]; self.assertIn(h.FIX["T2T3"]["rsha"], mine)
        o = self.cycle(t, s)                                                      # original now retried
        self.assertEqual((o["dispatch_state"], o["needs_you"], t.get(264)["x_return_ref"], len(t.writes)), ("CONFLICTING_RETURN", True, mine, 1))
    def test_r07_converged_state_costs_zero_reads_zero_writes(self):
        t, s = FlakyTable([row(264, "T1T4")], ["raise"]), h.new_state()
        self.cycle(t, s); self.cycle(t, s); pkt, ps = packet("T1T4", 264, "T1T4"); st = h.mk("T1T4")[1]
        o = project(pkt, ps, st, s, h.NOW, t)
        self.assertEqual((o["harness_state"], st.reads, len(t.writes)), ("SKIPPED_CONSUMED", 0, 1))
    def test_r08_dispatch_needs_you_raised_once_across_retries(self):
        t = DispatchTable([row(264, "T1T4")]); t.rows[264]["x_dispatch_status"] = "complete"; s = h.new_state(budget=99)
        flags = [self.cycle(t, s)["needs_you"] for _ in range(3)]
        self.assertEqual(flags, [True, False, False]); self.assertEqual(len(t.writes), 0)
    def test_r09_closed_record_hold_is_not_consumed(self):
        t = DispatchTable([row(264, "T1T4")]); t.rows[264]["x_dispatch_status"] = "complete"; s = h.new_state()
        self.cycle(t, s); self.assertNotIn(self.key(), s["consumed"])
        t.rows[264]["x_dispatch_status"] = "routed"; o = self.cycle(t, s)          # human reopens: return is still recoverable
        self.assertEqual(o["dispatch_state"], "LINKED")
    def test_r10_exhaustive_fault_schedules_invariant(self):
        """For every sequence of up to 3 write faults over 3 returns, after enough cycles: consumed => record holds that
        return's ref; at most one write per record; no record holds another return's ref."""
        spec = (("T1T4", 264, "T1T4"), ("T2T3", 265, "T2T3"), ("V20", 276, "TASK275-V20")); n = 0
        for modes in itertools.product(("ok", "raise", "drop"), repeat=3):
            t = FlakyTable([row(264, "T1T4"), row(265, "T2T3"), row(276, "TASK275-V20")], modes); s = h.new_state(budget=99)
            for _ in range(6):
                for k, i, tid in spec: self.cycle(t, s, k, i, tid)
            for k, i, tid in spec:
                f = h.FIX[k]; r = t.get(i)
                self.assertEqual(r["x_dispatch_status"], "review", (modes, k)); self.assertTrue(r["x_return_ref"].startswith(f["slot"]), (modes, k))
                self.assertIn((f["pid"], f["psha"], f["slot"]), s["consumed"], (modes, k))
            self.assertEqual(len(t.writes), 3, modes); n += 1
        self.assertEqual(n, 27)
    def test_r12_cas_guards_return_ref_alone_no_overwrite(self):
        t, s = DispatchTable([row(264, "T1T4")]), h.new_state(); pkt, ps = packet("T1T4", 264, "T1T4"); stale = dict(t.get(264))
        t.rows[264]["x_return_ref"] = "other-valid-return"                         # status still routed: only the ref changed
        t.get = lambda rid: dict(stale)
        o = project(pkt, ps, h.mk("T1T4")[1], s, h.NOW, t)
        self.assertEqual((o["dispatch_state"], t.rows[264]["x_return_ref"], len(t.writes)), ("CAS_LOST_NO_WRITE", "other-valid-return", 0))
    def test_r11_unconsumed_failure_never_leaves_consumed_without_record(self):
        for mode in ("raise", "drop"):
            t, s = FlakyTable([row(264, "T1T4")], [mode]), h.new_state(); self.cycle(t, s)
            self.assertFalse(self.key() in s["consumed"] and not t.get(264)["x_return_ref"], mode)

if __name__ == "__main__": unittest.main(verbosity=1)
