"""Reproduces the ORIGINAL failure (consumed although the dispatch record was never updated) against the uncorrected
b17df899 projection, on persistent storage, and shows the corrected projection converges on the same fault.
Run: python3 -I test_original_failure_repro.py"""
import os, sys, tempfile, unittest, warnings, json
warnings.simplefilter("ignore", ResourceWarning)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import original_b17df899_dispatch_projection as old
import dispatch_projection as new
from dispatch_projection import h
from durable_store import init, SqliteDispatchTable, DurableConsumed

class NaiveDurable(DurableConsumed):
    """Worker state that persists at add(): the shape of the original STEP 1h consumption write."""
    def add(self, key): self.commit(key)

class Boom(SqliteDispatchTable):
    def update_if(self, *a, **k): raise ConnectionError("write failed")

class Repro(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.db = os.path.join(self.d.name, "o.sqlite")
        init(self.db, [{"id": 264, "x_task_id": "T1T4", "x_dispatch_status": "routed"}])
        f = h.FIX["T1T4"]; self.pkt = ({"id": f["pid"], "expected_return": f["slot"], "dispatch_task_id": 264, "task_id": "T1T4"}, f["psha"])
    def tearDown(self): self.d.cleanup()
    def cycle(self, mod, consumed_cls, table_cls):
        s = h.new_state(); s["consumed"] = consumed_cls(self.db)
        try: return mod.project(self.pkt[0], self.pkt[1], h.mk("T1T4")[1], s, h.NOW, table_cls(self.db))
        except Exception: return {"dispatch_state": "CRASHED"}
    def test_original_strands_the_return_across_restart(self):
        self.assertEqual(self.cycle(old, NaiveDurable, Boom)["dispatch_state"], "CRASHED")      # write fails after consumption persisted
        o = self.cycle(old, NaiveDurable, SqliteDispatchTable)                                      # restart, healthy table
        self.assertEqual(o["harness_state"], "SKIPPED_CONSUMED")                                    # skipped forever
        self.assertEqual(SqliteDispatchTable(self.db).get(264)["x_return_ref"], False)              # record never linked: THE DEFECT
    def test_corrected_converges_on_the_same_fault(self):
        self.assertEqual(self.cycle(new, DurableConsumed, Boom)["dispatch_state"], "WRITE_FAILED_RETRY")
        o = self.cycle(new, DurableConsumed, SqliteDispatchTable)
        self.assertEqual(o["dispatch_state"], "LINKED"); self.assertEqual(len(SqliteDispatchTable(self.db).writes), 1)

if __name__ == "__main__": unittest.main(verbosity=1)
