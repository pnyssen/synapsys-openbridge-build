import json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from wm_retrieval import catalogue as C
SNAP = C.load(os.path.join(ROOT, "data", "catalogue_snapshot_20261219.json"))
PATCH = C.load(os.path.join(ROOT, "data", "CATALOGUE_INHERITANCE_PATCH_CANDIDATE_20261219_v2.json"))

class Snapshot(unittest.TestCase):
    def test_34_rows_and_191_runs(self):
        self.assertEqual(len(SNAP["rows"]), 34); self.assertEqual(len(C.parse_runs(SNAP["runs_encoded"])), 191)
    def test_run_tallies_match_odoo_reads(self):
        m = C.build_matrix(SNAP); self.assertEqual((m["run_ids_with_retry"], m["run_ids_with_fallback"]), (4, 3))
        self.assertEqual(sum(r["runs"] for r in m["rows"]), 191 - sum(1 for r in C.parse_runs(SNAP["runs_encoded"]) if r["svc"] == 26))
    def test_bad_token_rejected(self):
        with self.assertRaises(ValueError): C.parse_runs("2x1")
class Matrix(unittest.TestCase):
    def setUp(self): self.m = C.build_matrix(SNAP); self.s = C.summarise(self.m)
    def test_nothing_enforced_or_observed(self):
        self.assertEqual(self.s["enforced"], 0); self.assertEqual(self.s["observed_working"], 0)
    def test_counts_from_queries(self):
        self.assertEqual(self.s["live_rows"], 33)
        self.assertEqual(self.s["bounded_retry_two_failed_attempts"], 27)   # 28 minus deprecated DL-WOR-001
        self.assertEqual(self.s["search_miss_not_absence"], 3)
        self.assertEqual((self.s["parent_listing_before_absence"], self.s["root_relative_path"]), (0, 0))
    def test_deprecated_row_exempt_not_counted_as_gap(self):
        r = [x for x in self.m["rows"] if x["code"] == "DL-WOR-001"][0]
        self.assertEqual(r["enforced"], "EXEMPT_DEPRECATED")
    def test_unknown_use_is_unknown_not_assumed(self):
        sb = [x for x in self.m["rows"] if x["code"] == "SB-03"][0]; self.assertEqual(sb["uses_wm_retrieval"], "UNKNOWN")
    def test_zero_run_rows_listed(self):
        self.assertIn("SC-10", self.s["rows_with_zero_runs"]); self.assertIn("GV-TEC-002", self.s["rows_with_zero_runs"])
class Inheritance(unittest.TestCase):
    def test_every_live_row_inherits(self):
        self.assertEqual(C.conformance(SNAP, PATCH), [])
    def test_missing_attach_fails_closed(self):
        p = json.loads(json.dumps(PATCH)); p["inheritance"]["attach_carrier_to_rows"] = ["SC-06"]
        out = C.conformance(SNAP, p); self.assertTrue(any("GV-GOV-005" in x for x in out) and any("SC-12" in x for x in out))
    def test_clause_exists_once_not_copied(self):
        p = json.loads(json.dumps(PATCH)); p["additive_text"] = {"SC-09.x_provider_fallback_policy": p["clause_text"]}
        self.assertTrue(any("per-row copies" in x for x in C.conformance(SNAP, p)))
    def test_clause_must_contain_required_elements(self):
        p = json.loads(json.dumps(PATCH)); p["clause_text"] = p["clause_marker"] + " read it however"
        self.assertGreaterEqual(len(C.conformance(SNAP, p)), 3)
    def test_unknown_attach_row_rejected(self):
        p = json.loads(json.dumps(PATCH)); p["inheritance"]["attach_carrier_to_rows"].append("SC-99")
        self.assertTrue(any("SC-99" in x for x in C.conformance(SNAP, p)))
class Bypass(unittest.TestCase):
    def test_flags_direct_read_instruction_and_passes_sp_retrieve(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "start.md")
            with open(f, "w") as fh: fh.write("read via sp_read_bytes\nread via sp_retrieve (sp_read_bytes inside)\nplain\n")
            hits = C.bypass_scan([d]); self.assertEqual([h[1] for h in hits], [1])
    def test_approved_paths_not_scanned(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "wm_retrieval"))
            with open(os.path.join(d, "wm_retrieval", "x.py"), "w") as fh: fh.write("sp_read_bytes\n")
            self.assertEqual(C.bypass_scan([d]), [])
if __name__ == "__main__": unittest.main()
