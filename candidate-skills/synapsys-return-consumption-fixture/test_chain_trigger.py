"""Return consumption releases the next eligible work, durably. Offline; SQLite; real process kills. Run: python3 -I test_chain_trigger.py"""
import os, sys, tempfile, unittest, warnings, subprocess
warnings.simplefilter("ignore", ResourceWarning)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from durable_store import init, SqliteDispatchTable
from chain_eligibility import next_eligible
import test_durable_recovery as td

CHAIN = [(264, "T1T4"), (265, "T2T3"), (266, "T3T5")]
ROWS = [{"id": r, "x_task_id": t, "x_dispatch_status": "routed"} for r, t in CHAIN]

class C(unittest.TestCase):
    def setUp(self): self.d = tempfile.TemporaryDirectory(); self.db = os.path.join(self.d.name, "c.sqlite"); init(self.db, ROWS)
    def tearDown(self): self.d.cleanup()
    def nxt(self): return next_eligible(SqliteDispatchTable(self.db), CHAIN)
    def test_c01_only_first_link_eligible_before_any_return(self): self.assertEqual(self.nxt(), 264)
    def test_c02_return_consumed_releases_exactly_the_next_link(self):
        td.run(self.db); self.assertEqual(self.nxt(), 265)
    def test_c03_worker_death_after_link_still_releases_next_and_no_duplicate(self):
        td.run(self.db, kill="after_dispatch_commit"); self.assertEqual(self.nxt(), 265)       # record is the source of truth, not Worker state
        td.run(self.db); self.assertEqual((self.nxt(), len(SqliteDispatchTable(self.db).writes)), (265, 1))
    def test_c04_worker_death_before_link_does_not_release_and_recovers(self):
        td.run(self.db, kill="mid_txn"); self.assertEqual(self.nxt(), 264); td.run(self.db); self.assertEqual(self.nxt(), 265)
    def test_c06_three_links_complete_in_order_two_cycles(self):
        order = []
        for k, rid, tid in (("T1T4", 264, "T1T4"), ("T2T3", 265, "T2T3")):
            order.append(self.nxt()); td.run(self.db, k=k, rid=rid, tid=tid)
        self.assertEqual((order, self.nxt()), ([264, 265], 266))
    def test_c07_wrong_record_never_guessed(self):
        self.assertIsNone(next_eligible(SqliteDispatchTable(self.db), [(264, "WRONG")] + CHAIN[1:]))

if __name__ == "__main__": unittest.main(verbosity=1)
