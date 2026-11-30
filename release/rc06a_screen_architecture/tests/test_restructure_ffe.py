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
SEP = F.load("separation")  # design versus records (2026-11-30 15:04Z)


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
    def test_verb_menus_live_directly_in_architecture_kinematics_named_by_stage_with_ids_and_actions_unchanged(self):
        m = _menus()
        want = {"form": ["orient", "canonicalise", "structure"], "flow": ["assure", "navigate", "compose"],
                "evolve": ["activate", "transform", "project"]}
        ids = ["menu_peer_%s_%s_enable" % (st, v) for st, vs in want.items() for v in vs]
        kids = _children(m, "menu_arch_kinematics")
        self.assertEqual([k for k in kids if k in ids], ids)
        for st, vs in want.items():
            for v in vs:
                k = "menu_peer_%s_%s_enable" % (st, v)
                self.assertEqual(m[k]["action"], "action_peer_%s_enable" % v)
                self.assertEqual(m[k]["name"], "%s · %s" % (st.capitalize(), v.capitalize()))
        self.assertFalse([k for k in m if k.startswith("menu_arch_verbs_")])   # no extra level the navbar cannot show


class R4_NoNewRights(unittest.TestCase):
    def test_no_access_group_or_rule_records_and_no_groups_on_menus_in_either_file(self):
        for f in ("synapsys_enable_peers.xml", "synapsys_menus.xml"):
            models = {r.get("model") for r in _xml(f).iter("record")}
            self.assertFalse(models & {"ir.model.access", "res.groups", "ir.rule", "ir.model", "ir.model.fields"}, f)
            grp = [m.get("id") for m in _xml(f).iter("menuitem") if m.get("groups")]
            self.assertEqual(grp, ["menu_root"] if f == "synapsys_menus.xml" else [], f)   # only the app root's existing group

    def test_record_ids_of_both_menu_files_are_pinned(self):
        recs = {f: sorted(r.get("id") for r in _xml(f).iter("record")) for f in ("synapsys_enable_peers.xml", "synapsys_menus.xml")}
        sep = SEP
        gen = ([x.split(".", 1)[1] for x in sep.OP_ACTIONS.values()] + ["action_arch_" + s.split(".")[1].lower() for s in sep.NOUNS] +
               ["action_nav_oba", "action_nav_uiq", "action_nav_kda", "view_navigator_search_six_lenses"])     # tools/gen_separation_xml.py
        self.assertEqual(recs["synapsys_menus.xml"], sorted(["action_architecture_map", "action_home", "action_lenses"] + gen))
        self.assertEqual(recs["synapsys_enable_peers.xml"], sorted(
            ["view_peer_verb_list_enable", "action_method_learning", "action_stage_form", "action_stage_flow", "action_stage_evolve",
             "action_stage_def_form", "action_stage_def_flow", "action_stage_def_evolve"] +
            ["action_peer_%s_enable" % v for v in ("orient", "canonicalise", "structure", "assure", "navigate", "compose", "activate", "transform", "project")]))

    def test_exactly_one_new_route_and_it_is_read_only(self):
        with open(os.path.join(F.ADDON, "controllers", "stage.py")) as fh:
            src = fh.read()
        self.assertEqual(re.findall(r"@http\.route\('([^']+)'", src), ["/synapsys/stage/page"])
        self.assertIn("methods=['POST']", src)

    # Every menu of the RC06h menus file (= live 2.5.0/2.5.1 tree), id -> (parent, action), read from commit 31f781e.
    RC06H = {'menu_root': (None, 'action_home'), 'menu_navigator': ('menu_root', None), 'menu_nav_progress': ('menu_navigator', 'action_navigator'), 'menu_nav_inbox': ('menu_navigator', 'action_nav_inbox'), 'menu_nav_learning': ('menu_navigator', 'action_nav_learning'), 'menu_strategies': ('menu_root', 'action_strategy_lens'), 'menu_config': ('menu_root', None), 'menu_arch_form': ('menu_config', None), 'menu_n_purpose': ('menu_arch_form', 'action_purposes'), 'menu_n_strategy': ('menu_arch_form', 'action_strategies'), 'menu_n_portfolio': ('menu_arch_form', 'action_portfolios'), 'menu_n_context': ('menu_arch_form', 'action_contexts'), 'menu_n_offering': ('menu_arch_form', 'action_offerings'), 'menu_n_capability': ('menu_arch_form', 'synapsys_mesh.action_noun_capability'), 'menu_n_chain': ('menu_arch_form', 'action_chains'), 'menu_n_shape': ('menu_arch_form', 'action_modes'), 'menu_n_domain': ('menu_arch_form', 'action_governance'), 'menu_n_canonical': ('menu_arch_form', 'action_canonical'), 'menu_n_industry': ('menu_arch_form', 'action_industry'), 'menu_n_partner': ('menu_arch_form', 'action_partners'), 'menu_arch_flow': ('menu_config', None), 'menu_n_programme': ('menu_arch_flow', 'action_programmes'), 'menu_n_project': ('menu_arch_flow', 'action_projects'), 'menu_n_service': ('menu_arch_flow', 'action_services'), 'menu_n_workflow': ('menu_arch_flow', 'action_workflow_gates'), 'menu_n_method': ('menu_arch_flow', 'action_methods'), 'menu_n_product': ('menu_arch_flow', 'synapsys_mesh.action_noun_product'), 'menu_n_work': ('menu_arch_flow', 'action_work_objects'), 'menu_n_outcome': ('menu_arch_flow', 'action_outcomes'), 'menu_n_benefit': ('menu_arch_flow', 'action_benefits'), 'menu_arch_evolve': ('menu_config', None), 'menu_n_asset': ('menu_arch_evolve', 'action_assets'), 'menu_n_pattern': ('menu_arch_evolve', 'action_patterns'), 'menu_n_fractal': ('menu_arch_evolve', 'action_fractal'), 'menu_n_signal': ('menu_arch_evolve', 'action_signals_all'), 'menu_n_change': ('menu_arch_evolve', 'synapsys_mesh.action_noun_change'), 'menu_n_market': ('menu_arch_evolve', 'action_ptw'), 'menu_arch_mesh': ('menu_config', None), 'menu_m_map': ('menu_arch_mesh', 'action_architecture_map'), 'menu_m_registry': ('menu_arch_mesh', 'synapsys_mesh.action_mesh_registry'), 'menu_m_elements': ('menu_arch_mesh', 'synapsys_mesh.action_mesh_entries'), 'menu_m_clusters': ('menu_arch_mesh', 'synapsys_mesh.action_mesh_clusters'), 'menu_m_verbs': ('menu_arch_mesh', 'action_verbs'), 'menu_m_links': ('menu_arch_mesh', 'action_links'), 'menu_m_admits': ('menu_arch_mesh', 'synapsys_mesh.action_mesh_admits'), 'menu_m_measures': ('menu_arch_mesh', 'synapsys_mesh.action_mesh_measures'), 'menu_arch_lenses': ('menu_config', 'action_lenses')}
    NEW = {"menu_arch_value", "menu_arch_kinematics", "menu_arch_fractals", "menu_arch_vkf", "menu_arch_valuations", "menu_arch_fractal_evidence"}
    MOVED = {'menu_n_chain': 'menu_arch_value', 'menu_m_links': 'menu_arch_value', 'menu_m_measures': 'menu_arch_value',
             'menu_n_shape': 'menu_arch_kinematics', 'menu_m_verbs': 'menu_arch_kinematics',
             'menu_n_fractal': 'menu_arch_fractals', 'menu_n_pattern': 'menu_arch_fractals'}

    # 2026-11-30 15:04Z / 15:06Z (Phil): design versus records. Declared repoints only: each noun's Architecture menu opens its design page,
    # Strategies opens its records-only copy, and the three Navigator menus open the OBA / UIQ / KDA lenses. Ids and parents are kept.
    REPOINTED = dict({mid.split(".", 1)[1]: "action_arch_" + sid.split(".")[1].lower() for sid, (mid, _op, _w) in SEP.NOUNS.items()},
                     menu_strategies="action_op_strategies", menu_nav_inbox="action_nav_oba", menu_nav_progress="action_nav_uiq", menu_nav_learning="action_nav_kda")

    def test_menus_file_keeps_every_menu_and_action_and_moves_only_the_declared_seven(self):
        now = {m.get("id"): (m.get("parent"), m.get("action")) for m in _xml("synapsys_menus.xml").iter("menuitem")}
        self.assertEqual(len(self.REPOINTED), 31)
        for k, (par, act) in self.RC06H.items():
            self.assertIn(k, now)
            self.assertEqual(now[k][1], self.REPOINTED.get(k, act), k)  # every action unchanged unless declared repointed
            self.assertEqual(now[k][0], self.MOVED.get(k, par), k)    # parent unchanged unless declared moved
        self.assertEqual(set(now) - set(self.RC06H), self.NEW)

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
        # 2026-11-30 15:04Z (Phil): design and records separated. The operating page never carries the architecture reading or sources; its
        # Evidence level adds where each register's records came from. The architecture view (Architecture > Form definition) carries the design.
        s, d, e = (sp.render(sp.page_model("form", x, self.ALL)) for x in ("enable", "enhance", "enrich"))
        for h in (s, d, e):
            self.assertNotIn('data-slot="readings"', h); self.assertNotIn('data-slot="sources"', h); self.assertNotIn('data-slot="definition"', h)
        # Summary = links and counts; Detail adds lineage; Evidence adds the operate source (reviewer finding 6: Detail must differ from Summary).
        self.assertNotIn('class="lin"', s); self.assertIn('class="lin"', d); self.assertIn('class="lin"', e)
        self.assertNotEqual(s, d); self.assertNotEqual(d, e)
        self.assertNotIn('data-slot="operate-source"', d); self.assertIn('data-slot="operate-source"', e)
        s, d, e = (sp.render(sp.page_model("form", x, self.ALL, view="architecture")) for x in ("enable", "enhance", "enrich"))
        self.assertNotIn('data-slot="readings"', s)
        self.assertIn('data-slot="readings"', d)
        self.assertNotIn('data-slot="sources"', d)
        self.assertIn('data-slot="sources"', e)
        self.assertIn("still open", e)
        for h in (s, d, e):
            self.assertNotIn("data-xmlid", h)    # the design page links to no records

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
                         sorted({r[1] for a in sp.LINKS["flow"].values() for r in a} | set(sp.JOURNEY_ACTION.values())))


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


class R9_SixMenusAndArchitectureSections(unittest.TestCase):
    def test_architecture_holds_form_flow_evolve_definitions_then_value_kinematics_fractals_mesh_lenses(self):
        m = _menus()
        self.assertEqual([m[k]["name"] for k in _children(m, "menu_config")],
                         ["Form", "Flow", "Evolve", "Value", "Kinematics", "Fractals", "Mesh", "Lenses"])
        self.assertEqual([m[k]["name"] for k in _children(m, "menu_arch_value")],
                         ["Value / Kinematics / Fractal by Context", "Chain", "Benefit–Asset links", "Measures", "Valuations and attribution"])
        self.assertEqual([m[k]["name"] for k in _children(m, "menu_arch_kinematics")][:2], ["Shape", "Verbs"])
        self.assertEqual(len(_children(m, "menu_arch_kinematics")), 11)
        self.assertEqual([m[k]["name"] for k in _children(m, "menu_arch_fractals")], ["Fractal", "Pattern", "Fractal evidence"])

    def test_navbar_never_needs_more_than_three_levels_under_the_app(self):
        m = _menus()
        def depth(k):
            d = 0
            while m[k]["parent"] and m[k]["parent"] != "menu_root":
                k = m[k]["parent"]; d += 1
            return d
        deep = [k for k in m if m[k]["action"] and m[k]["parent"] and depth(k) > 2]
        self.assertEqual(deep, [])

    def test_navigator_holds_decisions(self):
        # 2026-11-30 15:06Z (Phil): the Navigator is its lenses OBA, UIQ, KDA (ruled 20 Nov 07:33), not Progress / Inbox / Learning.
        m = _menus()
        self.assertEqual([m[k]["name"] for k in _children(m, "menu_navigator")], ["OBA: Value scope", "UIQ: Priorities", "KDA: Approvals", "KDA: Gate decisions"])
        self.assertEqual(m["menu_nav_decisions"]["action"], "action_gate_decisions")

    def test_operational_stage_menus_hold_no_verb_view_and_only_operating_records(self):
        m = _menus()
        acts = {}
        for f in os.listdir(V):
            if f.endswith(".xml"):
                for r in _xml(f).iter("record"):
                    if r.get("model") == "ir.actions.act_window":
                        acts[r.get("id")] = ([x.text for x in r.iter("field") if x.get("name") == "res_model"] or [None])[0]
        for st in sp.STAGE_ORDER:
            for a in sp.AREA_ORDER:
                for k in _children(m, "menu_stage_%s_%s" % (st, a)):
                    self.assertNotEqual(acts.get(m[k]["action"]), "synapsys.verb", k)


class R10_OperationalStagePages(unittest.TestCase):
    ALL = staticmethod(lambda model: True)

    def test_each_stage_leads_with_the_steward_operating_definition(self):
        want = {"form": "Establish and manage operating structures and resources",
                "flow": "Execute Services, Methods, workflows and delivery",
                "evolve": "Learn, adapt, improve and develop enduring Assets"}
        for st, w in want.items():
            h = sp.render(sp.page_model(st, "enable", self.ALL))
            self.assertIn('<p class="def" data-slot="operate">%s.</p>' % w, h)
            for d in sp.DEPTHS:                                              # the design of the stage is under Architecture only (15:04Z)
                self.assertNotIn('data-slot="definition"', sp.render(sp.page_model(st, d, self.ALL)))
            self.assertIn('data-slot="definition"', sp.render(sp.page_model(st, "enable", self.ALL, view="architecture")))

    def test_flow_shows_the_resolver_journey_in_chain_order(self):
        G = F.load("arch_graph")
        m = sp.page_model("flow", "enable", self.ALL, count=lambda model, domain: 2)
        self.assertEqual([j["step"] for j in m["journey"]], [c[0] for c in G.CHAIN])
        self.assertEqual([j["step"] for j in m["journey"]],
                         ["Context", "Purpose", "Strategy", "Service", "Method", "Work Object", "Outcome", "Benefit", "Asset"])
        self.assertEqual(sp.page_model("form", "enable", self.ALL)["journey"], [])

    def test_counts_use_resolver_states_and_never_say_empty(self):
        counts = {"synapsys.service": 49, "synapsys.method": 0}
        m = sp.page_model("flow", "enable", lambda model: model != "synapsys.asset", count=lambda model, domain: counts.get(model))
        h = sp.render(m)
        self.assertIn('data-state="REAL_ACTOR_VISIBLE">49<', h)
        self.assertIn('data-state="UNOBSERVED_ZERO_VISIBLE">none visible to you<', h)
        self.assertIn('<li>Asset <span class="ct" data-state="RESTRICTED">restricted</span></li>', h)  # no link to an unreadable step
        self.assertNotIn("empty", h.lower())

    def test_no_count_reader_means_no_number_shown(self):
        h = sp.render(sp.page_model("evolve", "enable", self.ALL))
        self.assertNotIn('class="ct"', h)

    def test_controller_counts_with_the_callers_own_rights(self):
        with open(os.path.join(F.ADDON, "controllers", "stage.py")) as fh:
            src = fh.read()
        self.assertIn("env[model].search_count(domain)", src)
        self.assertIn("if env.user.has_group(STEWARD):", src)          # Collaborators get no totals until F-5 row scope is complete
        self.assertIn("if not sw.actor_from_env(env)['groups']:", src)  # fail closed for non-SynapSys users
        self.assertIn("sw._can_read(env, model)", src)

    def test_counts_use_each_links_own_action_domain(self):
        seen = {}
        sp.page_model("form", "enable", self.ALL, count=lambda model, domain: seen.setdefault((model, str(domain)), 1))
        self.assertIn(("synapsys.context", "[('kind', '=', 'K-6')]"), seen)   # Offerings
        self.assertIn(("synapsys.context", "[]"), seen)                       # Contexts
        self.assertIn(("res.partner", "[('is_company', '=', True)]"), seen)

    def test_domains_match_the_action_records(self):
        acts = {}
        for f in os.listdir(V):
            if f.endswith(".xml"):
                for r in _xml(f).iter("record"):
                    if r.get("model") == "ir.actions.act_window":
                        d = [x.text for x in r.iter("field") if x.get("name") == "domain"]
                        acts["synapsys." + r.get("id")] = d[0] if d and d[0] else "[]"
        for st in sp.STAGE_ORDER:
            for a in sp.AREA_ORDER:
                for _l, x, _m, _li in sp.LINKS[st][a]:
                    self.assertEqual(sp.DOMAINS.get(x, []), [tuple(t) for t in ast.literal_eval(acts[x])], x)   # a non-literal domain fails loudly
        for x in sp.JOURNEY_ACTION.values():
            self.assertEqual(sp.DOMAINS.get(x, []), [tuple(t) for t in ast.literal_eval(acts[x])], x)

    def test_summary_shows_no_verb_action_line_and_no_candidate_footer(self):
        for st in sp.STAGE_ORDER:
            h = sp.render(sp.page_model(st, "enable", self.ALL))
            self.assertNotIn('class="act"', h)
            self.assertNotIn("CANDIDATE structure", h)
            for x in sp.DEPTHS:                                              # never on the operating page (15:04Z)
                o = sp.render(sp.page_model(st, x, self.ALL))
                self.assertNotIn('class="act"', o); self.assertNotIn("CANDIDATE", o)
            d = sp.render(sp.page_model(st, "enhance", self.ALL, view="architecture"))
            self.assertIn("(CANDIDATE reading of V19 cells)", d)
            self.assertNotIn(" it = ", d)


class R6_TagsAndController(unittest.TestCase):
    def test_client_action_tags_unique_and_registered(self):
        tags = []
        for f in os.listdir(V):
            if f.endswith(".xml"):
                for r in _xml(f).iter("record"):
                    if r.get("model") == "ir.actions.client":
                        tags += [x.text for x in r.iter("field") if x.get("name") == "tag"]
        self.assertEqual(len(tags), len(set(tags)))                          # one tag per noun design page too (no component props)
        self.assertEqual(sorted(t for t in tags if t.startswith(SEP.ARCH_TAG_PREFIX)), sorted(SEP.arch_tag(s) for s in SEP.NOUNS))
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
        self.assertIn("sw._can_read(env, model)", code)


if __name__ == "__main__":
    unittest.main()
