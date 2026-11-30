"""The ALL61 reconciliation matrix v4 is reproducible from git (commit 0770a65) and keeps every 28 Nov row. Offline; needs git."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class Reconciliation(unittest.TestCase):
    def test_v4_regenerates_byte_identically_and_covers_all_61_rows(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "v4.json")
            subprocess.check_call([sys.executable, os.path.join(HERE, "build_reconciliation_v3.py"), out, "0770a65"], stdout=subprocess.DEVNULL)
            self.assertEqual(open(out, "rb").read(), open(os.path.join(HERE, "ALL61_RECONCILIATION_MATRIX_20261130_v4.json"), "rb").read())
        m = json.load(open(os.path.join(HERE, "ALL61_RECONCILIATION_MATRIX_20261130_v4.json")))
        self.assertEqual(len(m["rows"]), 61)
        self.assertEqual(m["summary"]["changes"]["REMOVED"], 0)
        self.assertEqual(m["summary"]["verb_rows_moved_to_architecture"], 9)
        for r in m["rows"]:
            if r.get("supersedes_keep"):
                self.assertIn("Steward 2026-11-30", r["supersedes_keep_authority"])


if __name__ == "__main__":
    unittest.main()
