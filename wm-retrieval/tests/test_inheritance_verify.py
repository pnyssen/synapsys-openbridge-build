import hashlib, json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from wm_retrieval.inheritance_verify import verify
DATA = os.path.join(os.path.dirname(HERE), "data")
patch = json.load(open(os.path.join(DATA, "CATALOGUE_INHERITANCE_PATCH_CANDIDATE_20261219_v2.json"), encoding="utf-8"))
gate = json.load(open(os.path.join(DATA, "EXECUTION_GATE_PATCH_CANDIDATE_20261219_v1.json"), encoding="utf-8"))
snap = json.load(open(os.path.join(DATA, "catalogue_snapshot_20261219.json"), encoding="utf-8"))
CL = [{"marker": patch["clause_marker"], "clause_text": patch["clause_text"], "clause_sha256": hashlib.sha256((patch["clause_text"].strip() + "\n").encode()).hexdigest()},
      {"marker": gate["clause_marker"], "clause_text": gate["clause_text"], "clause_sha256": gate["clause_sha256"]}]
OLD = b"overlay v1.2 body without clauses\n"
def good():
    new = (OLD.decode() + "\n" + CL[0]["clause_text"] + "\n\n" + CL[1]["clause_text"] + "\n").encode()
    rows = [{"code": r["code"], "status": r["status"]} for r in snap["rows"]]
    return {"carrier": {"id": 99, "x_file_path": "p", "x_sha256": hashlib.sha256(new).hexdigest(), "x_version": "v1.3", "x_supersession_of": 70},
            "carrier_bytes": new, "superseded": {"id": 70, "x_file_path": "q", "x_sha256": hashlib.sha256(OLD).hexdigest()},
            "live_rows": rows, "linked_codes": [r["code"] for r in rows], "row_texts": {r["code"]: "no clause here" for r in rows}}
class T(unittest.TestCase):
    def test_post_apply_state_passes(self): self.assertEqual(verify(good(), CL), [])
    def test_live_state_today_fails(self):  # carrier = overlay 70 as read 2026-12-19: no clause, 29 of 34 rows linked
        ev = good(); ev["carrier_bytes"] = OLD; ev["carrier"] = {"id": 70, "x_sha256": hashlib.sha256(OLD).hexdigest(), "x_supersession_of": False}
        ev["superseded"] = None; linked = {"SC-01"}; ev["linked_codes"] = [r["code"] for r in ev["live_rows"] if r["code"] in linked]
        p = verify(ev, CL); self.assertTrue(any("appears 0 times" in x for x in p)); self.assertTrue(any("not linked" in x for x in p)); self.assertTrue(any("NO_SUPERSEDED" in x for x in p))
    def test_missing_link_fails(self):
        ev = good(); ev["linked_codes"] = [c for c in ev["linked_codes"] if c != "SC-12"]
        self.assertEqual([x for x in verify(ev, CL)], ["SC-12: live Service not linked to the carrier"])
    def test_deprecated_row_exempt(self):
        ev = good(); dep = [r["code"] for r in ev["live_rows"] if r["status"] == "deprecated"]; self.assertTrue(dep)
        ev["linked_codes"] = [c for c in ev["linked_codes"] if c not in dep]; self.assertEqual(verify(ev, CL), [])
    def test_duplicate_marker_fails(self):
        ev = good(); b = ev["carrier_bytes"] + (CL[0]["clause_text"] + "\n").encode(); ev["carrier_bytes"] = b; ev["carrier"]["x_sha256"] = hashlib.sha256(b).hexdigest()
        self.assertTrue(any("appears 2 times" in x for x in verify(ev, CL)))
    def test_altered_clause_text_fails(self):
        ev = good(); b = ev["carrier_bytes"].replace(b"retries transient failures", b"may retry"); ev["carrier_bytes"] = b; ev["carrier"]["x_sha256"] = hashlib.sha256(b).hexdigest()
        self.assertTrue(any("differs from the ratified clause text" in x for x in verify(ev, CL)))
    def test_file_not_matching_record_sha_fails(self):
        ev = good(); ev["carrier"]["x_sha256"] = "0" * 64
        self.assertTrue(any("CARRIER_SHA_MISMATCH" in x for x in verify(ev, CL)))
    def test_clause_copied_into_service_row_fails(self):
        ev = good(); ev["row_texts"]["SC-09"] = "x " + CL[0]["marker"] + " y"
        self.assertTrue(any("copied into Service rows ['SC-09']" in x for x in verify(ev, CL)))
    def test_overwritten_in_place_fails(self):
        ev = good(); ev["superseded"]["x_sha256"] = ev["carrier"]["x_sha256"]
        self.assertTrue(any("no new version" in x for x in verify(ev, CL)))
    def test_supersession_not_named_fails(self):
        ev = good(); ev["carrier"]["x_supersession_of"] = False
        self.assertTrue(any("x_supersession_of" in x for x in verify(ev, CL)))
    def test_pinned_sha_mismatch_fails(self):
        cl = [dict(CL[0], clause_sha256="0" * 64), CL[1]]; self.assertTrue(any("does not match its pinned sha256" in x for x in verify(good(), cl)))
    def test_missing_inputs_fail_closed(self):
        self.assertEqual(verify({}, CL), ["NO_CARRIER_RECORD"]); ev = good(); ev["carrier_bytes"] = None
        self.assertTrue(verify(ev, CL)[0].startswith("NO_CARRIER_BYTES")); ev = good(); ev["live_rows"] = []; self.assertIn("NO_LIVE_ROWS", verify(ev, CL))
if __name__ == "__main__": unittest.main()
