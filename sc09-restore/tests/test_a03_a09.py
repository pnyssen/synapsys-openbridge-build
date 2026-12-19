"""D009 acceptance conditions A03-A09 mapped to executable checks (our own run, not independent evidence)."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gate_route_classifier import classify, summarize
from promotion_gate import decide, Ledger, Effect, sha
HERE = os.path.dirname(__file__)
PATCH = json.load(open(os.path.join(HERE, "..", "n8n", "ADDITIVE_PATCH.json"))) if os.path.exists(os.path.join(HERE, "..", "n8n", "ADDITIVE_PATCH.json")) else None
MP = "handoff/d009/HO-0123456789abcdef"; MS = "a" * 64
def body(): return ("packet: %s/MANIFEST.json sha256 %s\nverdict\n" % (MP, MS)).encode()
def pkt(d, **kw):
    p = {"id": "PKT-A", "manifest_path": MP + "/MANIFEST.json", "manifest_sha256": MS, "expected_return": "MESH_QUEUE/RETURNS/A.md", "alternates": [], "bytes": len(d), "sha256": sha(d), "context": "CTX-A"}; p.update(kw); return p

class A03(unittest.TestCase):   # observation cannot independently cause protected effects
    def test_sensor_is_get_only_and_terminal(self):
        self.assertIsNotNone(PATCH); nodes = PATCH["nodes"]
        for n in nodes:
            if "httpRequest" in n["type"]: self.assertEqual(n["parameters"].get("method", "GET"), "GET", n["name"])
            self.assertNotRegex(json.dumps(n["parameters"]).lower(), r'"(post|put|patch|delete)"')
        added = {n["name"] for n in nodes}
        for src, outs in PATCH["connections"].items():
            if src in added: self.assertTrue(all(t["node"] in added for g in outs["main"] for t in g), src)   # nothing outside the six consumes the sensor
        self.assertFalse(PATCH["connections"].get("Classify INBOX Route State", {}).get("main", [[]])[0] if "Classify INBOX Route State" in PATCH["connections"] else [])
    def test_no_class_implies_acceptance(self):
        for g in ("EXECUTOR: worker", "EXECUTOR: d009", "x", "EXECUTOR: zz"):
            self.assertNotIn("ACCEPT", classify({"id": "x", "goal": g})["class"])

class A04(unittest.TestCase):   # ambiguous or incomplete route evidence cannot yield a routed/actionable class
    def test_unknown_executor_ambiguous(self): self.assertEqual(classify({"id": "x", "goal": "EXECUTOR: d009x"})["class"], "AMBIGUOUS")
    def test_executor_target_conflict(self): self.assertEqual(classify({"id": "x", "goal": "EXECUTOR: d009", "target_lane": "D007 seat"})["class"], "AMBIGUOUS")
    def test_worker_prefix_with_owner_target_not_actionable(self): self.assertEqual(classify({"id": "x", "goal": "EXECUTOR: worker", "target_lane": "D007"})["class"], "AMBIGUOUS")
    def test_second_prefix_ignored(self): self.assertEqual(classify({"id": "x", "goal": "note\nEXECUTOR: worker"})["class"], "UNADDRESSED")
    def test_unreadable_never_routed(self): self.assertEqual(classify({"id": "x", "_unreadable": True, "goal": "EXECUTOR: worker"})["class"], "UNREADABLE")
    def test_summary_counts_ambiguous_apart(self):
        s = summarize([{"id": "a", "goal": "EXECUTOR: zz"}, {"id": "b", "goal": "EXECUTOR: d009"}]); self.assertEqual((s["ambiguous"], s["route_waiting"], s["worker_actionable"]), (1, 1, 0))

class A07A08(unittest.TestCase):   # unverified returns never FULL; evidence not attributable across packets
    def setUp(self): self.l = Ledger(tempfile.mkdtemp()); self.e = Effect(); self.run = {"entitled_contexts": ["CTX-A"]}
    def test_same_return_bytes_cannot_serve_other_packet(self):
        d = body(); a = decide(pkt(d), {"MESH_QUEUE/RETURNS/A.md": d}, self.l, self.run, self.e); self.assertEqual(a["decision"], "PROMOTE")
        other = pkt(d, id="PKT-B", manifest_sha256="b" * 64, expected_return="MESH_QUEUE/RETURNS/B.md")
        b = decide(other, {"MESH_QUEUE/RETURNS/B.md": d}, self.l, {"entitled_contexts": ["CTX-A"]}, self.e); self.assertEqual(b["reason"], "BINDING_MISMATCH"); self.assertEqual(len(self.e.applied), 1)
    def test_return_at_other_packets_path_ignored(self):
        d = body(); r = decide(pkt(d), {"MESH_QUEUE/RETURNS/B.md": d}, self.l, self.run, self.e); self.assertEqual(r["reason"], "NO_RETURN_AT_NAMED_PATH"); self.assertEqual(self.e.applied, [])
    def test_unavailable_read_is_not_promotion(self):
        r = decide(pkt(body()), {"MESH_QUEUE/RETURNS/A.md": None}, self.l, self.run, self.e); self.assertEqual(r["decision"], "NO_PROMOTE")

if __name__ == "__main__": unittest.main()
