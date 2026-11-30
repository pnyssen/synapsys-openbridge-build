"""Form / Flow / Evolve restructure (Phil, 2026-11-30 13:12Z). Offline only: no Odoo, no network, no writes.

Pins:
  R1 top-level order: Navigator, Strategies, Form, Flow, Evolve, Architecture (last).
  R2 each stage opens with its overview screen, then Purpose, Strategy, Assets sections that link to existing actions.
  R3 the nine verb menus (their design) live under Architecture > Verbs by stage, with ids and actions unchanged.
  R4 no new model, ACL, group or record rule; manifest unchanged.
  R5 stage pages: depths, REFUSED cases, hidden links, the Detail control first and top right, no verb-design text.
  R6 client-action tags unique and registered in JS; the controller is read-only (no sudo, no write).
"""
import ast, os, re, unittest
import xml.etree.ElementTree as ET

import fakes as F

sp = F.load("stage_pages")
V = os.path.join(F.ADDON, "views")


def _xml(name):
    return ET.parse(os.path.join(V, name)).getroot()


def _menus():
    out = {}
    for f in os.listdir(V):
        if f.endswith(".xml"):
            for m in _xml(f).iter("menuitem"):
                out[m.get("id")] = {"name": m.get("name"), "parent": m.get("parent"), "seq": int(m.get("sequence", "10")),
                                    "action": m.get("action"), "file": f}
    return out


def _records(model):
    ids = set()
    for f in os.listdir(V):
        if f.endswith(".xml"):
            for r in _xml(f).iter("record"):
                if r.get("model") == model:
                    ids.add(r.get("id"))
    return ids


def _children(menus, parent):
    return [k for k, _ in sorted(((k, v) for k, v in menus.items() if v["parent"] == parent), key=lambda kv: (kv[1]["seq"], kv[0]))]


class R1_TopOrder(unittest.TestCase):
    def test_top_level_order_is_navigator_strategies_form_flow_evolve_then_architecture(self):
        m = _menus()
        self.assertEqual([m[k]["name"] for k in _children(m, "menu_root")],
                         ["Navigator", "Strategies", "Form", "Flow", "Evolve", "Architecture"])


class R2_StageMenus(unittest.TestCase):
    def test_each_stage_opens_with_overview_then_purpose_strategy_assets(self):
        m = _menus()
        for st, top in (("form", "menu_peer_form_enable"), ("flow", "menu_peer_flow_enable"), ("evolve", "menu_peer_evolve_enable")):
            kids = _children(m, top)
            self.assertEqual(kids, ["menu_stage_%s_overview" % st, "menu_stage_%s_purpose" % st,
                                    "menu_stage_%s_strategy" % st, "menu_stage_%s_assets" % st], st)
            self.assertEqual(m[kids[0]]["action"], "action_stage_%s" % st)
            for a in sp.AREA_ORDER:
                leaves = _children(m, "menu_stage_%s_%s" % (st, a))
                self.assertEqual([m[k]["name"] for k in leaves], [r[0] for r in sp.LINKS[st][a]], (st, a))
                self.assertEqual([m[k]["action"] for k in leaves], [r[1].split(".", 1)[1] for r in sp.LINKS[st][a]], (st, a))

    def test_every_link_points_at_an_existing_window_action(self):
        acts = {"synapsys." + x for x in _records("ir.actions.act_window")}
        self.assertEqual(sp.check_links(acts), [])

    def test_no_verb_menu_remains_directly_under_a_stage(self):
        m = _menus()
        verbs = {"Orient", "Canonicalise", "Structure", "Assure", "Navigate", "Compose", "Activate", "Transform", "Project"}
        for top in ("menu_peer_form_enable", "menu_peer_flow_enable", "menu_peer_evolve_enable"):
            self.assertFalse({m[k]["name"] for k in _children(m, top)} & verbs, top)


class R3_VerbsUnderArchitecture(unittest.TestCase):
    def test_verb_menus_live_under_architecture_verbs_by_stage_with_ids_and_actions_unchanged(self):
        m = _menus()
        self.assertEqual(m["menu_arch_verbs_stage"]["parent"], "menu_config")
        want = {"form": ["orient", "canonicalise", "structure"], "flow": ["assure", "navigate", "compose"],
                "evolve": ["activate", "transform", "project"]}
        for st, vs in want.items():
            self.assertEqual(m["menu_arch_verbs_%s" % st]["parent"], "menu_arch_verbs_stage")
            kids = _children(m, "menu_arch_verbs_%s" % st)
            self.assertEqual(kids, ["menu_peer_%s_%s_enable" % (st, v) for v in vs])
            self.assertEqual([m[k]["action"] for k in kids], ["action_peer_%s_enable" % v for v in vs])


class R4_NoNewRights(unittest.TestCase):
    def test_no_access_group_or_rule_records_and_no_groups_on_new_menus(self):
        f = "synapsys_enable_peers.xml"
        models = {r.get("model") for r in _xml(f).iter("record")}
        self.assertFalse(models & {"ir.model.access", "res.groups", "ir.rule", "ir.model", "ir.model.fields"}, f)
        self.assertFalse([m for m in _xml(f).iter("menuitem") if m.get("groups")], f)

    def test_menus_file_differs_from_rc06h_only_by_the_architecture_sequence(self):
        import hashlib, json
        base = json.load(open(os.path.join(F.HERE, "golden", "rc06h_tree_manifest.json"), encoding="utf-8"))["files"]["views/synapsys_menus.xml"]
        now = open(os.path.join(V, "synapsys_menus.xml"), "rb").read()
        self.assertIn(b'name="Architecture" parent="menu_root" sequence="9"', now)
        back = now.replace(b'name="Architecture" parent="menu_root" sequence="9"', b'name="Architecture" parent="menu_root" sequence="3"')
        self.assertEqual(hashlib.sha256(back).hexdigest(), base)

    def test_stage_module_and_controller_define_no_model(self):
        for p in ("stage_pages.py", "controllers/stage.py"):
            src = open(os.path.join(F.ADDON, p)).read()
            self.assertNotIn("models.Model", src, p)
            self.assertNotIn("_name", src, p)


class R5_StagePages(unittest.TestCase):
    ALL = staticmethod(lambda model: True)

    def test_refused_for_unknown_stage_or_depth(self):
        self.assertEqual(sp.page_model("nope", "enable", self.ALL)["reason"], "UNKNOWN_STAGE")
        self.assertEqual(sp.page_model("form", "deep", self.ALL)["reason"], "UNKNOWN_DEPTH")
        self.assertIn("Not available", sp.render(sp.page_model("nope", "enable", self.ALL)))

    def test_every_stage_and_depth_renders_with_the_detail_control_first(self):
        for st in sp.STAGE_ORDER:
            for d in sp.DEPTHS:
                m = sp.page_model(st, d, self.ALL)
                self.assertEqual((m["result"], m["writes"], m["hidden_links"]), ("OK", 0, 0))
                h = sp.render(m)
                body = h.split("</style>", 1)[1]
                self.assertTrue(re.match(r'<div class="syn-st"[^>]*><div class="syn-detail"', body), (st, d))
                self.assertIn('aria-pressed="true">%s<' % sp.LABEL[d], h)
                self.assertNotIn("Detail</span>", h)

    def test_detail_control_sits_top_right_and_small(self):
        self.assertIn(".syn-detail{position:absolute;top:8px;right:16px", sp.STYLE)
        self.assertIn("font-size:12px", sp.STYLE)

    def test_definition_is_sourced_caption_plus_area_actions(self):
        for st in sp.STAGE_ORDER:
            m = sp.page_model(st, "enable", self.ALL)
            self.assertTrue(m["definition"].startswith(sp.STAGES[st]["caption"] + "."))
            self.assertEqual([a["label"] for a in m["areas"]], ["Purpose", "Strategy", "Assets"])

    def test_depth_adds_readings_lineage_and_sources(self):
        s = sp.render(sp.page_model("form", "enable", self.ALL))
        d = sp.render(sp.page_model("form", "enhance", self.ALL))
        e = sp.render(sp.page_model("form", "enrich", self.ALL))
        self.assertNotIn('data-slot="readings"', s)
        self.assertNotIn('class="lin"', s)
        self.assertIn('data-slot="readings"', d)
        self.assertIn('class="lin"', d)
        self.assertNotIn('data-slot="sources"', d)
        self.assertIn('data-slot="sources"', e)
        self.assertIn("still open", e)

    def test_unreadable_links_are_left_out_and_counted(self):
        m = sp.page_model("evolve", "enable", lambda model: model != "synapsys.benefit")
        self.assertEqual(m["hidden_links"], 1)
        h = sp.render(m)
        self.assertNotIn(">Benefits<", h)
        self.assertIn("1 link(s) left out", h)
        none = sp.page_model("flow", "enable", lambda model: False)
        self.assertIn("No records here that you can open", sp.render(none))

    def test_no_verb_design_text_on_stage_pages(self):
        for st in sp.STAGE_ORDER:
            h = sp.render(sp.page_model(st, "enrich", self.ALL)).lower()
            for w in ("plane", "grammar", "what a verb is made of", "verb design"):
                self.assertNotIn(w, h, (st, w))

    def test_links_open_existing_actions_only(self):
        h = sp.render(sp.page_model("flow", "enable", self.ALL))
        self.assertEqual(sorted(set(re.findall(r'href="/odoo/action-([^"]+)"', h))),
                         sorted({r[1] for a in sp.LINKS["flow"].values() for r in a}))


class R7_DetailTabOnEveryPage(unittest.TestCase):
    def test_menu_and_service_pages_carry_the_small_top_right_tab_without_a_label(self):
        sr = F.load("screen_render")
        self.assertIn(".syn-detail{position:absolute;top:8px;right:16px", sr.PAGE_STYLE)
        self.assertIn(".syn-sv>.syn-detail+.sv-answer{margin-top:32px}", sr.SERVICE_STYLE)  # Service page: tab clears the answer card
        h = sr.detail_control("enhance")
        self.assertNotIn("syn-detail-l", h)
        self.assertEqual(re.findall(r'data-mode="(\w+)"', h), ["enable", "enhance", "enrich"])


class R8_QuietSummary(unittest.TestCase):
    def test_summary_hides_hold_and_binding_detail_and_evidence_show_them(self):
        import test_batch7 as T
        for b in T.BOUND:
            s = T.page(b, "enable")["html"]
            self.assertNotIn('class="tg hold"', s, b["menu_name"])
            self.assertNotIn("Binding:", s, b["menu_name"])
            self.assertNotIn("verbs not yet bound", s, b["menu_name"])
            for d in ("enhance", "enrich"):
                h = T.page(b, d)["html"]
                self.assertIn('data-slot="movement"', h, (b["menu_name"], d))
                self.assertIn("Binding:", h, (b["menu_name"], d))

    def test_quiet_summary_is_presentation_only(self):
        sr = F.load("screen_render")
        self.assertTrue(sr._quiet({"depth_effective": "enable"}))
        self.assertFalse(sr._quiet({"depth_effective": "enhance"}))
        self.assertFalse(sr._quiet({"depth_effective": "enrich"}))


class R6_TagsAndController(unittest.TestCase):
    def test_client_action_tags_unique_and_registered(self):
        tags = []
        for f in os.listdir(V):
            if f.endswith(".xml"):
                for r in _xml(f).iter("record"):
                    if r.get("model") == "ir.actions.client":
                        tags += [x.text for x in r.iter("field") if x.get("name") == "tag"]
        self.assertEqual(len(tags), len(set(tags)))
        js = open(os.path.join(F.ADDON, "static", "src", "home.js")).read()
        for st in sp.STAGE_ORDER:
            self.assertIn("synapsys_stage_%s" % st, tags)
        self.assertIn('"synapsys_stage_" + st', js)
        self.assertRegex(js, r'for \(const st of \["form", "flow", "evolve"\]\)')

    def test_controller_is_read_only_own_rights(self):
        with open(os.path.join(F.ADDON, "controllers", "stage.py")) as fh:
            src = fh.read()
        tree = ast.parse(src)
        for n in ast.walk(tree):  # docstrings may say "no sudo"; code may not
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.Module)) and ast.get_docstring(n):
                n.body = n.body[1:]
        code = ast.unparse(tree)
        for bad in ("sudo", ".write(", ".create(", ".unlink(", "auth='public'", "auth='none'"):
            self.assertNotIn(bad, code)
        self.assertIn("has_access('read')", code)


if __name__ == "__main__":
    unittest.main()
