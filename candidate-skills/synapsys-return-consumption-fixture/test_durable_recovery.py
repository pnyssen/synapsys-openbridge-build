"""Persistent-storage recovery tests: real SQLite files, real separate OS processes, real process kills.
Run: python3 -I test_durable_recovery.py"""
import json, os, subprocess, sys, tempfile, unittest, warnings
warnings.simplefilter("ignore", ResourceWarning)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from dispatch_projection import h
from durable_store import init, SqliteDispatchTable, DurableConsumed

ROWS = [{"id": 264, "x_task_id": "T1T4", "x_dispatch_status": "routed"}, {"id": 265, "x_task_id": "T2T3", "x_dispatch_status": "routed"}]
KEY = lambda k: (h.FIX[k]["pid"], h.FIX[k]["psha"], h.FIX[k]["slot"])
REF = lambda k: "%s sha256 %s" % (h.FIX[k]["slot"], h.FIX[k]["rsha"])

def spawn(db, k="T1T4", rid=264, tid="T1T4", kill=None):
    env = dict(os.environ); env.pop("SS_KILL_AT", None)
    if kill: env["SS_KILL_AT"] = kill
    return subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "durable_worker.py"), db, k, str(rid), tid], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
def run(db, **kw):
    p = spawn(db, **kw); out, err = p.communicate(timeout=60)
    return p.returncode, (json.loads(out) if out.strip() else None), err

class D(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.db = os.path.join(self.dir.name, "d.sqlite"); init(self.db, ROWS)
    def tearDown(self): self.dir.cleanup()
    def row(self, rid=264): return SqliteDispatchTable(self.db).get(rid)
    def writes(self): return SqliteDispatchTable(self.db).writes
    def consumed(self): return DurableConsumed(self.db).durable()
    def assertConverged(self, k="T1T4", rid=264, nwrites=1):
        r = self.row(rid); self.assertEqual((r["x_return_ref"], r["x_dispatch_status"]), (REF(k), "review"))
        self.assertEqual(len(self.writes()), nwrites); self.assertIn(json.dumps(list(KEY(k))), self.consumed())

    def test_d01_clean_run_persists_and_second_process_does_nothing(self):
        rc, o, _ = run(self.db); self.assertEqual((rc, o["dispatch_state"]), (0, "LINKED")); self.assertConverged()
        rc, o, _ = run(self.db); self.assertEqual((rc, o["harness_state"], o["dispatch_state"]), (0, "SKIPPED_CONSUMED", "NO_WRITE")); self.assertConverged()
    def test_d02_kill_mid_transaction_rolls_back_then_recovers(self):
        rc, o, _ = run(self.db, kill="mid_txn"); self.assertEqual((rc, o), (137, None))
        self.assertEqual((self.row()["x_return_ref"], self.row()["x_dispatch_status"], self.writes(), self.consumed()), (False, "routed", [], set()))
        rc, o, _ = run(self.db); self.assertEqual(o["dispatch_state"], "LINKED"); self.assertConverged()
    def test_d03_kill_after_dispatch_commit_before_consumption_converges(self):
        """The readback-to-durable-consumption window, first half: record linked, consumption never written."""
        rc, _, _ = run(self.db, kill="after_dispatch_commit"); self.assertEqual(rc, 137)
        self.assertEqual((self.row()["x_dispatch_status"], len(self.writes()), self.consumed()), ("review", 1, set()))
        rc, o, _ = run(self.db); self.assertEqual(o["dispatch_state"], "ALREADY_LINKED_NOOP"); self.assertConverged()   # no second write
    def test_d04_kill_between_readback_and_consumption_commit_converges(self):
        rc, _, _ = run(self.db, kill="before_consumption_commit"); self.assertEqual(rc, 137)
        self.assertEqual((len(self.writes()), self.consumed()), (1, set()))
        rc, o, _ = run(self.db); self.assertEqual(o["dispatch_state"], "ALREADY_LINKED_NOOP"); self.assertConverged()
    def test_d05_kill_after_consumption_commit_interrupted_acknowledgement(self):
        rc, _, _ = run(self.db, kill="after_consumption_commit"); self.assertEqual(rc, 137); self.assertConverged()
        rc, o, _ = run(self.db); self.assertEqual(o["harness_state"], "SKIPPED_CONSUMED"); self.assertConverged()
    def test_d06_every_kill_point_then_restart_converges_with_one_write(self):
        for kp in ("mid_txn", "after_dispatch_commit", "before_consumption_commit", "after_consumption_commit"):
            with self.subTest(kp):
                d = tempfile.TemporaryDirectory(); db = os.path.join(d.name, "x.sqlite"); init(db, ROWS)
                run(db, kill=kp); run(db); run(db)
                self.assertEqual(len(SqliteDispatchTable(db).writes), 1); self.assertEqual(SqliteDispatchTable(db).get(264)["x_return_ref"], REF("T1T4"))
                self.assertEqual(len(DurableConsumed(db).durable()), 1); d.cleanup()
    def test_d07_concurrent_duplicate_delivery_one_write(self):
        ps = [spawn(self.db) for _ in range(8)]; outs = [json.loads(p.communicate(timeout=60)[0]) for p in ps]
        self.assertTrue(all(p.returncode == 0 for p in ps)); self.assertConverged()
        self.assertEqual(sorted(o["dispatch_state"] for o in outs).count("LINKED"), 1)
        self.assertTrue(all(o["dispatch_state"] in ("LINKED", "ALREADY_LINKED_NOOP", "CAS_LOST_NO_WRITE", "NO_WRITE") for o in outs))
    def test_d08_concurrent_different_returns_same_record_never_overwritten(self):
        ps = [spawn(self.db, k="T1T4", rid=264, tid="T1T4"), spawn(self.db, k="T2T3", rid=264, tid="T1T4")] * 3
        outs = [json.loads(p.communicate(timeout=60)[0]) for p in ps]
        r = self.row(); self.assertEqual(len(self.writes()), 1); winner = "T1T4" if r["x_return_ref"] == REF("T1T4") else "T2T3"
        self.assertEqual(r["x_return_ref"], REF(winner))
        loser = "T2T3" if winner == "T1T4" else "T1T4"
        self.assertNotIn(json.dumps(list(KEY(loser))), self.consumed())                            # loser stays recoverable, never silently consumed
        self.assertIn(json.dumps(list(KEY(winner))), self.consumed())
    def test_d09_loser_is_not_stranded_consumed(self):
        run(self.db, k="T2T3", rid=264, tid="T1T4"); rc, o, _ = run(self.db)                    # T2T3 holds the record; T1T4 loses
        self.assertEqual(o["dispatch_state"], "CONFLICTING_RETURN"); self.assertNotIn(json.dumps(list(KEY("T1T4"))), self.consumed())
        self.assertEqual(self.row()["x_return_ref"], REF("T2T3"))
    def test_d10_lost_cas_across_processes_leaves_return_unconsumed_until_linked(self):
        t = SqliteDispatchTable(self.db); n = t.update_if(264, {"x_return_ref": False, "x_dispatch_status": "routed"}, {"x_return_ref": "other", "x_dispatch_status": "review", "x_returned_at": "x"})
        self.assertEqual(n, 1); n2 = t.update_if(264, {"x_return_ref": False, "x_dispatch_status": "routed"}, {"x_return_ref": "late"})
        self.assertEqual((n2, self.row()["x_return_ref"], len(self.writes())), (0, "other", 1))
    def test_d11_independent_records_progress_when_one_worker_dies(self):
        run(self.db, kill="after_dispatch_commit"); rc, o, _ = run(self.db, k="T2T3", rid=265, tid="T2T3")
        self.assertEqual(o["dispatch_state"], "LINKED"); run(self.db)
        self.assertEqual(len(self.writes()), 2)
    def test_d12_wal_database_survives_reopen_and_integrity_check(self):
        run(self.db); c = SqliteDispatchTable(self.db).c
        self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")

if __name__ == "__main__": unittest.main(verbosity=1)
