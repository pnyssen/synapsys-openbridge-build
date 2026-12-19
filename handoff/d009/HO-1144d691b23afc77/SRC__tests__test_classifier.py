import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gate_route_classifier import classify, summarize

FX = os.path.join(os.path.dirname(__file__), "..", "fixtures")

class T(unittest.TestCase):
    def test_real_five_packets(self):
        pk = [json.load(open(os.path.join(FX, f))) for f in sorted(os.listdir(FX)) if f.startswith("PKT-")]
        self.assertEqual(len(pk), 5)
        s = summarize(pk)
        self.assertEqual(s["worker_actionable"], 0)      # matches observed gate: worker_actionable null
        self.assertEqual(s["route_waiting"], 5)
        by = {r["id"]: r for r in s["rows"]}
        self.assertEqual(by["PKT-20261219-D009-PW399-CHALLENGE-001"]["class"], "ROUTE_WAITING")
        self.assertEqual(by["PKT-20261219-D007-PW399-RELEASE-INQUIRY-001"]["class"], "ROUTE_WAITING_UNMARKED")
    def test_worker_prefix(self):
        self.assertEqual(classify({"id": "x", "goal": "EXECUTOR: worker do"})["class"], "WORKER_ACTIONABLE")
    def test_unaddressed(self):
        self.assertEqual(classify({"id": "x", "goal": "do a thing"})["class"], "UNADDRESSED")
    def test_prefix_must_be_at_start(self):
        self.assertEqual(classify({"id": "x", "goal": "see EXECUTOR: worker"})["class"], "UNADDRESSED")
    def test_unknown_executor_not_worker(self):
        self.assertEqual(classify({"id": "x", "goal": "EXECUTOR: zzz"})["class"], "ROUTE_WAITING")
if __name__ == "__main__":
    unittest.main()
