"""Regression guard for the live Release 1 client error "useRef is not a function" (Canonical, Portfolio; Phil, 2026-11-30 15:04Z).
Cause: the Form / Flow / Evolve stage component imported useRef from @odoo/owl, which the Owl shipped with live V20 does not export.
Only Owl names already proven on live (used by the installed 2.4.9 / 2.5.1 client code) may be imported; anything else needs a scratch render first."""
import glob, os, re, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, "..", "addon", "synapsys", "static", "src")
LIVE_PROVEN = {"Component", "onWillStart", "onWillDestroy", "proxy", "markup"}


class OwlApiLive(unittest.TestCase):
    def test_only_live_proven_owl_names_are_imported(self):
        for p in glob.glob(os.path.join(SRC, "**", "*.js"), recursive=True):
            for names in re.findall(r'import\s*\{([^}]*)\}\s*from\s*"@odoo/owl"', open(p, encoding="utf-8").read()):
                got = {n.strip() for n in names.split(",") if n.strip()}
                self.assertLessEqual(got, LIVE_PROVEN, (os.path.relpath(p, SRC), got - LIVE_PROVEN))

    def test_no_owl_ref_hook_or_template_ref(self):
        for p in glob.glob(os.path.join(SRC, "**", "*.js"), recursive=True):
            self.assertNotIn("useRef(", open(p, encoding="utf-8").read(), p)
        for p in glob.glob(os.path.join(SRC, "**", "*.xml"), recursive=True):
            self.assertNotIn("t-ref=", open(p, encoding="utf-8").read(), p)

    def test_no_component_props(self):
        # Live 15:15Z: "this.props.action" undefined in setup. No SynapSys component or template reads props (comments excluded).
        for p in glob.glob(os.path.join(SRC, "**", "*.js"), recursive=True):
            code = re.sub(r"//[^\n]*", "", open(p, encoding="utf-8").read())
            self.assertIsNone(re.search(r"\bprops\b", code), p)
        for p in glob.glob(os.path.join(SRC, "**", "*.xml"), recursive=True):
            self.assertIsNone(re.search(r"\bprops\b", open(p, encoding="utf-8").read()), p)

    def test_stage_root_is_found_by_its_data_attribute(self):
        js = open(os.path.join(SRC, "home.js"), encoding="utf-8").read(); xml = open(os.path.join(SRC, "home.xml"), encoding="utf-8").read()
        self.assertIn("data-synapsys-stage='\" + this.stage + \"']", js)
        self.assertIn('t-att-data-synapsys-stage="this.stage"', xml)


if __name__ == "__main__":
    unittest.main()
