import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from goal_persistence.adapter import build_state  # noqa: E402
from goal_persistence.canon import sha256_obj  # noqa: E402
from goal_persistence.checker import check  # noqa: E402

NOW = "2026-12-19T06:00:00Z"


def wo(code="WO-A", status="active", ctx="CTX-SS", auth="AUTH", exp=False):
    return {"x_work_object_code": code, "x_status": status, "x_authority_state": auth,
            "x_expected_return_ref": exp, "x_context_id": [1, ctx] if ctx else False}


def classify(src):
    st, rep = build_state(src, NOW)
    c = check(st, NOW)
    return {g["goal"]: g for g in c["goals"]}, st, rep, c


H = {"id": "HO-1", "owner": "d009", "work_object": "WO-A", "expected_return": "RETURNS/R.md",
     "manifest_sha256": "a" * 64, "due_at": "2026-12-19T08:00:00Z"}
TR = {"id": "t1", "work_object": "WO-A", "executor": "claude-worker", "next_run_at": "2026-12-19T06:05:00Z",
      "enabled": True, "verified": True}


class Adapter(unittest.TestCase):
    def test_expected_return_text_is_not_a_dependency(self):
        g, st, rep, _ = classify({"work_objects": [wo(exp="RETURN_X")]})
        self.assertEqual(g["WO-A"]["state"], "VIOLATION")
        self.assertEqual(st["dependencies"], [])
        self.assertIn("WO-A", rep["expected_return_without_dispatch"])

    def test_verified_handoff_is_external_dependency(self):
        g, st, rep, _ = classify({"work_objects": [wo()], "handoffs": [H]})
        self.assertEqual(g["WO-A"]["state"], "EXTERNAL_DEPENDENCY")
        self.assertEqual(st["dependencies"][0]["dispatch_receipt"],
                         {"path": "handoff/d009/HO-1/MANIFEST.json", "sha256": "a" * 64})

    def test_consumption_requires_matching_sha(self):
        late = dict(H, due_at="2026-12-19T05:00:00Z")
        present = {"RETURNS/R.md": {"sha256": "b" * 64}}
        qg = {"return_consumption": [{"expected_return": "RETURNS/R.md", "sha256": "c" * 64}]}
        _, st, *_ = classify({"work_objects": [wo()], "handoffs": [late], "returns_present": present, "queue_gate": qg})
        self.assertEqual(st["dependencies"][0]["status"], "landed")

    def test_handoff_overdue_then_landed_then_consumed(self):
        late = dict(H, due_at="2026-12-19T05:00:00Z")
        g, *_ = classify({"work_objects": [wo()], "handoffs": [late]})
        self.assertIn("MISSING_RETURN", [f["code"] for f in g["WO-A"]["findings"]])
        present = {"RETURNS/R.md": {"sha256": "b" * 64}}
        g, *_ = classify({"work_objects": [wo()], "handoffs": [late], "returns_present": present})
        self.assertIn("RETURN_LANDED_UNCONSUMED", [f["code"] for f in g["WO-A"]["findings"]])
        qg = {"return_consumption": [{"expected_return": "RETURNS/R.md", "sha256": "b" * 64}]}
        g, st, *_ = classify({"work_objects": [wo()], "handoffs": [late], "returns_present": present, "queue_gate": qg})
        self.assertEqual(st["dependencies"][0]["status"], "consumed")
        self.assertEqual(g["WO-A"]["state"], "VIOLATION")      # consumed return alone leaves no next action

    def test_trigger_binding(self):
        g, *_ = classify({"work_objects": [wo()], "triggers": [TR]})
        self.assertEqual(g["WO-A"]["state"], "SCHEDULED")
        for bad in (dict(TR, enabled=False), dict(TR, verified=False)):
            g, *_ = classify({"work_objects": [wo()], "triggers": [bad]})
            self.assertEqual(g["WO-A"]["state"], "VIOLATION")

    def test_trigger_for_unknown_work_object_not_mapped(self):
        _, st, *_ = classify({"work_objects": [wo()], "triggers": [dict(TR, work_object="WO-ZZZ")]})
        self.assertEqual(st["actions"], [])

    def test_lease_fresh_and_stale(self):
        L = {"action": "A1", "goal": "WO-A", "executor": "claude-code", "heartbeat_at": "2026-12-19T05:58:00Z"}
        g, *_ = classify({"work_objects": [wo()], "leases": [L]})
        self.assertEqual(g["WO-A"]["state"], "EXECUTING")
        g, *_ = classify({"work_objects": [wo()], "leases": [dict(L, heartbeat_at="2026-12-19T03:00:00Z")]})
        self.assertEqual(g["WO-A"]["state"], "VIOLATION")

    def test_complete_register_status_is_not_trusted_as_closure(self):
        g, st, rep, _ = classify({"work_objects": [wo(status="complete")]})
        self.assertEqual(g["WO-A"]["state"], "NOT_ACTIVE")
        self.assertEqual(rep["closure_unverified"], ["WO-A"])
        self.assertNotIn("closed", [x["status"] for x in st["goals"]])

    def test_missing_authority_is_flagged(self):
        g, *_ = classify({"work_objects": [wo(auth=False)], "triggers": [TR]})
        self.assertEqual(g["WO-A"]["findings"][0]["code"], "UNAUTHORISED_ADMISSION")

    def test_handoff_for_unknown_work_object_reported_not_mapped(self):
        _, st, rep, _ = classify({"work_objects": [wo()], "handoffs": [dict(H, work_object="WO-ZZZ")]})
        self.assertEqual(st["dependencies"], [])
        self.assertTrue(any("WO-ZZZ" in x or "HO-1" in x for x in rep["unknown"]))

    def test_unknowns_declared_when_sources_missing(self):
        _, _, rep, _ = classify({"work_objects": [wo()]})
        joined = " ".join(rep["unknown"])
        for w in ("trigger", "entitlements", "funding"):
            self.assertIn(w, joined)

    def test_pure_and_deterministic(self):
        src = {"work_objects": [wo()], "handoffs": [H], "triggers": [TR]}
        a = copy.deepcopy(src)
        s1, r1 = build_state(src, NOW)
        s2, r2 = build_state(copy.deepcopy(src), NOW)
        self.assertEqual(src, a)
        self.assertEqual(sha256_obj(s1), sha256_obj(s2))

    def test_waiting_packets_without_delivery_reported(self):
        qg = {"work_waiting": {"ids": ["PKT-1", "PKT-2"]}}
        _, _, rep, _ = classify({"work_objects": [wo()], "queue_gate": qg, "handoffs": [dict(H, packet_id="PKT-1")]})
        self.assertEqual(rep["waiting_packets_without_delivery"], ["PKT-2"])

    def test_saved_live_snapshot_classification(self):
        d = os.path.join(ROOT, "fixtures")
        wos = json.load(open(os.path.join(d, "live_work_objects_20261219.json")))["work_objects"]
        g, st, rep, c = classify({"work_objects": wos, "queue_gate": json.load(open(os.path.join(d, "live_queue_gate_20261219.json")))})
        self.assertEqual(c["summary"]["active_incomplete"], 41)
        self.assertEqual(c["summary"]["violations"], 41)
        self.assertEqual({f["code"] for x in g.values() for f in x["findings"]}, {"NO_NEXT_ACTION"})
        self.assertEqual(len(rep["waiting_packets_without_delivery"]), 5)


if __name__ == "__main__":
    unittest.main()
