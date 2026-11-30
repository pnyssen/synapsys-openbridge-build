"""Executes every registered SynapSys client action and main component under Node against a stub Odoo 20 / Owl that is as strict as live V20:
no component props (reading this.props throws) and only the live-proven Owl exports (no useRef). Each component is constructed, set up and its
first load awaited, as the action manager would. Original failures re-tested by mutation: putting back `this.props.action` (live 15:15Z) or
`useRef` (live 15:04Z) must make this test fail. Skips only if node is absent."""
import json, os, re, shutil, subprocess, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, "..", "addon", "synapsys", "static", "src")
H = os.path.join(HERE, "client_harness")
NODE = shutil.which("node")
sep = __import__("fakes").load("separation")


def run(src):
    r = subprocess.run([NODE, "--import", os.path.join(H, "register.mjs"), os.path.join(H, "run.mjs"), src], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def broken(rep):
    return rep["errors"] + [(k, v["error"]) for d in (rep["actions"], rep["main"]) for k, v in d.items() if not v["ok"]]


@unittest.skipUnless(NODE, "node not installed")
class ClientComponentsRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = run(SRC)

    def test_every_module_loads_and_every_component_mounts_without_props(self):
        self.assertEqual(broken(self.rep), [])
        self.assertEqual(sorted(self.rep["loaded"]), sorted(["lens_mode.js", "home.js", "enable_panel.js", "master/master.js"]))

    def test_every_view_tag_in_xml_has_a_component_that_mounts(self):
        tags = set()
        for f in os.listdir(os.path.join(SRC, "..", "..", "views")):
            if f.endswith(".xml"):
                tags |= set(re.findall(r'name="tag">([^<]+)<', open(os.path.join(SRC, "..", "..", "views", f), encoding="utf-8").read()))
        mine = {t for t in tags if t.startswith(("synapsys_stage_", sep.ARCH_TAG_PREFIX))}
        self.assertEqual(len(mine), 6 + len(sep.DESIGN))
        missing = sorted(t for t in tags if t.startswith("synapsys_") and t not in self.rep["actions"])
        self.assertEqual(missing, [], "client action tags with no registered component")

    def test_each_noun_page_asks_for_its_own_screen(self):
        for sid in sep.DESIGN:
            a = self.rep["actions"][sep.arch_tag(sid)]
            self.assertEqual(a["rpcs"], [["/synapsys/arch/noun", {"screen_id": sid, "depth": "enable"}]])
            self.assertEqual(a["html"], "<p>design</p>")

    def test_each_stage_tag_asks_for_its_stage_and_view(self):
        for st in ("form", "flow", "evolve"):
            for tag, view in (("synapsys_stage_" + st, "operate"), ("synapsys_stage_def_" + st, "architecture")):
                self.assertEqual(self.rep["actions"][tag]["rpcs"], [["/synapsys/stage/page", {"stage": st, "depth": "enable", "view": view}]])

    def _mutant(self, old, new):
        d = tempfile.mkdtemp()
        try:
            dst = os.path.join(d, "src"); shutil.copytree(SRC, dst)
            p = os.path.join(dst, "home.js"); s = open(p, encoding="utf-8").read()
            self.assertIn(old, s); open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))
            return broken(run(dst))
        finally:
            shutil.rmtree(d)

    def test_original_failure_props_is_caught(self):
        bad = self._mutant('this.view = this.constructor.synapsysView === "architecture"', 'this.view = this.props.action.context.view === "architecture"')
        self.assertTrue(any("this.props" in e for _k, e in bad), bad)

    def test_original_failure_useref_is_caught(self):
        bad = self._mutant('import { Component, onWillStart, onWillDestroy, proxy, markup } from "@odoo/owl";',
                           'import { Component, onWillStart, onWillDestroy, proxy, markup, useRef } from "@odoo/owl";')
        self.assertTrue(any("useRef" in e for _k, e in bad), bad)


if __name__ == "__main__":
    unittest.main()
