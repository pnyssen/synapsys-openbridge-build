"""Design versus records (Phil, 2026-11-30 15:04Z and 15:06Z). Pure: no Odoo import, no writes.

Architecture holds the design of each noun: its definition, format and relationships, and no record list. The operating menus (Navigator,
Strategies, Form, Flow, Evolve) hold the records, with no design panel. Each bound noun keeps its native window action and screen binding; its
Architecture menu now opens a design-only page (client action 'synapsys_arch_noun' naming the screen id), and its records open through a
records-only copy of the same action ('action_op_*': same model, views, domain and context, not bound, so no design panel appears on it)."""

ARCH_TAG = 'synapsys_arch_noun'
CTX_KEY = 'synapsys_screen_id'
RECORDS_SUFFIX = '<h2 class="syn-records" data-slot="records">Records</h2></div>'

# screen id: (Architecture menu xmlid, records-only action xmlid or None, where the records are worked)
# None: the noun has no record model in this module (its registry entry is in synapsys_mesh); the design page says so instead of linking.
NOUNS = {
    'SCR.PURPOSE.NOUN': ('synapsys.menu_n_purpose', 'synapsys.action_op_purposes', 'Form > Purpose > Purposes'),
    'SCR.STRATEGY.NOUN': ('synapsys.menu_n_strategy', 'synapsys.action_op_strategies', 'Strategies'),
    'SCR.PORTFOLIO.NOUN': ('synapsys.menu_n_portfolio', 'synapsys.action_op_portfolios', 'Form > Strategy > Portfolios'),
    'SCR.CONTEXT.NOUN': ('synapsys.menu_n_context', 'synapsys.action_op_contexts', 'Form > Purpose > Contexts'),
    'SCR.OFFERING.NOUN': ('synapsys.menu_n_offering', 'synapsys.action_op_offerings', 'Form > Strategy > Offerings'),
    'SCR.CAPABILITY.NOUN': ('synapsys.menu_n_capability', None, 'no record model yet: the Mesh registry entry carries the gap'),
    'SCR.CHAIN.NOUN': ('synapsys.menu_n_chain', 'synapsys.action_op_chains', 'Architecture > Value > Chain records'),
    'SCR.SHAPE.NOUN': ('synapsys.menu_n_shape', 'synapsys.action_op_modes', 'Architecture > Kinematics > Shape records'),
    'SCR.DOMAIN.NOUN': ('synapsys.menu_n_domain', 'synapsys.action_op_governance', 'Architecture > Form > Domain records'),
    'SCR.CANONICAL.NOUN': ('synapsys.menu_n_canonical', 'synapsys.action_op_canonical', 'Form > Assets > Canonical library'),
    'SCR.INDUSTRY.NOUN': ('synapsys.menu_n_industry', 'synapsys.action_op_industry', 'Architecture > Form > Industry records'),
    'SCR.PARTNER.NOUN': ('synapsys.menu_n_partner', 'synapsys.action_op_partners', 'Form > Assets > Partners'),
    'SCR.PROGRAMME.NOUN': ('synapsys.menu_n_programme', 'synapsys.action_op_programmes', 'Flow > Strategy > Programmes'),
    'SCR.PROJECT.NOUN': ('synapsys.menu_n_project', 'synapsys.action_op_projects', 'Flow > Assets > Projects'),
    'SCR.SERVICE.NOUN': ('synapsys.menu_n_service', 'synapsys.action_op_services', 'Flow > Purpose > Services'),
    'SCR.WORKFLOW.NOUN': ('synapsys.menu_n_workflow', 'synapsys.action_op_workflow_gates', 'Flow > Assets > Gate decisions'),
    'SCR.METHOD.NOUN': ('synapsys.menu_n_method', 'synapsys.action_op_methods', 'Flow > Strategy > Methods'),
    'SCR.PRODUCT.NOUN': ('synapsys.menu_n_product', None, 'no record model yet: the Mesh registry entry carries the gap'),
    'SCR.WORK.NOUN': ('synapsys.menu_n_work', 'synapsys.action_op_work_objects', 'Flow > Assets > Work Objects'),
    'SCR.OUTCOME.NOUN': ('synapsys.menu_n_outcome', 'synapsys.action_op_outcomes', 'Evolve > Purpose > Outcomes'),
    'SCR.BENEFIT.NOUN': ('synapsys.menu_n_benefit', 'synapsys.action_op_benefits', 'Evolve > Assets > Benefits'),
    'SCR.ASSET.NOUN': ('synapsys.menu_n_asset', 'synapsys.action_op_assets', 'Evolve > Assets > Assets'),
    'SCR.PATTERN.NOUN': ('synapsys.menu_n_pattern', 'synapsys.action_op_patterns', 'Evolve > Strategy > Patterns'),
    'SCR.FRACTAL.NOUN': ('synapsys.menu_n_fractal', 'synapsys.action_op_fractal', 'Architecture > Fractals > Fractal records'),
    'SCR.SIGNAL.NOUN': ('synapsys.menu_n_signal', 'synapsys.action_op_signals_all', 'Evolve > Purpose > Signals'),
    'SCR.CHANGE.NOUN': ('synapsys.menu_n_change', None, 'no record model yet: the Mesh registry entry carries the gap'),
    'SCR.MARKET.NOUN': ('synapsys.menu_n_market', 'synapsys.action_op_ptw', 'Evolve > Strategy > Playing to Win events'),
}

# Bound action xmlid -> its records-only copy. The copy carries the same res_model, view_mode, domain and context (pinned by test).
OP_ACTIONS = {
    'synapsys.action_purposes': 'synapsys.action_op_purposes', 'synapsys.action_strategy_lens': 'synapsys.action_op_strategies',
    'synapsys.action_portfolios': 'synapsys.action_op_portfolios', 'synapsys.action_contexts': 'synapsys.action_op_contexts',
    'synapsys.action_offerings': 'synapsys.action_op_offerings', 'synapsys.action_chains': 'synapsys.action_op_chains',
    'synapsys.action_modes': 'synapsys.action_op_modes', 'synapsys.action_governance': 'synapsys.action_op_governance',
    'synapsys.action_canonical': 'synapsys.action_op_canonical', 'synapsys.action_industry': 'synapsys.action_op_industry',
    'synapsys.action_partners': 'synapsys.action_op_partners', 'synapsys.action_programmes': 'synapsys.action_op_programmes',
    'synapsys.action_projects': 'synapsys.action_op_projects', 'synapsys.action_services': 'synapsys.action_op_services',
    'synapsys.action_workflow_gates': 'synapsys.action_op_workflow_gates', 'synapsys.action_methods': 'synapsys.action_op_methods',
    'synapsys.action_work_objects': 'synapsys.action_op_work_objects', 'synapsys.action_outcomes': 'synapsys.action_op_outcomes',
    'synapsys.action_benefits': 'synapsys.action_op_benefits', 'synapsys.action_assets': 'synapsys.action_op_assets',
    'synapsys.action_patterns': 'synapsys.action_op_patterns', 'synapsys.action_fractal': 'synapsys.action_op_fractal',
    'synapsys.action_signals_all': 'synapsys.action_op_signals_all', 'synapsys.action_ptw': 'synapsys.action_op_ptw',
    'synapsys.action_links': 'synapsys.action_op_links',
}


def _e(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def records_line(screen_id):
    """What replaces the 'Records' heading on a design-only page: where the records are worked, never the records themselves."""
    _menu, op, where = NOUNS[screen_id]
    if op:
        return ('<p class="nt syn-records-link" data-slot="records-link">Records are worked in %s: '
                '<a href="/odoo/action-%s" data-xmlid="%s">open the records</a>.</p></div>' % (_e(where), _e(op), _e(op)))
    return '<p class="nt syn-records-link" data-slot="records-link">Records: %s.</p></div>' % _e(where)


def design_only(html, screen_id):
    """Turn a bound noun page into its design-only Architecture page. Fails closed (empty) if the page does not end as expected."""
    if screen_id not in NOUNS or not isinstance(html, str) or not html.endswith(RECORDS_SUFFIX):
        return ''
    return html[: -len(RECORDS_SUFFIX)] + records_line(screen_id)
