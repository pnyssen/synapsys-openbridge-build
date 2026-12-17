"""Integrated OBA library and the Navigator trilogy. Pure logic, no Odoo import.

The OBA index is the heart: every Outcome, Benefit and Asset in every Context, the slots
(library words) they instantiate, and the patterns (typed edges) between them. Value
chains and strategies are LENSES over the index: they filter what is seen, never change it.

Navigator trilogy (STEWARD 14 Nov 23:45):
  prioritise - rank (UIQ); ranks, never permits
  engine     - build out: spawn OBA instances only through their enabler
               (Assets via portfolios/Contexts/portals, Benefits via programmes/services,
                Outcomes via projects/workflows/methods)
  health     - test: rules for each kind, orphans, double counting, no AI promotion
Swarm controls: one goal, strictest rights, one writer per Context, capacity.

Sources: OBA rules from project instructions s6 (Benefit = accepted attributable net change;
Asset >= 3 qualified Benefits plus rights; no AI promotion), OBA_LIBRARY_AND_RESHAPE_v1
(slot words, FILED candidate), OUTCOME_BENEFIT_CYCLE_SPEC v0.1 (no outcome link, no run;
CANDIDATE), Overarch s5.7 swarm. Method mapping is Claude's proposal over registered
D002 Methods. Status: CANDIDATE.
"""
try:
    from . import fractal as F
except ImportError:
    import fractal as F

KINDS = ('outcome', 'benefit', 'asset')
PERSPECTIVES = ('internal', 'membrane', 'external')

ENABLERS = {  # CANON s12
    'outcome': ('project', 'workflow', 'method'),
    'benefit': ('programme', 'service'),
    'asset': ('portfolio', 'context', 'portal'),
}

# Patterns: the typed edges allowed between OBA kinds (verb from the 27).
PATTERN_EDGES = {('outcome', 'benefit'): 'evidences', ('benefit', 'asset'): 'compound',
                 ('asset', 'outcome'): 'derive', ('asset', 'asset'): 'composes'}

# Library slots (FILED OBA_LIBRARY_AND_RESHAPE_v1, 29 Oct; candidate words).
SLOTS = {
    'precinct': {'outcome': ['secured', 'approved', 'funded', 'sold', 'built', 'protected', 'occupied'],
                 'benefit': ['liquidity', 'uplift', 'yield', 'fee', 'access', 'wellbeing'],
                 'asset': ['landholding', 'facility', 'right', 'network']},
    'enterprise': {'outcome': ['funded', 'admitted', 'integrated', 'baselined', 'qualified', 'replicated', 'accredited', 'skilled'],
                   'benefit': ['earnings', 'returns', 'margin', 'continuity', 'speed', 'resilience', 'participation', 'independence'],
                   'asset': ['business', 'ownership', 'base', 'method', 'workforce', 'portfolio']},
    'collaboration': {'outcome': ['onboarded', 'agreed', 'referred', 'selected', 'piloted', 'grown'],
                      'benefit': ['reach', 'reciprocity', 'fees', 'margin', 'reuse'],
                      'asset': ['network', 'method', 'unit']},
}

# Engagement methods: registered D002 Methods (live x_ss_method_registry, read 14 Nov 23:50)
# mapped to OBA functions. Mapping is a PROPOSAL; ids are the live registry ids.
METHODS = {
    'rank': ('D002-RULE', 11), 'gate': ('D002-CGE', 23), 'verb_assignment': ('D002-NVAG', 20),
    'trace_o_b_a': ('D002-XOT', 9), 'measure': ('D002-MFD', 6), 'qualify_asset': ('D002-AQG', 4),
    'library_assembly': ('D002-MLA', 32), 'stakeholders': ('D002-SNM', 8),
    'define_outcome': None, 'accept_benefit': None,   # no registered Method found: GAP
}


# ---------------------------------------------------------------- index
def item(kind, oid, context, slot=None, perspective='internal', ppv='potential', **kw):
    if kind not in KINDS:
        raise ValueError('not an OBA kind: %s' % kind)
    if perspective not in PERSPECTIVES:
        raise ValueError('unknown perspective')
    # Type-neutral identity (STEWARD 15 Nov 00:42): the id never names the kind, so a
    # record reclassified from Benefit to Outcome keeps its identity; kind is a field.
    it = {'uid': F.mesh_uid('oba', context, 'item', oid), 'kind': kind, 'context': context,
          'slot': slot, 'cell': '%s-%s' % (perspective, kind), 'perspective': perspective,
          'ppv': F.ppv_norm(ppv), 'links': [], 'enabler': None, 'chains': [], 'strategies': []}
    it.update(kw)
    return it


class Index:
    """The integrated OBA library: items by uid, plus typed pattern edges."""

    def __init__(self):
        self.items, self.edges = {}, []

    def add(self, it):
        if it['uid'] in self.items:
            raise ValueError('duplicate %s' % it['uid'])
        self.items[it['uid']] = it
        return it

    def link(self, a_uid, b_uid, attribution=100.0):
        a, b = self.items[a_uid], self.items[b_uid]
        verb = PATTERN_EDGES.get((a['kind'], b['kind']))
        if verb is None:
            raise ValueError('no pattern from %s to %s' % (a['kind'], b['kind']))
        if a_uid == b_uid:
            raise ValueError('an item cannot link to itself')
        if a['context'] != b['context'] and not (a['kind'] == 'asset' and b['kind'] in ('outcome', 'asset')):
            raise ValueError('cross-Context link needs a membrane pattern')
        self.edges.append({'from': a_uid, 'to': b_uid, 'verb': verb, 'attribution': float(attribution)})

    def into(self, uid):
        return [e for e in self.edges if e['to'] == uid]

    def out(self, uid):
        return [e for e in self.edges if e['from'] == uid]


def lens(index, chains=None, strategies=None, context=None, kind=None):
    """A value chain or strategy is a lens: a filtered VIEW. Returns copies; never edits."""
    out = []
    for it in index.items.values():
        if chains and not set(chains) & set(it['chains']):
            continue
        if strategies and not set(strategies) & set(it['strategies']):
            continue
        if context and it['context'] != context:
            continue
        if kind and it['kind'] != kind:
            continue
        out.append(dict(it))
    return out


# ---------------------------------------------------------------- trilogy 1: prioritise
def prioritise(rows):
    """UIQ: eligible first, then Urgency high, Importance high, weaker Quality first, then
    lower effort. Ordinal. Returns the order only: a rank never grants permission."""
    key = lambda r: (0 if r.get('eligible') else 1, -r.get('u', 0), -r.get('i', 0),
                     r.get('q', 0), r.get('effort', 0))
    return [dict(r, rank=n + 1) for n, r in enumerate(sorted(rows, key=key))]


# ---------------------------------------------------------------- trilogy 2: engine (build out)
def spawn(index, kind, enabler, slot, context, count=1, capacity=10, library='enterprise'):
    """Build out OBA instances through their enabler. enabler = {'type', 'uid', 'context'}."""
    if enabler['type'] not in ENABLERS[kind]:
        raise ValueError('%s cannot spawn a %s' % (enabler['type'], kind))
    if enabler['context'] != context:
        raise ValueError('enabler is in another Context')
    if slot not in SLOTS[library][kind]:
        raise ValueError('slot %s is not in the %s library' % (slot, library))
    if count > capacity:
        raise ValueError('count %d over capacity %d' % (count, capacity))
    made = []
    base = sum(1 for i in index.items.values() if i['context'] == context)   # one sequence per Context: ids are type-neutral
    for n in range(count):
        it = index.add(item(kind, 'spawn%d' % (base + n + 1), context, slot=slot,
                            enabler=enabler['uid']))
        made.append(it)
    return made


# ---------------------------------------------------------------- trilogy 3: health (test)
# ---------------------------------------------------------------- what an Asset is (STEWARD 15 Nov 00:10)
# A high-value element that is tradable and independently accessible, with at least a
# marketplace; it receives something independently valuable and tradable to the Context that
# owns it. Money is the common measure, not the only one: any of the six Syntropic
# attributes, on any value metric, if independently verified and measurable. It can be a
# company. It works through at least one of the three Deliver strategies.
ASSET_PATHWAYS = ('capture_valuable_markets', 'compound_innovation', 'integrate_value_networks')
# A Benefit materially relates to improving or affecting an Asset's value. Categories are
# an open set; these are the Steward's examples. AI may propose more, at Potential only.
BENEFIT_CATEGORIES = ['financial', 'material', 'agreement', 'physical', 'intellectual']
ASSET_RULE_THREE = True   # project instructions s6: >= 3 qualified Benefits plus rights. Steward to confirm.


def asset_tests(a, index):
    """Each test the Asset definition sets, with the evidence it needs. Returns failures."""
    fails = []
    if not a.get('tradable'):
        fails.append('not shown to be tradable')
    if not a.get('marketplace'):
        fails.append('no marketplace named')
    if not a.get('independent_valuation'):
        fails.append('no independent valuation')
    if not a.get('rights'):
        fails.append('rights holder not named')
    if not any(v is not None for v in (a.get('appreciation') or {}).values()):
        fails.append('no measured value on any metric or attribute')
    if not set(a.get('pathways') or ()) & set(ASSET_PATHWAYS):
        fails.append('no Deliver pathway (capture, compound or integrate)')
    q = [index.items[e['from']] for e in index.into(a['uid'])
         if index.items[e['from']]['kind'] == 'benefit' and _qualified_benefit(index.items[e['from']])]
    if ASSET_RULE_THREE and len(q) < 3:
        fails.append('fewer than 3 qualified Benefits')
    return fails


def compose(index, component_uid, integrated_uid, shared_benefits=()):
    """A component Asset (the building, the land with its lot plan) composes into an
    integrated Asset (the operating, leased precinct). Shared Benefits link to both, with
    attribution split so nothing is counted twice."""
    index.link(component_uid, integrated_uid)
    for b_uid in shared_benefits:
        for e in index.out(b_uid):
            if e['to'] == component_uid:
                e['attribution'] = e['attribution'] / 2.0
        index.link(b_uid, integrated_uid, attribution=50.0)


def propose_category(name, actor):
    """New Benefit categories (often found by AI) enter as proposals, never as canon."""
    return {'category': name, 'proposed_by': actor, 'ppv': 'potential', 'status': 'proposed',
            'needs': 'Steward ruling before it is used to qualify any Asset'}


def precipitate(index, min_contexts=2):
    """Find recurring clusters: the same set of Benefit categories behind Assets in at
    least min_contexts Contexts. Each is proposed as a candidate Asset category."""
    seen = {}
    for uid, it in index.items.items():
        if it['kind'] != 'asset':
            continue
        cats = frozenset(index.items[e['from']].get('category') for e in index.into(uid)
                         if index.items[e['from']]['kind'] == 'benefit' and index.items[e['from']].get('category'))
        if len(cats) >= 2:
            seen.setdefault(cats, set()).add(it['context'])
    return [{'benefit_categories': sorted(c), 'contexts': sorted(ctx), 'ppv': 'potential',
             'status': 'proposed asset category'}
            for c, ctx in seen.items() if len(ctx) >= min_contexts]


def category_prompt(category, contexts):
    """An Asset category acts as an element: it asks outward for patterns that work with it."""
    el = {'uid': F.mesh_uid('asset_category', None, 'library', '+'.join(category['benefit_categories'])),
          'name': ' + '.join(category['benefit_categories']), 'kind': 'asset category', 'context': ','.join(contexts),
          'verb': 'map', 'mode': 1, 'ppv': 'potential', 'direction': 'external',
          'readings': {'canonical': 0, 'intelligence': 0.5, 'adaptability': 0},
          'goal': 'Find the markets, buyers and patterns where Assets built on these Benefits trade, and what would make one tradable.'}
    return F.engage(el)


def _qualified_benefit(b):
    return all(b.get(k) for k in ('beneficiary', 'baseline', 'target', 'evidence')) and b.get('accepted')


def health(index):
    """Faults per item. Kinds' rules, orphans, double counting, enabler presence."""
    faults = {}

    def add(uid, why):
        faults.setdefault(uid, []).append(why)

    for uid, it in index.items.items():
        if not it.get('enabler') and it.get('origin') != 'given':
            add(uid, 'no enabler')
        if it['kind'] == 'outcome':
            if not it.get('measure'):
                add(uid, 'outcome has no measure')
            if not index.out(uid):
                add(uid, 'outcome links to no benefit')
        elif it['kind'] == 'benefit':
            if not index.into(uid):
                add(uid, 'benefit evidenced by no outcome')
            if not index.out(uid):
                add(uid, 'benefit compounds into no asset')
            if it['ppv'] in ('probable', 'verified') and not _qualified_benefit(it):
                add(uid, 'benefit above Potential without accepted, measured evidence')
            total = sum(e['attribution'] for e in index.out(uid))
            if total > 100.0:
                add(uid, 'benefit counted over 100%% (%g)' % total)
        elif it['kind'] == 'asset':
            q = [index.items[e['from']] for e in index.into(uid)
                 if _qualified_benefit(index.items[e['from']])]
            if it['ppv'] != 'potential' and (len(q) < 3 or not it.get('rights')):
                add(uid, 'asset above Potential needs 3 qualified benefits and rights')
            if not index.into(uid):
                add(uid, 'asset has no benefit')
    return faults


def promote(it, new_ppv, actor, evidence=None):
    """PPV moves only by a human role with evidence. AI never promotes (instructions s6)."""
    if actor in ('ai', 'claude', 'agent'):
        return False, 'AI does not promote PPV'
    if F.PPV_ORDER.index(F.ppv_norm(new_ppv)) > F.PPV_ORDER.index(it['ppv']) and not evidence:
        return False, 'promotion needs evidence'
    if F.ppv_norm(new_ppv) == 'verified' and actor not in ('steward', 'context_stream'):
        return False, 'only the Steward or the Context Stream verifies'
    it['ppv'] = F.ppv_norm(new_ppv)
    return True, 'ok'


# ---------------------------------------------------------------- swarm controls
RIGHTS = ('read', 'propose', 'write')


def swarm(goal, members, capacity):
    """Members that share one goal move together. Controls (Overarch s5.7 and A1):
    every member must carry the same goal; the swarm holds the STRICTEST member's rights;
    one writer per Context; size within capacity. Swarms of swarms allowed."""
    if not goal:
        return None, 'no goal: nothing to attract the swarm'
    if len(members) > capacity:
        return None, 'over capacity'
    if any(m.get('goal') != goal for m in members):
        return None, 'a member does not share the goal'
    rights = min((m.get('rights', 'read') for m in members), key=RIGHTS.index)
    writers = {}
    for m in members:
        if m.get('writer'):
            if m['context'] in writers:
                return None, 'two writers in Context %s' % m['context']
            writers[m['context']] = m['uid']
    return {'goal': goal, 'rights': rights, 'members': [m['uid'] for m in members],
            'writers': writers, 'goal_sha': F.sha256(goal)}, 'ok'


# ---------------------------------------------------------------- the element as prompt
def oba_prompt(it, direction):
    """Each OBA item asks the AI about itself, facing inward (lake), membrane (judgment)
    or outward (attract external material)."""
    q = {'outcome': 'Is this changed condition real and measured, and which Benefit does it unlock?',
         'benefit': 'Who gains, by how much net of what would have happened anyway, and who accepted it?',
         'asset': 'Which three or more qualified Benefits hold this Asset up, and who holds the rights?'}[it['kind']]
    el = {'uid': it['uid'], 'name': it.get('slot') or it['uid'], 'kind': it['kind'],
          'context': it['context'], 'verb': {'outcome': 'evidences', 'benefit': 'compound',
                                             'asset': 'package'}[it['kind']],
          'mode': it.get('mode', 1), 'ppv': it['ppv'], 'direction': direction,
          'readings': it.get('readings') or {'canonical': 0, 'intelligence': 0, 'adaptability': 0},
          'goal': q}
    return F.engage(el)


# ---------------------------------------------------------------- strict carry-over review (v19 -> v20)
# Criteria are the OBA rules above, applied to what each v19 record states. A record that
# fails a rule is REWORK (fixable) or RETIRE (receipt, retired, legacy, duplicate, part of
# another Asset, or no definition). Nothing is promoted: CARRY means "comes across at its
# current PPV", never "verified".
def review_outcome(f):
    ctx, definition, measure, benefits, flag = f
    if flag in ('receipt', 'retired') or not definition:
        return 'retire', flag or 'no definition'
    if flag == 'conflict':
        return 'rework', 'unresolved source conflict'
    if not measure:
        return 'rework', 'no measure'
    if benefits < 1:
        return 'rework', 'links to no Benefit'
    return 'carry', ''


def review_benefit(f):
    ctx, beneficiary, measure, baseline, target, acceptance, outcomes_in, asset, flag = f
    if flag == 'duplicate':
        return 'retire', 'duplicate of an Outcome measure'
    gaps = [n for n, ok in (('beneficiary', beneficiary), ('measure', measure), ('baseline', baseline),
                            ('target', target), ('acceptance', acceptance),
                            ('outcome link', outcomes_in), ('asset link', asset)) if not ok]
    return ('rework', ', '.join(gaps)) if gaps else ('carry', '')


def review_asset(f, carried_benefits, benefit_ids):
    ctx, benefits, owner, risk, domain, flag = f[:6]
    if flag == 'legacy_xy':
        return 'retire', 'legacy X/Y record', False
    if flag in ('campus_part', 'component'):
        return 'compose', 'component: composes into an integrated Asset', False
    gaps = [n for n, ok in (('3 Benefits', benefits >= 3), ('owner', owner), ('risk stated', risk),
                            ('Syntropic lens', bool(domain))) if not ok]
    # v19 records hold no tradability, marketplace or independent valuation evidence, so no
    # v19 Asset can qualify yet, whatever its Benefit count.
    qualified = sum(1 for b in benefit_ids if b in carried_benefits) >= 3 and bool(f[6:7] and f[6])
    return ('rework', ', '.join(gaps), qualified) if gaps else ('carry', '', qualified)


def review(features):
    out = {'outcome': {}, 'benefit': {}, 'asset': {}}
    for k, f in features['outcomes'].items():
        out['outcome'][k] = review_outcome(f)
    for k, f in features['benefits'].items():
        out['benefit'][k] = review_benefit(f)
    carried = {int(k) for k, v in out['benefit'].items() if v[0] == 'carry'}
    for k, f in features['assets'].items():
        out['asset'][k] = review_asset(f, carried, features['asset_benefit_ids'].get(k, []))
    tally = {kind: {s: sum(1 for v in rows.values() if v[0] == s) for s in ('carry', 'rework', 'retire', 'compose')
                    if kind == 'asset' or s != 'compose'}
             for kind, rows in out.items()}
    tally['qualified_assets'] = sum(1 for v in out['asset'].values() if v[2])
    return out, tally


# ---------------------------------------------------------------- build-up: Outcomes -> Benefits -> enduring Assets
# (STEWARD 15 Nov 00:18) An Outcome is a measurable result. Some are delivered by projects,
# workflows and methods; some are given conditions (the soil a natural process made, the
# size the survey drew, the location). A Benefit is a cluster of Outcomes and only forms
# when every Outcome it needs is there: land found but not bounded is not yet a Benefit.
ORIGINS = ('delivered', 'given')


def outcome(index, oid, context, role, origin='delivered', enabler=None, observed=False, measure=None, **kw):
    if origin not in ORIGINS:
        raise ValueError('unknown origin')
    if origin == 'delivered' and not enabler:
        raise ValueError('a delivered Outcome needs its project, workflow or method')
    return index.add(item('outcome', oid, context, role=role, origin=origin, enabler=enabler or 'given',
                          observed=bool(observed), measure=measure, **kw))


def benefit_recipe(b, roles):
    """Declare the Outcome roles a Benefit is built from, e.g. ('located', 'sized', 'bounded')."""
    b['requires'] = list(roles)
    return b


def benefit_status(index, b_uid):
    """Which required Outcomes are present and observed, and which are missing."""
    b = index.items[b_uid]
    have = {}
    for e in index.into(b_uid):
        o = index.items[e['from']]
        if o['kind'] == 'outcome':
            have.setdefault(o.get('role'), []).append(o)
    missing, unobserved = [], []
    for r in b.get('requires', []):
        if r not in have:
            missing.append(r)
        elif not any(o.get('observed') for o in have[r]):
            unobserved.append(r)
    formed = bool(b.get('requires')) and not missing and not unobserved
    return {'formed': formed, 'missing': missing, 'unobserved': unobserved,
            'present': sorted(r for r in have if r in b.get('requires', []))}


# An Asset is not only that it exists: it lasts, grows, adapts and is repeatable through the
# three Deliver strategies (capture markets repeatedly, compound innovation, grow supply chains).
def endurance(history):
    """history: periods in order, each {'present': bool, 'appreciation': float or None,
    'shock_survived': bool or None, 'captures': int, 'increments': int, 'chain_partners': int}."""
    if len(history) < 2:
        return {'verdict': 'unobserved', 'why': 'needs at least two periods'}
    vals = [p.get('appreciation') for p in history]
    lasts = all(p.get('present') for p in history)
    grows = None not in vals and all(b >= a for a, b in zip(vals, vals[1:])) and vals[-1] > vals[0]
    adapts = any(p.get('shock_survived') for p in history) and not any(p.get('shock_survived') is False for p in history)
    repeats = {'capture': sum(p.get('captures', 0) for p in history) >= 2,
               'compound': sum(p.get('increments', 0) for p in history) >= 1,
               'integrate': history[-1].get('chain_partners', 0) > history[0].get('chain_partners', 0)}
    ok = lasts and grows and adapts and any(repeats.values())
    return {'verdict': 'enduring' if ok else 'not yet enduring', 'lasts': lasts, 'grows': grows,
            'adapts': adapts, 'repeats': repeats}


def trace_back(index, asset_uid):
    """Work back from an Asset to its Benefits and their Outcomes: what is already occurring,
    what is missing. Gaps are the work."""
    tree, gaps = [], []
    for e in index.into(asset_uid):
        b = index.items[e['from']]
        if b['kind'] != 'benefit':
            continue
        st = benefit_status(index, b['uid'])
        tree.append({'benefit': b['uid'], **st})
        if not b.get('requires'):
            gaps.append({'benefit': b['uid'], 'gap': 'no recipe: which Outcomes build this Benefit is undefined'})
        for r in st['missing']:
            gaps.append({'benefit': b['uid'], 'gap': 'missing Outcome', 'role': r})
        for r in st['unobserved']:
            gaps.append({'benefit': b['uid'], 'gap': 'Outcome not yet observed', 'role': r})
    a = index.items[asset_uid]
    for why in asset_tests(a, index):
        gaps.append({'asset': asset_uid, 'gap': why})
    return {'asset': asset_uid, 'benefits': tree, 'gaps': gaps}


def collaboration_asks(trace):
    """Each gap becomes a specific ask: what is needed, which kind of party, and which way
    the prompt faces. This is what a collaborator is there to do."""
    asks = []
    for g in trace['gaps']:
        if g.get('gap') == 'missing Outcome':
            asks.append({'ask': 'deliver Outcome "%s"' % g['role'], 'for': g['benefit'],
                         'party': 'project, workflow or method owner', 'direction': 'membrane'})
        elif g.get('gap') == 'Outcome not yet observed':
            asks.append({'ask': 'evidence Outcome "%s"' % g['role'], 'for': g['benefit'],
                         'party': 'evidence holder', 'direction': 'internal'})
        elif g.get('gap', '').startswith('no recipe'):
            asks.append({'ask': 'define which Outcomes build this Benefit', 'for': g['benefit'],
                         'party': 'Steward or domain expert', 'direction': 'membrane'})
        else:
            asks.append({'ask': g['gap'], 'for': g.get('asset'), 'party': 'market or valuer',
                         'direction': 'external'})
    return asks


def gap_prompts(trace):
    """Recursion: every ask becomes the element's own prompt, facing the ask's direction."""
    out = []
    for a in collaboration_asks(trace):
        it = {'uid': F.mesh_uid('gap', None, 'oba', a['for'] or 'x'), 'kind': 'benefit', 'context': 'ask',
              'slot': a['ask'], 'ppv': 'potential'}
        out.append(oba_prompt(it, a['direction']))
    return out


# ---------------------------------------------------------------- new technology and information as signal
# (STEWARD 15 Nov 00:19) New technologies (3D printing, robotics, AI) and new information
# bring new Outcomes, which enable new Benefits, which enable new forms of enduring Assets.
def technology(name, delivers_roles, source=None):
    """An external capability, entered as an observed signal at Potential."""
    return {'name': name, 'delivers': list(delivers_roles), 'source': source, 'ppv': 'potential',
            'signal': 'observed'}


def opportunities(index, technologies):
    """1. Gap fill: a technology can deliver an Outcome a Benefit is missing.
    2. New recipe: a technology delivers Outcome roles no Benefit recipe uses yet; propose a
       new Benefit recipe (Potential), the first step to a new kind of Asset."""
    used = {r for it in index.items.values() if it['kind'] == 'benefit' for r in it.get('requires', [])}
    fills, recipes = [], []
    for uid, it in index.items.items():
        if it['kind'] != 'benefit':
            continue
        st = benefit_status(index, uid)
        for role in st['missing']:
            for t in technologies:
                if role in t['delivers']:
                    fills.append({'benefit': uid, 'role': role, 'technology': t['name'], 'ppv': 'potential'})
    for t in technologies:
        new = sorted(set(t['delivers']) - used)
        if new:
            recipes.append({'technology': t['name'], 'new_outcome_roles': new, 'ppv': 'potential',
                            'status': 'proposed Benefit recipe', 'needs': 'Steward ruling and a named beneficiary'})
    return {'gap_fills': fills, 'new_recipes': recipes}


# ---------------------------------------------------------------- kinematic counts (STEWARD 15 Nov 00:32)
# Three Outcomes found a Benefit; three Benefits found an Asset. One is not a foundation.
# Larger clusters follow the kinematic shapes: 3, 4, 6, 8, 12. The shape is the category
# (a K-4 Benefit is a different category from a K-3 Benefit). Every member needs evidence.
SHAPES = (3, 4, 6, 8, 12)


def shape_of(n):
    """Exact shape, or the shapes either side when n falls between (e.g. 5 -> (4, 6))."""
    if n in SHAPES:
        return n, None
    if n < 3:
        return None, 'below foundation: needs %d more' % (3 - n)
    lower = max(s for s in SHAPES if s < n)
    upper = min((s for s in SHAPES if s > n), default=None)
    return None, 'between shapes %s and %s: regroup or add' % (lower, upper)


def foundation(index, uid):
    """A Benefit is founded on observed Outcomes in its own Context; an Asset on formed
    Benefits. Evidence from elsewhere supports a Potential proposal, never the foundation."""
    it = index.items[uid]
    if it['kind'] == 'benefit':
        members = [index.items[e['from']] for e in index.into(uid) if index.items[e['from']]['kind'] == 'outcome']
        good = [m for m in members if m.get('observed') and m['context'] == it['context']]
    elif it['kind'] == 'asset':
        members = [index.items[e['from']] for e in index.into(uid) if index.items[e['from']]['kind'] == 'benefit']
        good = [m for m in members if m['context'] == it['context'] and _member_formed(index, m)]
    else:
        raise ValueError('foundation applies to Benefits and Assets')
    shape, why = shape_of(len(good))
    elsewhere = [m for m in members if m.get('evidence_elsewhere')]
    return {'founded': shape is not None, 'shape': shape, 'why': why, 'counted': len(good),
            'members': len(members), 'potential_from_elsewhere': len(elsewhere) > 0}


def _member_formed(index, b):
    if b.get('requires'):
        return benefit_status(index, b['uid'])['formed'] and foundation(index, b['uid'])['founded']
    return _qualified_benefit(b)


def reclassify(index, uid, new_kind, basis, actor):
    """Change what a record is (e.g. a Benefit that is really an Outcome) without changing
    who it is. Links that no longer fit a governed pattern are returned for review, not dropped."""
    if new_kind not in KINDS:
        raise ValueError('not an OBA kind')
    if actor in ('ai', 'claude', 'agent') or not basis:
        raise ValueError('reclassification needs a human actor and a stated basis')
    it = index.items[uid]
    old = it['kind']
    it['kind'] = new_kind
    it['cell'] = '%s-%s' % (it['perspective'], new_kind)
    it.setdefault('history', []).append({'from': old, 'to': new_kind, 'basis': basis, 'by': actor})
    misfits = [e for e in index.edges if uid in (e['from'], e['to'])
               and (index.items[e['from']]['kind'], index.items[e['to']]['kind']) not in PATTERN_EDGES]
    return misfits
