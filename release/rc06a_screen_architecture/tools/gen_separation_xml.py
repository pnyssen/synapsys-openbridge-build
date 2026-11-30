"""Generate the design-versus-records block of views/synapsys_menus.xml (Phil, 2026-11-30 15:04Z / 15:06Z). Deterministic.
For each bound noun action: a records-only copy (same res_model, view_mode, domain, context and views; not bound, so no design panel).
For each noun's Architecture menu: a client action 'synapsys_arch_noun' naming its screen id (design only).
For the Navigator: three lens actions (OBA, UIQ, KDA) on the ranked Work Object list, and the six operational lenses of the 13 Nov
Navigator Six-Lens artifact as search filters by each lens's governed verb.
Run: python3 tools/gen_separation_xml.py [--check]"""
import os, sys, xml.etree.ElementTree as ET
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ADDON = os.path.join(ROOT, "addon", "synapsys")
sys.path.insert(0, ADDON)
import separation as sep  # noqa: E402
MENUS = os.path.join(ADDON, "views", "synapsys_menus.xml")
BEGIN = "<!-- BEGIN generated: design versus records (tools/gen_separation_xml.py) -->\n"
END = "<!-- END generated: design versus records -->\n"
SOURCES = ("views/synapsys_views.xml", "views/synapsys_screens.xml")
OBA_DOMAIN = "['|', '|', ('context_id.outcome_ids', '!=', False), ('context_id.benefit_ids', '!=', False), ('context_id.asset_ids', '!=', False)]"
NAV_LENSES = (  # (xmlid, name, domain, context): the three ruled Navigator lenses (Steward 20 Nov 07:33) on the one ranked list.
    # OBA scopes each Context to its Outcomes, Benefits and Assets: work in Contexts holding any of the three, grouped by Context (O, B, A columns).
    # The scope is the Value (OBA) filter, switched on and removable like UIQ and KDA (review 975c419 finding 5); Outcomes are added to it below.
    ("action_nav_oba", "OBA: Value scope", None, "{'search_default_lens_oba': 1, 'search_default_by_context': 1}"),
    ("action_nav_uiq", "UIQ: Priorities", None, "{'search_default_lens_uiq': 1}"),
    ("action_nav_kda", "KDA: Approvals", None, "{'search_default_lens_kda': 1}"),
)
SIX = (  # Navigator Six-Lens artifact (13 Nov): lens and its verb, all six among the governed 27
    ("priorities", "Priorities (filter)", "filter"), ("delivery", "Delivery (execute)", "execute"), ("assets", "Assets (compound)", "compound"),
    ("ecosystem", "Ecosystem (balance)", "balance"), ("contexts", "Contexts (join)", "join"), ("learning", "Learning (transform)", "transform"),
)


def sources():
    acts, views = {}, {}
    for rel in SOURCES:
        for r in ET.parse(os.path.join(ADDON, rel)).getroot().iter("record"):
            if r.get("model") == "ir.actions.act_window":
                d = acts.setdefault(r.get("id"), {})
                for f in r.findall("field"):
                    d[f.get("name")] = f.get("ref") or f.text or ""
            elif r.get("model") == "ir.actions.act_window.view":
                f = {x.get("name"): (x.get("ref") or x.get("eval") or x.text) for x in r.findall("field")}
                views.setdefault(f["act_window_id"], []).append(f)
    return acts, views


def x(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def copy_action(new_id, name, a, views, context=None, domain=None):
    out = '<record id="%s" model="ir.actions.act_window"><field name="name">%s</field><field name="res_model">%s</field>' % (new_id, x(name), a["res_model"])
    out += '<field name="view_mode">%s</field><field name="domain">%s</field><field name="context">%s</field>' % (
        a["view_mode"], x(domain if domain is not None else (a.get("domain") or "[]")), x(context if context is not None else (a.get("context") or "{}")))
    if a.get("search_view_id"):
        out += '<field name="search_view_id" ref="%s"/>' % a["search_view_id"]
    vs = sorted(views, key=lambda v: int(v.get("sequence") or 0))
    if vs:
        out += '<field name="view_ids" eval="[(5, 0, 0)%s]"/>' % "".join(
            ", (0, 0, {'sequence': %s, 'view_mode': '%s', 'view_id': ref('%s')})" % (v["sequence"], v["view_mode"], v["view_id"]) for v in vs)
    return out + "</record>\n"


def build():
    acts, views = sources()
    out = BEGIN
    out += "<!-- Records-only copies: the operating menus open these, so no design panel appears over the records. -->\n"
    for src, op in sorted(sep.OP_ACTIONS.items(), key=lambda kv: kv[1]):
        sid, oid = src.split(".", 1)[1], op.split(".", 1)[1]
        out += copy_action(oid, acts[sid]["name"], acts[sid], views.get(sid, []))
    out += "<!-- Design-only Architecture pages: one client action per noun; its tag names the screen. -->\n"
    for screen_id in sorted(sep.DESIGN):
        aid = "action_arch_" + screen_id.split(".")[1].lower()
        out += ('<record id="%s" model="ir.actions.client"><field name="name">%s: design</field><field name="tag">%s</field></record>\n'
                % (aid, screen_id.split(".")[1].replace("_", " ").title(), sep.arch_tag(screen_id)))
    out += "<!-- Navigator lenses (Steward 20 Nov 07:33: Value OBA, Prioritisation UIQ, Approvals KDA). UIQ orders; it never permits. -->\n"
    nav = acts["action_navigator"]
    for xid, name, dom, ctx in NAV_LENSES:
        out += copy_action(xid, name, nav, views.get("action_navigator", []), ctx, dom)
    out += ('<record id="view_navigator_search_six_lenses" model="ir.ui.view"><field name="name">synapsys.work.object.navigator.search.six</field>'
            '<field name="model">synapsys.work.object</field><field name="inherit_id" ref="view_navigator_search"/><field name="arch" type="xml">'
            '<xpath expr="//filter[@name=\'lens_oba\']" position="attributes"><attribute name="domain">%s</attribute></xpath>'
            '<xpath expr="//filter[@name=\'lens_kda\']" position="after"><separator/>') % x(OBA_DOMAIN)
    for key, label, verb in SIX:
        out += '<filter name="six_%s" string="%s" domain="[(\'controlling_verb_id.name\', \'=\', \'%s\')]"/>' % (key, x(label), verb)
    out += "</xpath></field></record>\n"
    return out + END


def apply(text):
    gen = build()
    if BEGIN in text:
        i, j = text.index(BEGIN), text.index(END) + len(END)
        return text[:i] + gen + text[j:]
    anchor = '<menuitem id="menu_root"'
    i = text.index(anchor)
    return text[:i] + gen + text[i:]


if __name__ == "__main__":
    cur = open(MENUS, encoding="utf-8").read()
    new = apply(cur)
    if "--check" in sys.argv:
        sys.exit(0 if new == cur else 1)
    open(MENUS, "w", encoding="utf-8").write(new)
    print(MENUS, len(new.encode()))
