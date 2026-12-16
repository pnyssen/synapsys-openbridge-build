import hashlib, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from dispatch_projection import DispatchTable, project, return_ref_value, h

HARNESS_SHA = "85a7828269a55d06433017673fcb19c3c36b511f0007cfdb4e9c22446e892ec8"

def row(i, tid, status="routed"):
    return {"id": i, "x_task_id": tid, "x_dispatch_status": status, "x_return_ref": False, "x_returned_at": False}

def packet(k, i, tid):
    f = h.FIX[k]; return ({"id": f["pid"], "expected_return": f["slot"], "dispatch_task_id": i, "task_id": tid}, f["psha"])

class T(unittest.TestCase):
    def setUp(self):
        self.table = DispatchTable([row(264, "T1T4"), row(265, "T2T3"), row(276, "TASK275-V20")])
        self.state = h.new_state()
    def run1(self, k, i, tid, store=None, state=None, table=None):
        pkt, ps = packet(k, i, tid); st = store or h.mk(k)[1]
        return project(pkt, ps, st, state or self.state, h.NOW, table or self.table), st

    def test_01_harness_is_the_filed_one(self):
        data = open(os.path.join(HERE, "vendor", "step1h_reference_checker_and_acceptance_tests.py"), "rb").read()
        self.assertEqual((hashlib.sha256(data).hexdigest(), len(data)), (HARNESS_SHA, 16631))
    def test_02_placed_return_populates_record(self):
        o, st = self.run1("T1T4", 264, "T1T4"); r = self.table.get(264)
        self.assertEqual((o["dispatch_state"], o["affected"], st.reads), ("LINKED", 1, 1))
        self.assertEqual(r["x_dispatch_status"], "review")             # consumed, never complete
        self.assertEqual(r["x_return_ref"], "%s sha256 %s" % (h.FIX["T1T4"]["slot"], h.FIX["T1T4"]["rsha"]))
        self.assertEqual(r["x_returned_at"], "2026-12-14T14:53:48.431Z"); self.assertEqual(r["x_task_id"], "T1T4")
    def test_03_hold_return_is_recorded_not_accepted(self):
        o, _ = self.run1("T2T3", 265, "T2T3"); self.assertEqual(o["dispatch_state"], "LINKED")
        self.assertEqual(self.table.get(265)["x_dispatch_status"], "review")
    def test_04_exactly_once_same_worker_state(self):
        self.run1("T1T4", 264, "T1T4"); o, st = self.run1("T1T4", 264, "T1T4")
        self.assertEqual((o["harness_state"], st.reads, len(self.table.writes)), ("SKIPPED_CONSUMED", 0, 1))   # second pass: zero reads, zero writes
    def test_05_exactly_once_after_worker_state_loss(self):
        self.run1("T1T4", 264, "T1T4"); o, _ = self.run1("T1T4", 264, "T1T4", state=h.new_state())
        self.assertEqual((o["dispatch_state"], o["affected"], len(self.table.writes)), ("ALREADY_LINKED_NOOP", 0, 1))
    def test_06_duplicate_concurrent_delivery_cas(self):
        pkt, ps = packet("T1T4", 264, "T1T4"); a = h.mk("T1T4")[1]; b = h.mk("T1T4")[1]
        o1 = project(pkt, ps, a, h.new_state(), h.NOW, self.table); o2 = project(pkt, ps, b, h.new_state(), h.NOW, self.table)
        self.assertEqual((o1["affected"], o2["affected"], len(self.table.writes)), (1, 0, 1))
    def test_07_path_escape_no_read_no_write(self):
        st = h.Store({}); bad = {"id": "P", "expected_return": "MESH_QUEUE/RETURNS/../INBOX/x.json", "dispatch_task_id": 264, "task_id": "T1T4"}
        o = project(bad, "a" * 64, st, self.state, h.NOW, self.table)
        self.assertEqual((o["harness_state"], o["dispatch_state"], st.reads, len(self.table.writes)), ("REJECTED_PATH", "NO_WRITE", 0, 0))
    def test_08_unhashable_slot_does_not_halt_cycle(self):
        st = h.Store({}); bad = {"id": "P", "expected_return": ["a"], "dispatch_task_id": 264, "task_id": "T1T4"}
        o = project(bad, "a" * 64, st, self.state, h.NOW, self.table); self.assertEqual(o["harness_state"], "REJECTED_PATH")
        o2, _ = self.run1("T1T4", 264, "T1T4", state=self.state); self.assertEqual(o2["dispatch_state"], "LINKED")
    def test_09_stale_absent_return_needs_you_no_write(self):
        pkt, ps = packet("T1T4", 264, "T1T4"); pkt["stale_after_utc"] = "2026-12-16T00:00:00Z"
        o = project(pkt, ps, h.Store({}), self.state, h.NOW, self.table)
        self.assertEqual((o["harness_state"], o["dispatch_state"], o["needs_you"], len(self.table.writes)), ("WAITING", "NO_WRITE", True, 0))
    def test_10_stale_header_binding_fails_safe(self):
        st = h.mk("T1T4")[1]; st.files[h.FIX["T1T4"]["slot"]] = h.FIX["T1T4"]["data"].replace(b"fad3a59a", b"00000000")
        o, _ = self.run1("T1T4", 264, "T1T4", store=st)
        self.assertEqual((o["harness_state"], o["dispatch_state"], len(self.table.writes)), ("RETURN_MISMATCH", "NO_WRITE", 0))
    def test_11_successor_reuse_of_slot_fails_safe(self):
        st = h.Store({h.FIX["V20"]["slot"]: h.FIX["V20"]["data"]})
        pkt = {"id": "PKT-20261215-D009-TASK275-V21R2-SIGNING-ASSURANCE-001", "expected_return": h.FIX["V20"]["slot"], "dispatch_task_id": 276, "task_id": "TASK275-V20"}
        o = project(pkt, "b" * 64, st, self.state, h.NOW, self.table)
        self.assertEqual((o["dispatch_state"], len(self.table.writes)), ("NO_WRITE", 0))
    def test_12_conflicting_second_return_not_overwritten(self):
        self.run1("T1T4", 264, "T1T4")
        pkt, ps = packet("T2T3", 264, "T1T4")                          # a different valid return claims the same record
        o = project(pkt, ps, h.mk("T2T3")[1], self.state, h.NOW, self.table)
        self.assertEqual((o["dispatch_state"], o["needs_you"], len(self.table.writes)), ("CONFLICTING_RETURN", True, 1))
        self.assertIn(h.FIX["T1T4"]["rsha"], self.table.get(264)["x_return_ref"])
    def test_13_missing_dispatch_task_id_unlinked(self):
        pkt, ps = packet("T1T4", 264, "T1T4"); del pkt["dispatch_task_id"]
        o = project(pkt, ps, h.mk("T1T4")[1], self.state, h.NOW, self.table)
        self.assertEqual((o["dispatch_state"], o["needs_you"], len(self.table.writes)), ("UNLINKED_NO_DISPATCH_TASK_ID", True, 0))
    def test_14_wrong_record_id_276_vs_275(self):
        o, _ = self.run1("T1T4", 276, "T1T4")                          # id exists, but x_task_id differs
        self.assertEqual((o["dispatch_state"], len(self.table.writes)), ("LINK_CONFLICT_TASK_ID", 0))
    def test_15_unknown_record(self):
        o, _ = self.run1("T1T4", 9999, "T1T4"); self.assertEqual(o["dispatch_state"], "UNLINKED_NO_SUCH_RECORD")
    def test_16_closed_record_not_reopened(self):
        t = DispatchTable([row(264, "T1T4", status="complete")]); o, _ = self.run1("T1T4", 264, "T1T4", table=t)
        self.assertEqual((o["dispatch_state"], len(t.writes)), ("STATUS_NOT_OPEN_NO_WRITE", 0))
    def test_17_replay_three_real_returns(self):
        t = DispatchTable([row(264, "T1T4"), row(265, "T2T3"), row(276, "TASK275-V20")]); s = h.new_state()
        outs = [project(*packet(k, i, k if k != "V20" else "TASK275-V20"), h.mk(k)[1], s, h.NOW, t) for k, i in (("T1T4", 264), ("T2T3", 265), ("V20", 276))]
        self.assertEqual([o["dispatch_state"] for o in outs], ["LINKED"] * 3)
        self.assertTrue(all(t.get(i)["x_return_ref"] and t.get(i)["x_dispatch_status"] == "review" for i in (264, 265, 276)))
    def test_18_only_three_fields_written_task_id_read_only(self):
        self.run1("T1T4", 264, "T1T4"); self.assertEqual(set(self.table.writes[0][1]), {"x_return_ref", "x_dispatch_status", "x_returned_at"})
    def test_19_cas_race_stale_snapshot_loses(self):
        pkt, ps = packet("T1T4", 264, "T1T4"); stale = dict(self.table.get(264))
        self.table.rows[264]["x_return_ref"] = "other"; self.table.rows[264]["x_dispatch_status"] = "review"
        orig = self.table.get; self.table.get = lambda rid: dict(stale)       # worker B read before worker A wrote
        o = project(pkt, ps, h.mk("T1T4")[1], self.state, h.NOW, self.table); self.table.get = orig
        self.assertEqual((o["dispatch_state"], o["affected"], len(self.table.writes)), ("CAS_LOST_NO_WRITE", 0, 0))
        self.assertEqual(self.table.get(264)["x_return_ref"], "other")

if __name__ == "__main__": unittest.main(verbosity=1)
