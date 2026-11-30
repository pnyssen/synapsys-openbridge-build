"""Offline checks of tools/live_screen_sweep.py: the plan covers every SynapSys menu that opens an action, each kind is the right size, and the
in-page check passes real rendered pages and fails the two failure shapes Phil reported (design over records; records on a design page).
The live run itself is the release lane's, on scratch; this only proves the script is sound before it is handed over."""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import live_screen_sweep as LS
import fakes as F
SEP = F.load("separation"); sp = F.load("stage_pages")


class Plan(unittest.TestCase):
    def test_every_menu_with_an_action_is_in_the_plan_once(self):
        menus, _r = LS._load()
        under, todo = set(), ["menu_root"]
        while todo:
            k = todo.pop(); under.add(k); todo += [c for c, v in menus.items() if v["parent"] == k]
        want = sorted("synapsys." + k for k in under if menus[k]["action"])
        got = [s["menu"] for s in LS.plan()]
        self.assertEqual(sorted(got), want); self.assertEqual(len(got), len(set(got)))

    def test_kinds(self):
        p = LS.plan(); n = lambda k: sum(1 for s in p if s["kind"] == k)
        self.assertEqual((n("design"), n("stage"), n("stagedef"), n("lens")), (len(SEP.DESIGN), 3, 3, 3))
        self.assertGreaterEqual(n("records"), 20)
        for s in p:
            if (s["path"].split(" > ") + [""])[1] in ("Form", "Flow", "Evolve", "Strategies"):
                self.assertNotEqual(s["kind"], "design", s["path"])     # no design page on an operating menu
        for s in p:
            if s["kind"] == "design":
                self.assertTrue(s["path"].startswith("SynapSys > Architecture > "), s["path"])


class CheckLogic(unittest.TestCase):
    """Runs LS.CHECK_JS in real Chromium through Node Playwright (the browser pre-installed here); skips only if node/playwright is absent."""
    def check(self, body, kind, facet=""):
        import json, shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        r = subprocess.run([node, os.path.join(HERE, "client_harness", "check_pages.cjs")], input=json.dumps({"fn": LS.CHECK_JS, "cases": [{"html": body, "kind": {"kind": kind, "facet": facet}}]}),
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 2 and "Cannot find module 'playwright'" in r.stderr:
            self.skipTest("playwright not installed for node")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)[0]

    def test_stage_pages(self):
        ALL = lambda m: True
        op = sp.render(sp.page_model("flow", "enrich", ALL)); de = sp.render(sp.page_model("flow", "enrich", ALL, view="architecture"))
        self.assertTrue(self.check(op, "stage")["ok"]); self.assertTrue(self.check(de, "stagedef")["ok"])
        self.assertFalse(self.check(de, "stage")["ok"]); self.assertFalse(self.check(op, "stagedef")["ok"])
        # Phil 15:04Z shape: design content on an operating page
        mixed = op.replace('data-view="operate"', 'data-view="operate"><div data-slot="readings">x</div', 1)
        self.assertIn("design content", self.check(mixed, "stage")["why"])

    def test_design_page(self):
        good = "<div data-synapsys-arch-noun='1'><h1>Service: definition</h1><p>" + "format and relationships " * 4 + "</p></div>"
        self.assertTrue(self.check(good, "design")["ok"])
        self.assertFalse(self.check(good.replace("</div>", "<h2 data-slot='records'>Records</h2></div>"), "design")["ok"])
        self.assertFalse(self.check("<div data-synapsys-arch-noun='1'><p>This design page is not available to you.</p></div>", "design")["ok"])

    def test_records_and_error_dialog(self):
        self.assertTrue(self.check("<div class='o_list_view'></div>", "records")["ok"])
        self.assertFalse(self.check("<div class='syn-enable-panel'>design</div><div class='o_list_view'></div>", "records")["ok"])
        oops = "<div class='modal'><div class='o_error_dialog'>Oops! this.props.action is undefined</div></div><div class='o_list_view'></div>"
        self.assertIn("error dialog", self.check(oops, "records")["why"])

    def test_lens_needs_its_own_facet(self):
        lst = "<div class='o_searchview_facet'>%s</div><div class='o_list_view'></div>"
        self.assertTrue(self.check(lst % "Value (OBA) > Context", "lens", "Value (OBA)")["ok"])
        self.assertFalse(self.check(lst % "My Work", "lens", "Value (OBA)")["ok"])        # a wrong filter fails (review finding 2)
        self.assertEqual({s["facet"] for s in LS.plan() if s["kind"] == "lens"}, {"Value (OBA)", "Prioritisation (UIQ)", "Approvals (KDA)"})


if __name__ == "__main__":
    unittest.main()
