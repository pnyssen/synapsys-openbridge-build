"""Regression guard for the live Release 1 client error "useRef is not a function" (Canonical, Portfolio; Phil, 2026-11-30 15:04Z).
Cause: the Form / Flow / Evolve stage component imported useRef from @odoo/owl, which the Owl shipped with live V20 does not export.
Only Owl names already proven on live (used by the installed 2.4.9 / 2.5.1 client code) may be imported; anything else needs a scratch render first."""
import glob, os, re, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, "..", "addon", "synapsys", "static", "src")
LIVE_PROVEN = {"Component", "onWillStart", "onWillDestroy", "proxy", "markup"}
# Live owl.js export list (Owl 3.0.0-alpha.50, sha256 8460a29f30cffd247fc5505da92e123d9701cae2cab79a74026292273f749bfa), read on Hostinger by the
# release lane: S2_EVIDENCE_20261130/LIVE_V20_SOURCE_DELTA_VS_R1_77FDA3E_AND_OWL3_EXPORTS_20261130_v1.md (sha256 41d69bdf...). 57 names.
LIVE_OWL3_EXPORTS = set("""App Component ErrorBoundary EventBus OwlError Plugin Portal Registry Resource STATUS Scope Suspense TemplateSet __info__
applyDefaults assertType asyncComputed batched blockDom computed effect getDefault getScope globalTemplates htmlEscape immediateEffect markRaw markup
mount onError onMounted onPatched onWillDestroy onWillPatch onWillStart onWillUnmount onWillUpdateProps providePlugins proxy shallowEqual signal t
toRaw types untrack useApp useConfig useEffect useImmediateEffect useListener useOnChange usePlugin useProps useScope validateType whenReady xml""".split())
NOT_IN_OWL3 = {"useRef", "useState", "useSubEnv", "useChildSubEnv", "useComponent", "useExternalListener", "reactive", "onRendered", "onWillRender"}


class OwlApiLive(unittest.TestCase):
    def test_only_live_proven_owl_names_are_imported(self):
        for p in glob.glob(os.path.join(SRC, "**", "*.js"), recursive=True):
            for names in re.findall(r'import\s*\{([^}]*)\}\s*from\s*"@odoo/owl"', open(p, encoding="utf-8").read()):
                got = {n.strip() for n in names.split(",") if n.strip()}
                self.assertLessEqual(got, LIVE_PROVEN, (os.path.relpath(p, SRC), got - LIVE_PROVEN))

    def test_pinned_list_is_the_live_one_and_allowed_names_are_in_it(self):
        self.assertEqual(len(LIVE_OWL3_EXPORTS), 57)
        self.assertLessEqual(LIVE_PROVEN, LIVE_OWL3_EXPORTS)
        self.assertFalse(NOT_IN_OWL3 & LIVE_OWL3_EXPORTS)
        stub = open(os.path.join(HERE, "client_harness", "stubs.mjs"), encoding="utf-8").read()
        owl_stub = set(re.findall(r"export (?:class|function|const) (\w+)", stub)) - {"registry", "rpc", "useService", "useBus", "patch", "Dropdown", "UncaughtClientError"}
        self.assertLessEqual(owl_stub, LIVE_OWL3_EXPORTS)          # the stub never offers a name live Owl lacks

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
