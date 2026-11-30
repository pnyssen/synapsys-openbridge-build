"""Form, Flow and Evolve stage pages (Phil, 2026-11-30 13:12Z): each top menu opens with a screen that defines the stage itself, then shows how it
applies to each area (Purpose, Strategy, Assets) with links to the records where the work happens. The verbs' own design (plane, grammar rows,
what a verb is made of) is NOT shown here: it lives under Architecture.

Pure: no Odoo import, no read, no write. The caller passes can_read(model) -> bool (the caller's own rights) and receives HTML.
Status: CANDIDATE. Every definition below is quoted from a named source; the area-to-link mapping is a builder PROPOSAL drawn from the V19 menus
(read-only, 2026-11-30) and needs the Steward's acceptance. Nothing here is a ruling, and three usages of Form/Flow/Evolve are still OPEN.
"""
from html import escape as _e

try:
    from . import arch_graph as G
except ImportError:                       # offline tests load this file by path, outside a package
    import arch_graph as G

STAGE_ORDER = ('form', 'flow', 'evolve')
AREA_ORDER = ('purpose', 'strategy', 'assets')
AREA_LABEL = {'purpose': 'Purpose', 'strategy': 'Strategy', 'assets': 'Assets'}
LABEL = {'enable': 'Summary', 'enhance': 'Detail', 'enrich': 'Evidence'}
DEPTHS = ('enable', 'enhance', 'enrich')

SRC_SCM = 'Service Catalogue Master Reference v1.3 s1 (as carried by the Service page)'
SRC_OVERARCH = 'ARCHITECTURE_OVERARCH_v2 rev3 s11, as summarised in SYNAPSYS_MESH_ONE_PAGE_MODEL_v0.1 s8 item 1'
SRC_ONEPAGE = 'SYNAPSYS_MESH_ONE_PAGE_MODEL_v0.1 (2026-11-07) s3, Steward dictation, CANDIDATE'
SRC_V19 = 'V19 menu tree, read-only 2026-11-30 (ir.ui.menu)'
SRC_STEWARD = 'Steward, 2026-11-30 13:33Z: six-menu architecture recovered from the 28 November discussion'

# stage -> (title, one-line definition, V19 heading, the stage's action per area as named in V19's archived cell menus)
STAGES = {
    'form': {'title': 'Form', 'operate': 'Establish and manage operating structures and resources', 'caption': 'SynapSys: definition and alignment',
             'overarch': 'Form = the cube', 'v19_heading': 'Form / SynapSys (V19 menu 1261)',
             'actions': {'purpose': 'Orient', 'strategy': 'Canonicalise', 'assets': 'Structure'}, 'v19_cells': (1270, 1271, 1272)},
    'flow': {'title': 'Flow', 'operate': 'Execute Services, Methods, workflows and delivery', 'caption': 'Disciplines: operation and movement',
             'overarch': 'Flow = disciplines D001-D010 and the delivery chain', 'v19_heading': 'Flow / Disciplines (V19 menu 1262)',
             'actions': {'purpose': 'Assure', 'strategy': 'Navigate', 'assets': 'Compose'}, 'v19_cells': (1273, 1274, 1275)},
    'evolve': {'title': 'Evolve', 'operate': 'Learn, adapt, improve and develop enduring Assets', 'caption': 'Mesh: evidence, learning and value realisation',
               'overarch': 'Evolve = the fractal and memory mesh', 'v19_heading': 'Evolve / Mesh (V19 menu 1263)',
               'actions': {'purpose': 'Activate', 'strategy': 'Transform', 'assets': 'Project'}, 'v19_cells': (1276, 1277, 1278)},
}

# stage -> area -> [(label, V20 action xmlid, V20 model, V19 lineage)]. PROPOSAL: the Steward accepts or moves rows; each row names its V19 source.
LINKS = {
    'form': {
        'purpose': [('Contexts', 'synapsys.action_op_contexts', 'synapsys.context', 'V19 Form/Contexts (menu 1229, x_ss_context_master)'),
                    ('Purposes', 'synapsys.action_op_purposes', 'synapsys.purpose', 'no V19 menu; V20 Purpose model')],
        'strategy': [('Portfolios', 'synapsys.action_op_portfolios', 'synapsys.portfolio', 'V19 Project · Assets/Benefits/Portfolios (menu 1220, x_portfolio)'),
                     ('Offerings', 'synapsys.action_op_offerings', 'synapsys.context', 'V19 Form/Offerings (menu 1176, x_offering_master)')],
        'assets': [('Partners', 'synapsys.action_op_partners', 'res.partner', 'V19 ECD/CIC partners (under archived cells 1270-1278)'),
                   ('Canonical library', 'synapsys.action_op_canonical', 'synapsys.canon', 'V19 Form/Canonical (menu 1237, x_ss_canonical_library)')],
    },
    'flow': {
        'purpose': [('Services', 'synapsys.action_op_services', 'synapsys.service', 'V19 Form/Services (menu 1234, x_service_catalogue)')],
        'strategy': [('Methods', 'synapsys.action_op_methods', 'synapsys.method', 'V19 Flow/Methods (menu 1236, x_ss_method_registry)'),
                     ('Programmes', 'synapsys.action_op_programmes', 'synapsys.programme', 'V19 Flow/Programmes (menu 1221, x_itc_program)')],
        'assets': [('Projects', 'synapsys.action_op_projects', 'project.project', 'V19 Flow/Projects (menu 1222, project.project)'),
                   ('Work Objects', 'synapsys.action_op_work_objects', 'synapsys.work.object', 'V19 Flow/Work (menu 1192, x_ss_work_object_register)')],
        # Gate decisions are approvals: worked once, in Navigator > KDA (Phil 13:33Z / 15:06Z), not repeated here.
    },
    'evolve': {
        'purpose': [('Outcomes', 'synapsys.action_op_outcomes', 'synapsys.outcome', 'V19 Flow/Outcomes (menu 1227, x_portfolio_outcome)'),
                    ('Signals', 'synapsys.action_op_signals_all', 'synapsys.signal', 'V19 Flow/Inbox (menu 1193, x_ss_org_evidence)'),
                    ('Value / Kinematics / Fractal by Context', 'synapsys.action_vkf', 'synapsys.context', 'no V19 menu; V20 per-Context value read-out (moved from Architecture, v5)')],
        'strategy': [('Method learning', 'synapsys.action_method_learning', 'synapsys.learning', 'V19 Evolve/Learning (menu 1170, x_ss_method_learning) = V20 synapsys.learning'),
                     ('Learning (Evolve fractals)', 'synapsys.action_learning', 'synapsys.fractal', 'no V19 menu; V20 Fractal records at the Evolve position'),
                     ('Fractal records', 'synapsys.action_vkf_fractal', 'synapsys.fractal', 'no V19 menu; V20 Fractal records at every position, by Context'),
                     ('Patterns', 'synapsys.action_op_patterns', 'synapsys.pattern', 'V19 Form/Patterns (menu 1235, x_ss_pattern_register)'),
                     ('Playing to Win events', 'synapsys.action_op_ptw', 'synapsys.ptw.event', 'V19 Flow/Playing to Win Events (menu 1429)')],
        'assets': [('Benefits', 'synapsys.action_op_benefits', 'synapsys.benefit', 'V19 Evolve/Benefits (menu 1243, x_ss_benefit_register)'),
                   ('Assets', 'synapsys.action_op_assets', 'synapsys.asset', 'V19 Evolve/Assets (menu 514, x_ss_asset_register)'),
                   ('Benefit–Asset links', 'synapsys.action_op_links', 'synapsys.oba.link', 'no V19 menu; V20 OBA link'),
                   ('Valuations and attribution', 'synapsys.action_valuations', 'synapsys.valuation', 'no V19 menu; V20 valuation (moved from Architecture, v5)')],
    },
}

# Each link's own action domain, copied from the action record (pinned against the XML by test R11), so a count matches what the link opens.
DOMAINS = {'synapsys.action_op_offerings': [('kind', '=', 'K-6')], 'synapsys.action_op_partners': [('is_company', '=', True)],
           'synapsys.action_op_projects': [('synapsys_context_id', '!=', False)], 'synapsys.action_learning': [('ffe_position', '=', 'evolve')],
}

# The operating journey (Steward, 2026-11-30): the resolver's own chain, each step opening the screen where its records are worked.
JOURNEY_ACTION = {'synapsys.context': 'synapsys.action_op_contexts', 'synapsys.purpose': 'synapsys.action_op_purposes',
                  'synapsys.strategy': 'synapsys.action_op_strategy_records', 'synapsys.service': 'synapsys.action_op_services',
                  'synapsys.method': 'synapsys.action_op_methods', 'synapsys.work.object': 'synapsys.action_op_work_objects',
                  'synapsys.outcome': 'synapsys.action_op_outcomes', 'synapsys.benefit': 'synapsys.action_op_benefits',
                  'synapsys.asset': 'synapsys.action_op_assets'}

OPEN_ITEMS = (
    'Three usages of Form / Flow / Evolve exist (one-page model s8 item 1): the cube reading, the nine-action reading and the Govern / Deliver / '
    'Realise Value grouping. This page uses the stage-by-area reading Phil asked for on 2026-11-30; it does not rule between them.',
    'The area-to-link mapping is a builder proposal from the V19 menus; the Steward accepts or moves each row.',
)

STYLE = ('<style>.syn-st{max-width:1100px;margin:0 auto;padding:16px 16px 48px;color:#1f2933;position:relative;box-sizing:border-box}'
         '.syn-st h1{font-size:22px;margin:0 220px 2px 0}.syn-st .cap{color:#52606d;margin:0 0 8px}.syn-st .def{font-size:15px;margin:0 0 14px}'
         '.syn-st .areas{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}'
         '.syn-st .area{border:1px solid #e4e7eb;border-radius:10px;padding:12px 14px;background:#fff}.syn-st .area h2{font-size:16px;margin:0 0 2px}'
         '.syn-st .act{color:#7b8794;font-size:12px;margin:0 0 8px}.syn-st ul{list-style:none;margin:0;padding:0}.syn-st li{margin:4px 0}'
         '.syn-st li a{color:#714b67;text-decoration:none}.syn-st li a:hover{text-decoration:underline}.syn-st .lin{display:block;color:#7b8794;font-size:11px}'
         '.syn-st .nt{color:#7b8794;font-size:11px;margin:12px 0 0}.syn-st .ct{color:#7b8794;font-size:12px}'
         '.syn-st .jr{display:flex;flex-wrap:wrap;gap:4px 0;list-style:none;margin:0 0 14px;padding:0;font-size:13px}.syn-st .jr li{margin:0}'
         '.syn-st .jr li+li::before{content:"\\2192";color:#9aa5b1;margin:0 8px}.syn-st .src{color:#52606d;font-size:12px}'
         '.syn-detail{position:absolute;top:8px;right:16px;display:inline-flex;border:1px solid #cbd2d9;border-radius:6px;overflow:hidden}'
         '.syn-detail button{min-height:26px;padding:0 10px;border:0;border-left:1px solid #e4e7eb;background:#fff;color:#52606d;cursor:pointer;font:inherit;font-size:12px}'
         '.syn-detail button:first-child{border-left:0}.syn-detail button[aria-pressed="true"]{background:#f0e9ee;color:#714b67;font-weight:600}'
         '.syn-detail button:focus-visible{outline:2px solid #1d4ed8;outline-offset:-2px}'
         '@media (max-width:700px){.syn-st .areas{grid-template-columns:minmax(0,1fr)}.syn-detail{position:static;float:right;margin:0 0 6px 8px}.syn-st h1{margin-right:0}}'
         '</style>')


def detail_tabs(depth):
    b = ''.join('<button type="button" data-mode="%s" aria-pressed="%s">%s</button>' % (d, 'true' if d == depth else 'false', LABEL[d]) for d in DEPTHS)
    return '<div class="syn-detail" role="group" aria-label="Detail level" data-control="detail">%s</div>' % b


def href(xmlid):
    return '/odoo/action-%s' % xmlid


def _state(count, model, xmlid=None):
    """The resolver's record states (arch_graph.record_state): a zero is never called EMPTY, because it may be restriction.
    count(model, domain) is called with the link's own action domain, so the number matches the list the link opens."""
    n = count(model, DOMAINS.get(xmlid, [])) if count else None
    return G.record_state(model, {model: n} if n is not None else {}, set()), n


VIEWS = ('operate', 'architecture')  # Phil 2026-11-30 15:04Z: operating screens show records; the design of the stage lives only under Architecture


def page_model(stage, depth, can_read, count=None, view='operate'):
    """The stage page as data. view 'operate' (Form / Flow / Evolve menus): the stage's operating definition and the records to work, no design.
    view 'architecture' (Architecture > Form / Flow / Evolve > Definition): the design of the stage, no record links or counts. REFUSED for an unknown stage or depth. Links whose model the caller cannot read are left out and counted.
    count(model, domain) -> int or None is the caller's own-rights record count (None: not shown). The controller passes a counter only to
    the Steward until Collaborator row scope is complete (F-5), so no cross-Context total reaches a Collaborator."""
    if stage not in STAGES:
        return {'result': 'REFUSED', 'reason': 'UNKNOWN_STAGE'}
    if depth not in DEPTHS:
        return {'result': 'REFUSED', 'reason': 'UNKNOWN_DEPTH'}
    if view not in VIEWS:
        return {'result': 'REFUSED', 'reason': 'UNKNOWN_VIEW'}
    st = STAGES[stage]
    if view == 'architecture':
        acts = ', '.join(st['actions'][a] for a in AREA_ORDER)
        return {'result': 'OK', 'view': view, 'stage': stage, 'depth': depth, 'title': st['title'], 'operate': st['operate'], 'caption': st['caption'],
                'definition': '%s. Applied to Purpose, Strategy and Assets through %s.' % (st['caption'], acts),
                'areas': [{'area': a, 'label': AREA_LABEL[a], 'action': st['actions'][a], 'links': []} for a in AREA_ORDER],
                'journey': [], 'hidden_links': 0, 'writes': 0}
    areas, hidden = [], 0
    for a in AREA_ORDER:
        rows = []
        for label, xmlid, model, lineage in LINKS[stage][a]:
            if can_read(model):
                state, n = _state(count, model, xmlid)
                rows.append({'label': label, 'xmlid': xmlid, 'model': model, 'lineage': lineage, 'state': state, 'count': n})
            else:
                hidden += 1
        areas.append({'area': a, 'label': AREA_LABEL[a], 'action': st['actions'][a], 'links': rows})
    journey = []
    if stage == 'flow':
        for name, model, _how in G.CHAIN:
            if can_read(model):
                state, n = _state(count, model, JOURNEY_ACTION[model])
                journey.append({'step': name, 'model': model, 'xmlid': JOURNEY_ACTION[model], 'state': state, 'count': n})
            else:
                journey.append({'step': name, 'model': model, 'xmlid': None, 'state': 'RESTRICTED', 'count': None})
    acts = ', '.join(st['actions'][a] for a in AREA_ORDER)
    definition = '%s. Applied to Purpose, Strategy and Assets through %s.' % (st['caption'], acts)  # both parts sourced: SRC_SCM and SRC_V19 / SRC_ONEPAGE
    return {'result': 'OK', 'view': view, 'stage': stage, 'depth': depth, 'title': st['title'], 'operate': st['operate'], 'caption': st['caption'],
            'definition': definition, 'areas': areas, 'journey': journey, 'hidden_links': hidden, 'writes': 0}


STATE_TEXT = {'REAL_ACTOR_VISIBLE': '%d', 'UNOBSERVED_ZERO_VISIBLE': 'none visible to you', 'NOT_TESTED': '', 'RESTRICTED': 'restricted'}


def _count_text(state, n):
    t = STATE_TEXT.get(state, state)
    return (t % n) if '%d' in t else t


def render(m):
    if not isinstance(m, dict) or m.get('result') != 'OK':
        why = (m or {}).get('reason', 'UNKNOWN') if isinstance(m, dict) else 'UNKNOWN'
        return STYLE + '<div class="syn-st"><p>Not available: %s.</p></div>' % _e(str(why))
    return render_architecture(m) if m.get('view') == 'architecture' else render_operate(m)


def render_operate(m):
    """Operating page: records only. Summary: the registers to work, with counts, and the operating journey (Flow). Detail: adds where each
    register's records came from (V19 lineage). Evidence: adds the source of the operating definition. No architecture definition, readings or
    design status here."""
    d = m['depth']
    h = STYLE + '<div class="syn-st" data-page="stage" data-view="operate" data-stage="%s" data-depth="%s">' % (_e(m['stage']), _e(d)) + detail_tabs(d)
    h += '<h1>%s</h1><p class="def" data-slot="operate">%s.</p>' % (_e(m['title']), _e(m['operate']))
    if m.get('journey'):
        h += '<ol class="jr" data-slot="journey" aria-label="Operating journey">'
        for j in m['journey']:
            c = _count_text(j['state'], j['count'])
            c = ' <span class="ct" data-state="%s">%s</span>' % (_e(j['state']), _e(c)) if c else ''
            if j['xmlid']:
                h += '<li><a href="%s" data-xmlid="%s">%s</a>%s</li>' % (_e(href(j['xmlid'])), _e(j['xmlid']), _e(j['step']), c)
            else:
                h += '<li>%s%s</li>' % (_e(j['step']), c)
        h += '</ol>'
    h += '<div class="areas" data-slot="areas">'
    for a in m['areas']:
        h += '<section class="area" data-area="%s"><h2>%s</h2><ul>' % (_e(a['area']), _e(a['label']))
        for r in a['links']:
            lin = '<span class="lin">%s</span>' % _e(r['lineage']) if d in ('enhance', 'enrich') else ''
            c = _count_text(r.get('state'), r.get('count'))
            c = ' <span class="ct" data-state="%s">%s</span>' % (_e(r.get('state')), _e(c)) if c else ''
            h += '<li><a href="%s" data-xmlid="%s">%s</a>%s%s</li>' % (_e(href(r['xmlid'])), _e(r['xmlid']), _e(r['label']), c, lin)
        if not a['links']:
            h += '<li class="lin">No records here that you can open.</li>'
        h += '</ul></section>'
    h += '</div>'
    if d == 'enrich':
        h += '<p class="src" data-slot="operate-source">Operating definition: %s.</p>' % _e(SRC_STEWARD)
    if m['hidden_links']:
        h += '<p class="nt">%d link(s) left out: your role cannot read those records.</p>' % m['hidden_links']
    return h + '</div>'


def render_architecture(m):
    """Architecture page: the design of the stage, no records. Summary: definition. Detail: adds the reading and each area's control action.
    Evidence: adds sources, V19 cells, what is still open and the design status."""
    st, d = STAGES[m['stage']], m['depth']
    h = STYLE + '<div class="syn-st" data-page="stage" data-view="architecture" data-stage="%s" data-depth="%s">' % (_e(m['stage']), _e(d)) + detail_tabs(d)
    h += '<h1>%s: definition</h1><p class="def" data-slot="definition">%s</p>' % (_e(m['title']), _e(m['definition']))
    h += '<p class="cap" data-slot="operate">In operation: %s.</p>' % _e(m['operate'])
    if d in ('enhance', 'enrich'):
        h += '<p class="cap" data-slot="readings">Architecture reading: %s. The control actions of this stage are %s.</p>' % (
            _e(st['overarch']), _e(', '.join(st['actions'][a] for a in AREA_ORDER)))
        h += '<div class="areas" data-slot="areas">'
        for a in m['areas']:
            h += '<section class="area" data-area="%s"><h2>%s</h2><p class="act">Action: %s (CANDIDATE reading of V19 cells)</p></section>' % (
                _e(a['area']), _e(a['label']), _e(a['action']))
        h += '</div>'
    if d == 'enrich':
        h += '<div data-slot="sources"><p class="src">Sources: %s; %s; %s (%s); %s; %s (cells %s).</p>' % (
            _e(SRC_STEWARD), _e(SRC_SCM), _e(SRC_OVERARCH), _e(st['overarch']), _e(SRC_ONEPAGE), _e(SRC_V19), _e(', '.join(str(x) for x in st['v19_cells'])))
        h += '<p class="src">What is still open:</p><ul>%s</ul></div>' % ''.join('<li>%s</li>' % _e(x) for x in OPEN_ITEMS)
        h += '<p class="nt">CANDIDATE structure. Presentation only: this page changes no data, kind, PPV, approval or right.</p>'
    return h + '</div>'


def check_links(action_xmlids):
    """Every link must point at an action that exists in the module (offline test helper)."""
    return sorted(({x for s in LINKS.values() for a in s.values() for _, x, _, _ in a} | set(JOURNEY_ACTION.values())) - set(action_xmlids))
