import threading, unittest
from admission import *

T0 = 1_000_000.0
def led(conc=1, signed=True, scope=("haiku", "sonnet")):
    return Ledger(Window(start=T0 if signed else None, scope=scope), concurrency=conc)

class T(unittest.TestCase):
    def a(self, l, rid="r1", wo="WO1", cls="haiku", usd=1.0, now=T0 + 10, who="worker"):
        return admit(l, rid, wo, cls, usd, now, who)
    def test01_unsigned_refused(self): self.assertEqual(self.a(led(signed=False)), (False, "NO_SIGNED_WINDOW"))
    def test02_admit_ok(self): self.assertEqual(self.a(led()), (True, "ADMITTED"))
    def test03_expired_7d(self): self.assertEqual(self.a(led(), now=T0 + 7*86400)[1], "WINDOW_EXPIRED")
    def test04_last_second_ok(self): self.assertTrue(self.a(led(), now=T0 + 7*86400 - 1)[0])
    def test05_before_start(self): self.assertEqual(self.a(led(), now=T0 - 1)[1], "WINDOW_EXPIRED")
    def test06_self_assign(self): self.assertEqual(self.a(led(), who="haiku")[1], "SELF_ASSIGN_REFUSED")
    def test07_opus_out_of_first_trial(self): self.assertEqual(self.a(led(), cls="opus")[1], "CLASS_OUT_OF_SCOPE")
    def test08_opus_ok_when_scoped(self): self.assertTrue(self.a(led(scope=ORDER), cls="opus")[0])
    def test09_unknown_class(self): self.assertEqual(self.a(led(), cls="gpt")[1], "CLASS_OUT_OF_SCOPE")
    def test10_cap_exact_ok(self): self.assertTrue(self.a(led(), usd=5.0)[0])
    def test11_cap_over(self): self.assertEqual(self.a(led(), usd=5.01)[1], "CAP_EXCEEDED")
    def test12_cap_counts_held_and_spent(self):
        l = led(conc=3)
        self.assertTrue(self.a(l, "a", "W1", usd=2.0)[0]); settle(l, "a", 1.5)
        self.assertTrue(self.a(l, "b", "W2", usd=2.0)[0])
        self.assertEqual(l.headroom(), 1.5)
        self.assertEqual(self.a(l, "c", "W3", usd=1.6)[1], "CAP_EXCEEDED")
        self.assertTrue(self.a(l, "c", "W3", usd=1.5)[0])
    def test13_concurrency_default_zero(self): self.assertEqual(self.a(led(conc=0))[1], "CONCURRENCY_LIMIT")
    def test14_concurrency_one(self):
        l = led(); self.a(l)
        self.assertEqual(self.a(l, "r2", "WO2")[1], "CONCURRENCY_LIMIT")
    def test15_slot_frees_on_settle(self):
        l = led(); self.a(l); settle(l, "r1", 0.2)
        self.assertTrue(self.a(l, "r2", "WO2")[0])
    def test16_slot_frees_on_release_no_spend(self):
        l = led(); self.a(l); self.assertTrue(release(l, "r1"))
        self.assertEqual(l.spent(), 0); self.assertEqual(l.headroom(), 5.0)
    def test17_same_wo_not_double_allocated(self):
        l = led(conc=2); self.a(l)
        self.assertEqual(self.a(l, "r2", "WO1")[1], "WORK_OBJECT_ALREADY_ADMITTED")
    def test18_duplicate_run_id(self):
        l = led(conc=2); self.a(l)
        self.assertEqual(self.a(l, "r1", "WO2")[1], "DUPLICATE_RUN_ID")
    def test19_duplicate_after_settle(self):
        l = led(conc=2); self.a(l); settle(l, "r1", 0.1)
        self.assertEqual(self.a(l, "r1", "WO2")[1], "DUPLICATE_RUN_ID")
    def test20_settle_unknown(self): self.assertEqual(settle(led(), "zz", 1)[1], "UNKNOWN_RESERVATION")
    def test21_bad_estimate(self):
        for e in (0, -1): self.assertEqual(self.a(led(), usd=e)[1], "BAD_ESTIMATE")
    def test22_order_haiku_sonnet_opus(self):
        self.assertEqual(next_class(set()), "haiku")
        self.assertEqual(next_class({"haiku"}), "sonnet")
        self.assertIsNone(next_class({"haiku", "sonnet"}))
        self.assertEqual(next_class({"haiku", "sonnet"}, ORDER), "opus")
    def test23_race_atomic_no_overspend(self):
        l = led(conc=50); res = []
        def go(i): res.append(admit(l, f"r{i}", f"W{i}", "haiku", 1.0, T0 + 1, "worker")[0])
        ts = [threading.Thread(target=go, args=(i,)) for i in range(40)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(res), 5); self.assertLessEqual(l.held(), 5.0)
    def test24_race_same_wo_single_winner(self):
        l = led(conc=50); res = []
        def go(i): res.append(admit(l, f"r{i}", "WO1", "haiku", 0.1, T0 + 1, "worker")[0])
        ts = [threading.Thread(target=go, args=(i,)) for i in range(30)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(res), 1)
    def test25_admit_and_settle_take_the_lock(self):
        class Probe:
            n = 0
            def __enter__(self): Probe.n += 1
            def __exit__(self, *a): return False
        l = led(); l._lock = Probe()
        self.a(l); settle(l, "r1", 0.1); release(l, "r1")
        self.assertEqual(Probe.n, 3)

if __name__ == "__main__": unittest.main()
