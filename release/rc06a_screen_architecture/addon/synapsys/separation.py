"""Design versus records (Phil, 2026-11-30 15:04Z and 15:06Z). Pure: no Odoo import, no writes.

Architecture holds the design of each noun: its definition, format and relationships, and no record list. The operating menus (Navigator,
Strategies, Form, Flow, Evolve) hold the records, with no design panel. Each bound noun keeps its native window action and screen binding; its
Architecture menu now opens a design-only page (client action tagged 'synapsys_arch_noun_<noun>', one tag per screen, no component props on
live V20), and its records open through a
records-only copy of the same action ('action_op_*': same model, views, domain and context, not bound, so no design panel appears on it)."""

ARCH_TAG_PREFIX = 'synapsys_arch_noun_'


def arch_tag(screen_id):
    """'SCR.SERVICE.NOUN' -> 'synapsys_arch_noun_service'. The client registers one subclass per tag (static/src/home.js ARCH_NOUN_SCREENS)."""
    return ARCH_TAG_PREFIX + screen_id.split('.')[1].lower()
RECORDS_SUFFIX = '<h2 class="syn-records" data-slot="records">Records</h2></div>'

# screen id: (Architecture menu xmlid, records-only action xmlid or None, where the records are worked)
# None: the noun has no record model in this module (its registry entry is in synapsys_mesh); the design page says so instead of linking.
NOUNS = {
    'SCR.PURPOSE.NOUN': ('synapsys.menu_n_purpose', 'synapsys.action_op_purposes', 'Form > Purpose > Purposes'),
    'SCR.STRATEGY.NOUN': ('synapsys.menu_n_strategy', 'synapsys.action_op_strategy_records', 'Strategies (the lens shows grouped Strategies; this opens all)'),
    'SCR.PORTFOLIO.NOUN': ('synapsys.menu_n_portfolio', 'synapsys.action_op_portfolios', 'Form > Strategy > Portfolios'),
    'SCR.CONTEXT.NOUN': ('synapsys.menu_n_context', 'synapsys.action_op_contexts', 'Form > Purpose > Contexts'),
    'SCR.OFFERING.NOUN': ('synapsys.menu_n_offering', 'synapsys.action_op_offerings', 'Form > Strategy > Offerings'),
    'SCR.CAPABILITY.NOUN': ('synapsys.menu_n_capability', None, 'no record model yet: the Mesh registry entry carries the gap'),
    # Chain, Shape, Domain and Industry records are themselves definitions (value chains, kinematic shapes, governance domains, industry
    # offerings), so they have no operating menu: the design page opens their definition records, and says so.
    'SCR.CHAIN.NOUN': ('synapsys.menu_n_chain', 'synapsys.action_op_chains', 'no operating menu: Chain records are definitions'),
    'SCR.SHAPE.NOUN': ('synapsys.menu_n_shape', 'synapsys.action_op_modes', 'no operating menu: Shape records are definitions'),
    'SCR.DOMAIN.NOUN': ('synapsys.menu_n_domain', 'synapsys.action_op_governance', 'no operating menu: Domain records are definitions'),
    'SCR.CANONICAL.NOUN': ('synapsys.menu_n_canonical', 'synapsys.action_op_canonical', 'Form > Assets > Canonical library'),
    'SCR.INDUSTRY.NOUN': ('synapsys.menu_n_industry', 'synapsys.action_op_industry', 'no operating menu: Industry records are definitions'),
    'SCR.PARTNER.NOUN': ('synapsys.menu_n_partner', 'synapsys.action_op_partners', 'Form > Assets > Partners'),
    'SCR.PROGRAMME.NOUN': ('synapsys.menu_n_programme', 'synapsys.action_op_programmes', 'Flow > Strategy > Programmes'),
    'SCR.PROJECT.NOUN': ('synapsys.menu_n_project', 'synapsys.action_op_projects', 'Flow > Assets > Projects'),
    'SCR.SERVICE.NOUN': ('synapsys.menu_n_service', 'synapsys.action_op_services', 'Flow > Purpose > Services'),
    'SCR.WORKFLOW.NOUN': ('synapsys.menu_n_workflow', 'synapsys.action_gate_decisions', 'Navigator > KDA: Gate decisions'),
    'SCR.METHOD.NOUN': ('synapsys.menu_n_method', 'synapsys.action_op_methods', 'Flow > Strategy > Methods'),
    'SCR.PRODUCT.NOUN': ('synapsys.menu_n_product', None, 'no record model yet: the Mesh registry entry carries the gap'),
    'SCR.WORK.NOUN': ('synapsys.menu_n_work', 'synapsys.action_op_work_objects', 'Flow > Assets > Work Objects'),
    'SCR.OUTCOME.NOUN': ('synapsys.menu_n_outcome', 'synapsys.action_op_outcomes', 'Evolve > Purpose > Outcomes'),
    'SCR.BENEFIT.NOUN': ('synapsys.menu_n_benefit', 'synapsys.action_op_benefits', 'Evolve > Assets > Benefits'),
    'SCR.ASSET.NOUN': ('synapsys.menu_n_asset', 'synapsys.action_op_assets', 'Evolve > Assets > Assets'),
    'SCR.PATTERN.NOUN': ('synapsys.menu_n_pattern', 'synapsys.action_op_patterns', 'Evolve > Strategy > Patterns'),
    'SCR.FRACTAL.NOUN': ('synapsys.menu_n_fractal', 'synapsys.action_op_fractal', 'Evolve > Strategy > Fractal records'),
    'SCR.SIGNAL.NOUN': ('synapsys.menu_n_signal', 'synapsys.action_op_signals_all', 'Evolve > Purpose > Signals'),
    'SCR.CHANGE.NOUN': ('synapsys.menu_n_change', None, 'no record model yet: the Mesh registry entry carries the gap'),
    'SCR.MARKET.NOUN': ('synapsys.menu_n_market', 'synapsys.action_op_ptw', 'Evolve > Strategy > Playing to Win events'),
}

# Bound action xmlid -> its records-only copy. The copy carries the same res_model, view_mode, domain and context (pinned by test).
OP_ACTIONS = {
    'synapsys.action_purposes': 'synapsys.action_op_purposes', 'synapsys.action_strategy_lens': 'synapsys.action_op_strategies',
    'synapsys.action_strategies': 'synapsys.action_op_strategy_records',
    'synapsys.action_portfolios': 'synapsys.action_op_portfolios', 'synapsys.action_contexts': 'synapsys.action_op_contexts',
    'synapsys.action_offerings': 'synapsys.action_op_offerings', 'synapsys.action_chains': 'synapsys.action_op_chains',
    'synapsys.action_modes': 'synapsys.action_op_modes', 'synapsys.action_governance': 'synapsys.action_op_governance',
    'synapsys.action_canonical': 'synapsys.action_op_canonical', 'synapsys.action_industry': 'synapsys.action_op_industry',
    'synapsys.action_partners': 'synapsys.action_op_partners', 'synapsys.action_programmes': 'synapsys.action_op_programmes',
    'synapsys.action_projects': 'synapsys.action_op_projects', 'synapsys.action_services': 'synapsys.action_op_services',
    'synapsys.action_methods': 'synapsys.action_op_methods',
    'synapsys.action_work_objects': 'synapsys.action_op_work_objects', 'synapsys.action_outcomes': 'synapsys.action_op_outcomes',
    'synapsys.action_benefits': 'synapsys.action_op_benefits', 'synapsys.action_assets': 'synapsys.action_op_assets',
    'synapsys.action_patterns': 'synapsys.action_op_patterns', 'synapsys.action_fractal': 'synapsys.action_op_fractal',
    'synapsys.action_signals_all': 'synapsys.action_op_signals_all', 'synapsys.action_ptw': 'synapsys.action_op_ptw',
    'synapsys.action_links': 'synapsys.action_op_links',
}


# Bound action xmlid -> an EXISTING operating action reused as its records action (no generated copy). Same res_model, view_mode,
# domain and context (pinned by test). Retires the duplicate action_op_workflow_gates (screen purpose matrix v5, G6, 2026-12-01).
REUSED = {
    'synapsys.action_workflow_gates': 'synapsys.action_gate_decisions',
}
RECORDS_FOR = {**OP_ACTIONS, **REUSED}


# Bound Architecture screens that are not nouns but still mixed design and records (screen purpose matrix v5, 2026-12-01).
REGISTERS = {
    'SCR.MESH_BENEFIT_ASSET_LINKS.MENU': ('synapsys.menu_m_links', 'synapsys.action_op_links', 'Evolve > Assets > Benefit–Asset links'),
}
DESIGN = {**NOUNS, **REGISTERS}   # every screen the design-only route serves


def _e(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def records_line(screen_id):
    """What replaces the 'Records' heading on a design-only page: where the records are worked, never the records themselves."""
    _menu, op, where = DESIGN[screen_id]
    if op and where.startswith('no operating menu'):
        return ('<p class="nt syn-records-link" data-slot="records-link">%s: <a href="/odoo/action-%s" data-xmlid="%s">open the definition records</a>.</p></div>'
                % (_e(where[0].upper() + where[1:]), _e(op), _e(op)))
    if op:
        return ('<p class="nt syn-records-link" data-slot="records-link">Records are worked in %s: '
                '<a href="/odoo/action-%s" data-xmlid="%s">open the records</a>.</p></div>' % (_e(where), _e(op), _e(op)))
    return '<p class="nt syn-records-link" data-slot="records-link">Records: %s.</p></div>' % _e(where)


def design_only(html, screen_id):
    """Turn a bound noun page into its design-only Architecture page. Fails closed (empty) if the page does not end as expected."""
    if screen_id not in DESIGN or not isinstance(html, str) or not html.endswith(RECORDS_SUFFIX):
        return ''
    return html[: -len(RECORDS_SUFFIX)] + records_line(screen_id)
