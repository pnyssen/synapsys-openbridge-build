"""Screen purpose matrix v5 (Hub delta 20261201 Priority 1). Pins: the file is a fresh build; every SynapSys action menu has exactly one of the
six labels; no DUPLICATE remains; no records-type screen sits under Architecture and no design screen outside it; every menu of the original
28 Nov 61 that this module owns is still present by xmlid (L04, offline half: the live half needs the release lane's connector)."""
import json, os, subprocess, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_screen_purpose_v5 as B


class ScreenPurposeV5(unittest.TestCase):
    M = B.build()

    def test_file_is_a_fresh_build(self):
        self.assertEqual(subprocess.run([sys.executable, "-I", os.path.join(HERE, "build_screen_purpose_v5.py"), "--check"]).returncode, 0)

    def test_every_screen_has_one_valid_label(self):
        self.assertEqual(len(self.M["rows"]), len(B.LS.plan()))
        for r in self.M["rows"]:
            self.assertIn(r["label"], B.LABELS, r["xmlid"])
            self.assertTrue(r["evidence"] and r["corrective"], r["xmlid"])

    def test_no_duplicate_remains_and_judgements_name_real_menus(self):
        self.assertEqual(self.M["by_label"]["DUPLICATE"], 0)
        self.assertLessEqual(set(B.JUDGEMENT), {r["xmlid"].split(".", 1)[1] for r in self.M["rows"]})

    def test_no_two_menus_open_the_same_records(self):
        # Computed, not from the judgement table: two menus whose window actions share model, domain and context are a duplicate.
        menus, recs = B.LS._load()
        seen = {}
        for k, v in menus.items():
            a = v["action"]
            if not a or "." in a or recs.get(a, (None,))[0] != "ir.actions.act_window":
                continue
            f = recs[a][1]
            views = tuple(sorted(x[1].get("view_id", "") for x in recs.values() if x[0] == "ir.actions.act_window.view" and x[1].get("act_window_id") == a))
            key = (f.get("res_model"), (f.get("domain") or "[]").strip(), (f.get("context") or "{}").strip(), views or f.get("view_ids", ""))
            seen.setdefault(key, []).append(k)
        self.assertEqual({k: v for k, v in seen.items() if len(v) > 1}, {})

    def test_records_only_outside_architecture_and_design_only_inside(self):
        for r in self.M["rows"]:
            arch = r["path"].startswith("SynapSys > Architecture")
            if r["kind"] in ("records", "stage", "lens"):
                self.assertFalse(arch, r["path"])
            if r["kind"] in ("design", "stagedef"):
                self.assertTrue(arch, r["path"])

    def test_original_61_menus_this_module_owns_are_all_still_present(self):
        v4 = json.load(open(B.V4, encoding="utf-8"))
        menus, _r = B.LS._load()
        owned = [r["xmlid"] for r in v4["rows"] if r.get("change") != "NOT_IN_THIS_MODULE"]
        self.assertEqual(len(owned), 59)
        self.assertEqual([x for x in owned if x.split(".", 1)[1] not in menus], [])


if __name__ == "__main__":
    unittest.main()
