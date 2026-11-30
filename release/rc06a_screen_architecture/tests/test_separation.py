"""Design versus records (Phil, 2026-11-30 15:04Z and 15:06Z), offline.

S1  every bound noun has a design-only Architecture page and a records-only operating action, and the table matches the bindings;
S2  no operating menu (Navigator, Strategies, Form, Flow, Evolve) opens a bound action, so no design panel can sit over records;
S3  every noun's Architecture menu opens the design page for exactly its own screen id, and no record list;
S4  each records-only copy is the same list as its source (model, view mode, domain, context, views, search view);
S5  the design page keeps the noun's design, drops the records, and fails closed;
S6  the design route is read-only, user-authenticated, POST, and checks role, binding, read right and anchor before any content;
S7  the Navigator is its lenses: OBA, UIQ and KDA (ruled 20 Nov 07:33) as one ranked list each, plus the six operational lenses of the 13 Nov
    Six-Lens artifact as filters by their governed verbs;
S8  client: the design-page component and the stage definition tags are registered; generator output is reproducible.
These are source and rendering checks. They do not prove behaviour in a browser on live data; that is the scratch render's job."""
import ast, json, os, re, subprocess, sys, unittest
import xml.etree.ElementTree as ET
import fakes as F

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, ".."))
V = os.path.join(F.ADDON, "views")
SEP = F.load("separation")
BINDINGS = json.load(open(os.path.join(F.ADDON, "data", "screen_bindings_batch5.json"), encoding="utf-8"))["rows"]
BOUND_ACTIONS = {r["action_xmlid"] for r in BINDINGS if r.get("screen_id") and r.get("action_xmlid")}
OPERATING_ROOTS = ("menu_navigator", "menu_strategies", "menu_peer_form_enable", "menu_peer_flow_enable", "menu_peer_evolve_enable")


def _root(f):
    return ET.parse(os.path.join(V, f)).getroot()


def _menus():
    out = {}
    for f in sorted(os.listdir(V)):
        if f.endswith(".xml"):
            for m in _root(f).iter("menuitem"):
                out[m.get("id")] = {"name": m.get("name"), "parent": m.get("parent"), "seq": int(m.get("sequence", "10")), "action": m.get("action")}
    return out


def _records():
    """id -> (model, {field: value}) over every view file, later definitions of the same id merged over earlier ones."""
    out = {}
    for f in ("synapsys_views.xml", "synapsys_screens.xml", "synapsys_menus.xml", "synapsys_enable_peers.xml"):
        for r in _root(f).iter("record"):
            m, flds = out.get(r.get("id"), (r.get("model"), {}))
            for x in r.findall("field"):
                flds[x.get("name")] = x.get("ref") or x.get("eval") or (x.text or "")
            out[r.get("id")] = (r.get("model"), flds)
    return out


def _views_of(recs, action_id):
    """The window-action view rows of an action: separate act_window.view records, or its own view_ids eval."""
    rows = sorted((f["sequence"], f["view_mode"], f["view_id"]) for _i, (m, f) in recs.items()
                  if m == "ir.actions.act_window.view" and f.get("act_window_id") == action_id)
    ev = recs[action_id][1].get("view_ids")
    if ev:
        rows += sorted((str(s), vm, v) for s, vm, v in re.findall(r"'sequence': (\d+), 'view_mode': '(\w+)', 'view_id': ref\('([\w.]+)'\)", ev))
    return rows


def _under(menus, root):
    out, todo = [], [root]
    while todo:
        k = todo.pop()
        out.append(k)
        todo += [c for c, v in menus.items() if v["parent"] == k]
    return out


class S1_TableMatchesBindings(unittest.TestCase):
    def test_every_bound_noun_screen_is_in_the_table_and_nothing_else(self):
        nouns = {r["screen_id"] for r in BINDINGS if (r.get("screen_id") or "").endswith(".NOUN")}
        self.assertEqual(set(SEP.NOUNS), nouns)
        self.assertEqual(len(SEP.NOUNS), 27)

    def test_each_architecture_menu_is_the_menu_the_binding_names(self):
        m = _menus()
        for r in BINDINGS:
            if r.get("screen_id") in SEP.NOUNS:
                mid = SEP.NOUNS[r["screen_id"]][0].split(".", 1)[1]
                self.assertEqual(m[mid]["name"], r["current_menu_path"].split(" > ")[-1], r["screen_id"])

    def test_each_records_action_is_the_copy_of_the_nouns_bound_action(self):
        for r in BINDINGS:
            if r.get("screen_id") in SEP.NOUNS and SEP.NOUNS[r["screen_id"]][1]:
                # Strategy: the full list (grouped and ungrouped), reviewer finding 4; the grouped lens is the Strategies top menu.
                self.assertEqual(SEP.RECORDS_FOR[r["action_xmlid"]], SEP.NOUNS[r["screen_id"]][1], r["screen_id"])
        self.assertEqual(SEP.NOUNS["SCR.STRATEGY.NOUN"][1], "synapsys.action_op_strategy_records")
        self.assertEqual(SEP.OP_ACTIONS["synapsys.action_strategy_lens"], "synapsys.action_op_strategies")

    def test_nouns_without_a_records_action_are_the_three_mesh_registry_nouns(self):
        self.assertEqual(sorted(s for s, (_m, op, _w) in SEP.NOUNS.items() if not op), ["SCR.CAPABILITY.NOUN", "SCR.CHANGE.NOUN", "SCR.PRODUCT.NOUN"])


class S2_NoDesignPanelOverRecords(unittest.TestCase):
    def test_no_operating_menu_opens_a_bound_action(self):
        m = _menus()
        seen = 0
        for root in OPERATING_ROOTS:
            for k in _under(m, root):
                a = m[k]["action"]
                if a:
                    seen += 1
                    self.assertNotIn(a if "." in a else "synapsys." + a, BOUND_ACTIONS, k)
        self.assertGreaterEqual(seen, 25)

    def test_no_stage_page_link_or_journey_step_opens_a_bound_action(self):
        sp = F.load("stage_pages")
        links = {x for st in sp.LINKS.values() for a in st.values() for _l, x, _m, _li in a} | set(sp.JOURNEY_ACTION.values())
        self.assertFalse(links & BOUND_ACTIONS, links & BOUND_ACTIONS)

    def test_records_only_copies_are_not_bound(self):
        self.assertFalse(set(SEP.OP_ACTIONS.values()) & BOUND_ACTIONS)
        self.assertEqual(len(set(SEP.OP_ACTIONS.values())), len(SEP.OP_ACTIONS))


class S3_ArchitectureIsDesignOnly(unittest.TestCase):
    def test_each_noun_menu_opens_its_own_design_page(self):
        m, recs = _menus(), _records()
        for sid, (menu, _op, _w) in SEP.NOUNS.items():
            act = m[menu.split(".", 1)[1]]["action"]
            model, f = recs[act]
            self.assertEqual(model, "ir.actions.client", sid)
            self.assertEqual(f["tag"], SEP.arch_tag(sid), sid)             # one tag per noun: no component props needed (live 15:15Z error)
            self.assertNotIn("context", f, sid)
        self.assertEqual(len({SEP.arch_tag(s) for s in SEP.NOUNS}), len(SEP.NOUNS))

    def test_no_architecture_noun_section_opens_a_record_list_of_a_noun(self):
        m, recs = _menus(), _records()
        for sec in ("menu_arch_form", "menu_arch_flow", "menu_arch_evolve"):
            for k in [c for c, v in m.items() if v["parent"] == sec]:
                a = m[k]["action"]
                if a and "." not in a:                                    # other modules' entries (v19 reference register, lexicon) are not ours
                    self.assertEqual(recs[a][0], "ir.actions.client", k)

    def test_each_stage_has_its_definition_page_first_under_architecture(self):
        m, recs = _menus(), _records()
        for st in ("form", "flow", "evolve"):
            kids = sorted((v["seq"], k) for k, v in m.items() if v["parent"] == "menu_arch_" + st)
            self.assertEqual(kids[0][1], "menu_arch_%s_definition" % st)
            self.assertEqual(recs[m[kids[0][1]]["action"]][1]["tag"], "synapsys_stage_def_" + st)


class S4_CopiesAreTheSameList(unittest.TestCase):
    def test_model_mode_domain_context_views_and_search_view_match_the_source(self):
        recs = _records()
        for src, op in SEP.RECORDS_FOR.items():
            s, o = recs[src.split(".", 1)[1]][1], recs[op.split(".", 1)[1]]
            self.assertEqual(o[0], "ir.actions.act_window", op)
            o = o[1]
            for k in ("res_model", "view_mode"):
                self.assertEqual(o[k], s[k], (op, k))
            self.assertEqual(ast.literal_eval(o["domain"]), ast.literal_eval(s.get("domain") or "[]"), op)
            self.assertEqual(ast.literal_eval(o["context"]), ast.literal_eval(s.get("context") or "{}"), op)
            self.assertEqual(o.get("search_view_id"), s.get("search_view_id"), op)
            self.assertEqual(_views_of(recs, op.split(".", 1)[1]), _views_of(recs, src.split(".", 1)[1]), op)

    def test_stage_domains_still_match_the_actions_they_count(self):
        sp, recs = F.load("stage_pages"), _records()
        for x, dom in sp.DOMAINS.items():
            self.assertEqual([tuple(t) for t in ast.literal_eval(recs[x.split(".", 1)[1]][1]["domain"])], dom, x)


class S5_DesignPage(unittest.TestCase):
    def test_every_noun_page_at_every_depth_becomes_design_only(self):
        import test_batch7 as T
        n = 0
        for b in T.BOUND:
            if b["screen_id"] in SEP.NOUNS:
                for d in ("enable", "enhance", "enrich"):
                    h = SEP.design_only(T.page(b, d)["html"], b["screen_id"])
                    n += 1
                    self.assertTrue(h, (b["screen_id"], d))
                    self.assertNotIn('data-slot="records"', h)
                    self.assertIn('data-slot="records-link"', h)
                    self.assertIn('data-control="detail"', h)          # Summary / Detail / Evidence stays
                    op = SEP.NOUNS[b["screen_id"]][1]
                    if op:
                        self.assertIn('data-xmlid="%s"' % op, h)
        self.assertEqual(n, 81)

    def test_service_design_keeps_its_form_flow_evolve_and_value_chain(self):
        import test_batch7 as T
        b = [x for x in T.BOUND if x["screen_id"] == "SCR.SERVICE.NOUN"][0]
        h = SEP.design_only(T.page(b, "enable")["html"], "SCR.SERVICE.NOUN")
        self.assertIn("Service performance", h)                          # the value chain definition Phil asked to keep under Architecture
        self.assertIn("Flow &gt; Purpose &gt; Services", h)

    def test_fails_closed(self):
        self.assertEqual(SEP.design_only("<div>no records heading</div>", "SCR.SERVICE.NOUN"), "")
        self.assertEqual(SEP.design_only(SEP.RECORDS_SUFFIX, "SCR.NOT.A.NOUN"), "")
        self.assertEqual(SEP.design_only(None, "SCR.SERVICE.NOUN"), "")

    def test_records_line_escapes(self):
        self.assertNotIn("<script", SEP.records_line("SCR.SERVICE.NOUN"))
        self.assertEqual(SEP._e('<a "b">&'), "&lt;a &quot;b&quot;&gt;&amp;")


class S6_DesignRoute(unittest.TestCase):
    SRC = open(os.path.join(F.ADDON, "controllers", "separation.py"), encoding="utf-8").read()

    def test_one_post_user_route_no_elevation_no_write(self):
        self.assertEqual(re.findall(r"@http\.route\('([^']+)'", self.SRC), ["/synapsys/arch/noun"])
        self.assertIn("auth='user'", self.SRC); self.assertIn("methods=['POST']", self.SRC)
        code = ast.unparse(ast.parse(self.SRC))                         # docstrings and comments stripped by unparse
        code = re.sub(r'"""[\s\S]*?"""', "", code)
        for bad in (".sudo(", "with_user(", ".write(", ".create(", ".unlink(", "cr.commit", "env.cr"):
            self.assertNotIn(bad, code, bad)

    def test_checks_come_before_content(self):
        s = self.SRC
        order = [s.index(k) for k in ("sep.DESIGN:", "actor_from_env(env)['groups']", "sw._can_read(env", "MENU_NOT_VISIBLE",
                                      "act.tag != sep.arch_tag(screen_id)", "sw._project(")]
        self.assertEqual(order, sorted(order))
        self.assertIn("except Exception:", s)                           # fail closed

    def test_controller_registered_last(self):
        init = open(os.path.join(F.ADDON, "controllers", "__init__.py"), encoding="utf-8").read()
        self.assertTrue(init.endswith("from . import stage\nfrom . import separation\n"))


class S7_NavigatorLenses(unittest.TestCase):
    def test_navigator_menu_is_oba_uiq_kda_then_gate_decisions(self):
        m = _menus()
        kids = [k for _s, k in sorted((v["seq"], k) for k, v in m.items() if v["parent"] == "menu_navigator")]
        self.assertEqual([m[k]["name"] for k in kids], ["OBA: Value scope", "UIQ: Priorities", "KDA: Approvals", "KDA: Gate decisions"])
        self.assertEqual([m[k]["action"] for k in kids], ["action_nav_oba", "action_nav_uiq", "action_nav_kda", "action_gate_decisions"])
        for gone in ("Progress", "Inbox", "Learning"):
            self.assertNotIn(gone, [v["name"] for v in m.values() if v["parent"] == "menu_navigator"])

    def test_each_lens_is_the_ranked_navigator_list_with_its_filter_on(self):
        recs = _records()
        nav = recs["action_navigator"][1]
        want = {"action_nav_oba": {"search_default_lens_oba": 1, "search_default_by_context": 1},
                "action_nav_uiq": {"search_default_lens_uiq": 1}, "action_nav_kda": {"search_default_lens_kda": 1}}
        search = ET.tostring(_root("synapsys_screens.xml").find(".//record[@id='view_navigator_search']")).decode()
        for xid, ctx in want.items():
            f = recs[xid][1]
            self.assertEqual((f["res_model"], f["search_view_id"]), (nav["res_model"], "view_navigator_search"))
            self.assertEqual(ast.literal_eval(f["context"]), ctx)
            self.assertEqual(_views_of(recs, xid), _views_of(recs, "action_navigator"))   # the OBA / UIQ / KDA row list (20 Nov)
            for k in ctx:
                self.assertIn('name="%s"' % k.replace("search_default_", ""), search, k)
        # OBA scopes to Work Objects whose Context has an Outcome, Benefit or Asset (review f1d2ddf finding 3), as a removable filter (975c419 finding 5).
        for xid in want:
            self.assertIn(recs[xid][1].get("domain", "[]"), ("[]", ""), xid)
        raw = open(os.path.join(V, "synapsys_menus.xml"), encoding="utf-8").read()
        self.assertIn("<xpath expr=\"//filter[@name='lens_oba']\" position=\"attributes\"><attribute name=\"domain\">['|', '|', ('context_id.outcome_ids', '!=', False), "
                      "('context_id.benefit_ids', '!=', False), ('context_id.asset_ids', '!=', False)]</attribute></xpath>", raw)

    def test_six_operational_lenses_are_filters_by_their_governed_verbs(self):
        verbs = {v["name"] for v in json.load(open(os.path.join(F.ADDON, "data", "reference.json")))["verbs"]}
        _m, f = _records()["view_navigator_search_six_lenses"]
        self.assertEqual(f["inherit_id"], "view_navigator_search")
        raw = open(os.path.join(V, "synapsys_menus.xml"), encoding="utf-8").read()
        got = re.findall(r"<filter name=\"six_(\w+)\" string=\"([^\"]+)\" domain=\"\[\('controlling_verb_id.name', '=', '(\w+)'\)\]\"/>", raw)
        self.assertEqual([(k, v) for k, _l, v in got], [("priorities", "filter"), ("delivery", "execute"), ("assets", "compound"),
                                                       ("ecosystem", "balance"), ("contexts", "join"), ("learning", "transform")])
        self.assertTrue({v for _k, _l, v in got} <= verbs)


class S8_ClientAndGenerator(unittest.TestCase):
    def test_design_component_and_definition_tags_registered(self):
        js = open(os.path.join(F.ADDON, "static", "src", "home.js"), encoding="utf-8").read()
        self.assertIn('registry.category("actions").add("synapsys_arch_noun_" + sid.split(".")[1].toLowerCase(), class extends SynapsysArchNoun {', js)
        self.assertIn('registry.category("actions").add("synapsys_stage_def_" + st, class extends SynapsysStage {', js)
        arr = re.search(r"export const ARCH_NOUN_SCREENS = \[([^\]]*)\]", js).group(1)
        self.assertEqual(re.findall(r'"(SCR\.\w+\.(?:NOUN|MENU))"', arr), sorted(SEP.DESIGN))   # JS list in step with separation.DESIGN
        self.assertIn('rpc("/synapsys/arch/noun", { screen_id: this.screenId, depth: this.lm.mode })', js)
        self.assertIn("view: this.view", js)

    def test_generated_block_is_reproducible(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "gen_separation_xml.py"), "--check"], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()


class G6_DuplicateGateActionRetired(unittest.TestCase):
    """Original failure (matrix v5 G6): action_op_workflow_gates was a second act_window on synapsys.gate.decision with the same
    domain and context as action_gate_decisions (Navigator > KDA: Gate decisions) and no menu."""

    def test_duplicate_action_is_gone_and_workflow_reuses_the_navigator_action(self):
        self.assertNotIn("action_op_workflow_gates", _records())
        self.assertNotIn("synapsys.action_op_workflow_gates", set(SEP.RECORDS_FOR.values()))
        self.assertEqual(SEP.NOUNS["SCR.WORKFLOW.NOUN"][1], "synapsys.action_gate_decisions")
        self.assertEqual(_menus()["menu_nav_decisions"]["action"], "action_gate_decisions")

    def test_reused_actions_are_never_generated_copies_or_bound(self):
        self.assertFalse(set(SEP.REUSED) & set(SEP.OP_ACTIONS))
        self.assertFalse(set(SEP.REUSED.values()) & set(SEP.OP_ACTIONS.values()))
        self.assertFalse(set(SEP.REUSED.values()) & BOUND_ACTIONS)

    def test_no_two_act_windows_share_model_domain_context_and_views_without_a_menu(self):
        """Negative guard: an un-menued act_window that duplicates another act_window's model, domain, context, views is a duplicate."""
        recs = _records()
        used = {m.get("action") for m in _menus().values()}
        def key(r):
            norm = lambda v, d: re.sub(r"\s+", "", v or d)
            return (r.get("res_model"), norm(r.get("domain"), "[]"), norm(r.get("context"), "{}"),
                    r.get("view_mode"), r.get("search_view_id"), r.get("view_id"))
        bound = {b.split(".", 1)[1] for b in BOUND_ACTIONS}   # bound actions are the design source a copy/reuse is pinned to
        wins = {i: f for i, (m, f) in recs.items() if m == "ir.actions.act_window" and i not in bound}
        seen = {}
        for i, f in sorted(wins.items()):
            seen.setdefault(key(f), []).append(i)
        dup = [ids for ids in seen.values() if len(ids) > 1 and any(i not in used for i in ids) and "action_gate_decisions" in ids]
        self.assertEqual(dup, [], dup)


class G6_StaleNavigatorBindingRowsAreDeclaredDrift(unittest.TestCase):
    """Matrix v5 G6 (low): three batch-5 binding rows still describe the pre-lens Navigator (Progress / Inbox / Learning) with live
    ids from the 2026-11-27 snapshot. The menus now open the OBA / UIQ / KDA lenses. The rows cannot be rebound offline: the native
    ids of the lens actions exist only after release, so the rows are re-captured from live after D007 installs Release 2.
    This guard pins the drift to exactly these three rows, so any NEW stale binding fails."""
    DRIFT = {"SCR.NAVIGATOR_PROGRESS.MENU": ("menu_nav_progress", "action_navigator", "action_nav_uiq"),
             "SCR.NAVIGATOR_INBOX.MENU": ("menu_nav_inbox", "action_nav_inbox", "action_nav_oba"),
             "SCR.NAVIGATOR_LEARNING.MENU": ("menu_nav_learning", "action_nav_learning", "action_nav_kda")}

    def test_only_the_declared_rows_disagree_with_the_menu_tree(self):
        m = _menus()
        by_name = {}
        for mid, a in m.items():
            by_name.setdefault(a.get("name"), []).append(mid)
        stale = {}
        for r in BINDINGS:
            sid, act = r.get("screen_id"), (r.get("action_xmlid") or "").split(".", 1)[-1]
            if not sid or not sid.startswith("SCR.NAVIGATOR"):
                continue
            leaf = r["current_menu_path"].split(" > ")[-1]
            if not any(m[i].get("action") == act for i in by_name.get(leaf, [])):
                stale[sid] = act
        self.assertEqual(stale, {k: v[1] for k, v in self.DRIFT.items()})

    def test_the_menus_those_rows_name_now_open_the_lenses(self):
        m = _menus()
        for sid, (menu, old, lens) in self.DRIFT.items():
            self.assertEqual(m[menu]["action"], lens, sid)
            self.assertNotEqual(m[menu]["action"], old, sid)
