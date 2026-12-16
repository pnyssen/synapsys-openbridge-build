"""SynapSys mesh scaffold: pure logic, no Odoo import.

The same functions run inside the Odoo module (Odoo.sh) and in the outside service
(Odoo Online), so a mesh reading means the same thing on every platform.

Every element in the environment is a mesh node read three ways:
  Canonical    - what rule governs it (methods, canonical library links, contract fields)
  Intelligence - what evidence it has now (its pulse)
  Adaptability - what it has learned or replaced (adaptations, supersessions)
Roll-up at every scale: severity MAX, PPV MIN, each leg MIN. A missing leg counts as 0,
so an empty child is never averaged away.

Status: CANDIDATE. Verb-to-leg emphasis and verb questions are Claude's proposal,
derived from the 27-verb set (RELATIONSHIP_TYPE_27VERB_FINALIZED_v0.2); Steward rules.
"""
import hashlib
import json

try:
    from . import relationship_rules as RR
except ImportError:  # outside Odoo: load the sibling by path, independent of sys.path
    import importlib.util
    import os
    _s = importlib.util.spec_from_file_location(
        'relationship_rules', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'relationship_rules.py'))
    RR = importlib.util.module_from_spec(_s)
    _s.loader.exec_module(RR)

# ---------------------------------------------------------------- verbs
# 27 governed verbs = 3 perspectives x 3 strategies x 3 verbs.
# Canon (ARCHITECTURE_OVERARCH_v2 rev3 s4, sha e5297f11...): Live = internal (alias Experience),
# Deliver = external (alias Create), Adapt = membrane (alias Sustain). Names and verbs unchanged.
# Leg emphasis is Claude's proposal (Steward rules): Live holds internal structure -> Canonical;
# Deliver looks outward -> Intelligence; Adapt renews -> Adaptability.
_ARCS = {
    'live': ('internal', 'canonical', {
        'balanced_lives': ('engage', 'balance', 'evidences'),
        'synergistic_collaboration': ('join', 'commit', 'execute'),
        'enduring_wealth': ('parent', 'succeed', 'package'),
    }),
    'deliver': ('external', 'intelligence', {
        'capture_valuable_markets': ('sense', 'map', 'capture'),
        'compound_innovation': ('derive', 'instantiates', 'compound'),
        'integrate_value_networks': ('composes', 'consumes', 'route'),
    }),
    'adapt': ('membrane', 'adaptability', {
        'renewal': ('seize', 'transform', 'supersedes'),
        'prioritisation': ('filter', 'requires', 'implements_candidate'),
        'stewardship': ('validates', 'challenge', 'verify'),
    }),
}
ARC_ALIASES = {'experience': 'live', 'create': 'deliver', 'sustain': 'adapt'}
# The twelve motions in canon use two lineage forms: derives_from -> derive, challenged_by -> challenge.
MOTION_LINEAGE = {'derives_from': 'derive', 'challenged_by': 'challenge'}

# The twelve kinematic motions and the first mode each is active in
# (Overarch v2 s5.4 + Engine 2 ladder; sense ruled at mode 1 by the Steward 2026-11-14).
KINEMATIC = {
    'sense': 1, 'composes': 3, 'execute': 3, 'compound': 3, 'validates': 4,
    'route': 6, 'evidences': 6, 'derive': 8, 'challenge': 8,
    'transform': 12, 'supersedes': 12, 'capture': 12,
}
MODES = (1, 3, 4, 6, 8, 12)

# One question per verb: what the element asks the AI about itself.
_QUESTIONS = {
    'sense': 'What signal about this element is new, and from which source?',
    'map': 'Where does this element sit among its neighbours, and which links are missing?',
    'capture': 'What value has this element produced that is not yet recorded as an Asset?',
    'derive': 'Which existing pattern or method could this element reuse?',
    'instantiates': 'Which template or pattern is this element an instance of, and does it conform?',
    'compound': 'What has this element accumulated over time, and is it growing?',
    'composes': 'Which parts make up this element, and is any part missing?',
    'consumes': 'Which inputs does this element depend on, and are they current?',
    'route': 'Where should this element\'s output go next, and who receives it?',
    'engage': 'Who is engaged with this element, and who should be?',
    'balance': 'Which competing demands does this element carry, and are they balanced?',
    'evidences': 'Which claims about this element lack evidence?',
    'join': 'Which Contexts or parties should this element join or leave?',
    'commit': 'What has this element committed to, and is it on track?',
    'execute': 'What did this element last run, and did the run succeed?',
    'parent': 'Which children does this element hold, and do they roll up correctly?',
    'succeed': 'What should succeed this element when it is retired?',
    'package': 'Can this element be packaged for reuse, and what would the package contain?',
    'seize': 'Which opportunity is open for this element now?',
    'transform': 'What change would most improve this element, and what is the risk?',
    'supersedes': 'Which earlier version does this element replace, and is the old one retired?',
    'filter': 'What should this element stop doing or drop?',
    'requires': 'What does this element require that it does not yet have?',
    'implements_candidate': 'Which candidate design is this element implementing, and how far along?',
    'validates': 'Which of this element\'s rules can be tested now, and do they pass?',
    'challenge': 'What is the strongest case that this element is wrong?',
    'verify': 'What independent evidence would verify this element\'s current state?',
}

VERBS = {}
for _arc, (_persp, _leg, _strats) in _ARCS.items():
    for _strat, _vs in _strats.items():
        for _v in _vs:
            VERBS[_v] = {'arc': _arc, 'perspective': _persp, 'strategy': _strat, 'leg': _leg,
                         'mode': KINEMATIC.get(_v), 'question': _QUESTIONS[_v]}

# Service catalogue outcomes start with a verb ("Execute. ...", "Sense. ...").
_VERB_ALIASES = {'requires': 'requires', 'execute': 'execute', 'filter': 'filter',
                 'instantiates': 'instantiates', 'sense': 'sense', 'composes': 'composes',
                 'engage': 'engage', 'join': 'join', 'verify': 'verify'}


def verb_from_text(text):
    """Return the governed verb a text opens with, or None. 'Execute. Client...' -> 'execute'."""
    if not text:
        return None
    first = text.strip().split('.')[0].split()[0].lower() if text.strip() else ''
    return first if first in VERBS else _VERB_ALIASES.get(first)


def motions_active(mode):
    """Kinematic motions active at a mode. Sense is active at 1, frozen 3-8, active at 12."""
    on = {m for m, first in KINEMATIC.items() if first is not None and first <= mode}
    if 3 <= mode <= 8:
        on.discard('sense')
    return on


# ---------------------------------------------------------------- PPV
PPV_ORDER = ('none', 'potential', 'probable', 'verified')


def ppv_norm(value):
    """Normalise mixed-case or empty PPV values. Unknown -> 'none'."""
    v = (value or '').strip().lower()
    return v if v in PPV_ORDER else 'none'


def ppv_min(values):
    vals = [ppv_norm(v) for v in values] or ['none']
    return min(vals, key=PPV_ORDER.index)


# ---------------------------------------------------------------- readings
def _share(flags):
    flags = list(flags)
    return (sum(1 for f in flags if f) / len(flags)) if flags else None


# Adaptability is driven by many forces (Steward 15 Nov 10:27; D008-V20-EVOLUTION-20261115-v0.1).
# Each driver is evidence that the element can change usefully, not a claim that it did well.
ADAPT_DRIVERS = (
    'learning',            # a learning or adaptation record points at it
    'supersession',        # it has replaced an earlier version
    'perturbation',        # a bounded, reversible test was run and its result recorded (negative counts)
    'recombination',       # it is reused or combined with other capabilities
    'substitution',        # a fallback or alternative route exists (modular substitution)
    'reversibility',       # a rollback or exit path is defined
    'signal_sensitivity',  # it received a fresh signal in its rhythm window
    'friction_discovery',  # friction or blockage observations about it are recorded
)
# Six-domain effect awareness feeds Intelligence: a domain is True when observed, False when
# observed as not affected, and absent when unobserved (Unknown stays Unknown, never zero).
SIX_DOMAINS = ('matter', 'currency', 'tools_and_artefacts', 'know_how', 'warm_data', 'wealth_and_wellbeing')


def readings(signal):
    """Three readings from an element's signal.

    signal = {
      'canonical': [bool, ...]    e.g. has method, has canonical link, has contract text
      'evidence':  [bool, ...]    e.g. benefit linked to asset, owner set
      'domains':   {domain: bool} optional six-domain observations (adds to Intelligence)
      'adapt':     {driver: bool} optional ADAPT_DRIVERS (graded Adaptability)
      'adaptations': int          legacy: learning records pointing at it
      'supersessions': int        legacy: versions it replaced
    }
    Each reading is 0..1, or None when the element has nothing to read on that leg.
    """
    c = _share(signal.get('canonical', []))
    ev = list(signal.get('evidence', []))
    dom = signal.get('domains') or {}
    ev += [bool(dom[d]) for d in SIX_DOMAINS if d in dom]
    i = _share(ev)
    drivers = dict(signal.get('adapt') or {})
    if int(signal.get('adaptations', 0)) > 0:
        drivers['learning'] = True
    if int(signal.get('supersessions', 0)) > 0:
        drivers['supersession'] = True
    if 'adapt' in signal:
        a = sum(1 for d in ADAPT_DRIVERS if drivers.get(d)) / float(len(ADAPT_DRIVERS))
    else:
        a = 1.0 if drivers else 0.0
    return {'canonical': c, 'intelligence': i, 'adaptability': round(a, 3)}


def adapt_gaps(signal):
    """Which adaptability drivers are missing: the element's next adaptability prompt."""
    d = signal.get('adapt') or {}
    return [k for k in ADAPT_DRIVERS if not d.get(k)]


def node_score(r):
    """Lowest leg; a leg with nothing to read counts as 0 (never averaged away)."""
    return min((r.get(k) or 0.0) for k in ('canonical', 'intelligence', 'adaptability'))


def weakest_leg(r):
    return min(('canonical', 'intelligence', 'adaptability'), key=lambda k: r.get(k) or 0.0)


SEVERITY = ('ok', 'watch', 'gap', 'breach')


def rollup(children):
    """Roll children up to a parent: each leg MIN, PPV MIN, severity MAX. Empty -> all 0."""
    if not children:
        return {'canonical': 0.0, 'intelligence': 0.0, 'adaptability': 0.0,
                'ppv': 'none', 'severity': 'gap', 'count': 0}
    out = {k: min((ch.get(k) or 0.0) for ch in children)
           for k in ('canonical', 'intelligence', 'adaptability')}
    out['ppv'] = ppv_min(ch.get('ppv') for ch in children)
    out['severity'] = max((ch.get('severity', 'ok') for ch in children), key=SEVERITY.index)
    out['count'] = len(children)
    return out


def severity_for(r, faults=()):
    if faults:
        return 'breach'
    s = node_score(r)
    return 'ok' if s >= 0.75 else 'watch' if s >= 0.4 else 'gap'


# ---------------------------------------------------------------- identity
def mesh_uid(kind, context, cls, oid, version='1'):
    """Mesh ID = kind . context . class . object id @ version (one scheme for every element)."""
    return '%s.%s.%s.%s@%s' % (kind, context or 'none', cls, oid, version)


def sha256(text):
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()


# ---------------------------------------------------------------- door
SIGNAL_TYPES = ('observed', 'empirical', 'precession')


def classify_signal(origin):
    """Door step 1: what kind of signal starts this engagement.
    observed   - a direct new input (a document, a message, a record created)
    empirical  - a measured change in the element's own readings
    precession - a ripple from another Context or element
    """
    return {'input': 'observed', 'reading_change': 'empirical',
            'ripple': 'precession'}.get(origin, 'observed')


# Direction the element faces when it engages the AI (same three layers as the OBA 3x3).
DIRECTIONS = {
    'internal': {
        'purpose': 'track and combine what the indexed data lake already holds about this element',
        'sources': 'only indexed sources (Mesh IDs), each with its PPV',
        'instruction': 'Use only the indexed evidence listed. Say what is missing from the index.',
    },
    'membrane': {
        'purpose': 'judge and assess this element\'s own design against canon and its peers',
        'sources': 'canonical library entries, Methods and comparable elements',
        'instruction': 'Assess the design against the rules cited. Name each rule it meets or breaks.',
    },
    'external': {
        'purpose': 'attract externally valid material from any Context to strengthen and skin this element',
        'sources': 'external sources of any kind, each with provenance, date and licence',
        'instruction': 'Find external material that fits this element. Cite provenance; '
                       'mark everything Potential until verified.',
    },
}


def fractal_prompt(element):
    """The element becomes the signal for its own prompt.

    element = {uid, name, kind, context, verb, mode, ppv, readings, signal_type,
               method, sources: [{ref, ppv}], goal, beneficiary, rights}
    Returns (prompt_text, contract). The prompt follows the source-bound script:
    Goal, beneficiary, Context, concepts, readings and gaps, verb question,
    disconfirming question, evidence, Method, rights, answer contract, falsifiable test.
    """
    r = element.get('readings') or {}
    direction = element.get('direction') or 'internal'
    dp = DIRECTIONS.get(direction, DIRECTIONS['internal'])
    verb = element.get('verb') or 'sense'
    vp = VERBS.get(verb, VERBS['sense'])
    weak = weakest_leg(r)
    mode = int(element.get('mode') or 1)
    can_write = mode >= 6
    contract = {
        'answer_keys': ['finding', 'evidence_refs', 'proposed_change', 'risk',
                        'test', 'confidence', 'ppv_claimed'],
        'ppv_ceiling': 'potential' if direction == 'external' else 'probable',
        'direction': direction,
        'may_write': can_write,
        'must_cite_sources': True,
    }
    lines = [
        'ELEMENT %s (%s, %s) in Context %s.' % (element.get('uid'), element.get('name'),
                                               element.get('kind'), element.get('context')),
        'GOAL: %s' % (element.get('goal') or 'improve this element so its Benefits are evidenced and reusable'),
        'BENEFICIARY: %s' % (element.get('beneficiary') or 'the Context owner'),
        'VERB: %s (%s arc, %s strategy). Kinematic mode %s; active motions: %s.' % (
            verb, vp['arc'], vp['strategy'].replace('_', ' '), mode,
            ', '.join(sorted(motions_active(mode)))),
        'READINGS: Canonical %s, Intelligence %s, Adaptability %s. Weakest: %s. PPV %s.' % (
            _pct(r.get('canonical')), _pct(r.get('intelligence')), _pct(r.get('adaptability')),
            weak, ppv_norm(element.get('ppv'))),
        'SIGNAL: %s.' % element.get('signal_type', 'observed'),
        'DIRECTION: %s - %s. Sources: %s. %s' % (direction, dp['purpose'], dp['sources'],
                                                 dp['instruction']),
        'QUESTION: %s' % vp['question'],
        'FOCUS: propose one change that raises the %s reading.' % weak,
        'DISCONFIRM: state what evidence would show this element is already sound and needs no change.',
        'METHOD: %s' % (element.get('method') or 'none bound: say which registered Method fits, do not invent one'),
        'EVIDENCE: ' + ('; '.join('%s [%s]' % (s.get('ref'), ppv_norm(s.get('ppv')))
                                  for s in element.get('sources') or []) or 'none supplied'),
        'RIGHTS: %s. %s' % (element.get('rights') or 'read only',
                             'You may propose a write; it needs a release.' if can_write
                             else 'Do not propose any write; this mode is read-only.'),
        'ANSWER: JSON with keys %s. Never claim PPV above %s.' % (
            ', '.join(contract['answer_keys']), contract['ppv_ceiling']),
        'TEST: give one test that would fail if your proposed change were wrong.',
    ]
    return '\n'.join(lines), contract


def _pct(v):
    return 'none' if v is None else '%d%%' % round(v * 100)


def check_answer(answer, contract, run_by=None):
    """Gate on the way back: the answer must meet its contract. Returns list of faults.
    run_by: 'self' when the producing lane checks its own answer, 'independent' otherwise.
    A self-run answer may never claim above Potential (S14 F4; OBA Evidence Gate G-H)."""
    faults = []
    try:
        data = answer if isinstance(answer, dict) else json.loads(answer or '')
    except (ValueError, TypeError):
        return ['answer is not JSON']
    for k in contract['answer_keys']:
        if k not in data:
            faults.append('missing key %s' % k)
    if PPV_ORDER.index(ppv_norm(data.get('ppv_claimed'))) > PPV_ORDER.index(contract['ppv_ceiling']):
        faults.append('PPV claimed above ceiling')
    who = run_by or data.get('run_by') or contract.get('run_by')
    if who not in ('self', 'independent'):
        faults.append('run_by not stated (self or independent)')
    elif who == 'self' and PPV_ORDER.index(ppv_norm(data.get('ppv_claimed'))) > PPV_ORDER.index('potential'):
        faults.append('self-run answer claims above Potential')
    if contract.get('must_cite_sources') and not data.get('evidence_refs'):
        faults.append('no evidence cited')
    if not contract.get('may_write') and data.get('proposed_change', {}) and \
            isinstance(data.get('proposed_change'), dict) and data['proposed_change'].get('write'):
        faults.append('write proposed in a read-only mode')
    return faults


# ---------------------------------------------------------------- gate
RELEASE_FIELDS = ('release_id', 'object', 'scope_sha', 'expires', 'by')


def canon_sha(obj):
    """SHA-256 of a value in canonical JSON (sorted keys, no spaces)."""
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False, default=str).encode()).hexdigest()


def release_valid(release, obj=None, scope_sha=None, now=None):
    """A release is a record, not a word. It must name its id, the object it releases,
    the hash of the scope it releases, an expiry and who released it (D007).
    obj / scope_sha / now are checked when given. Returns (ok, reason)."""
    if not isinstance(release, dict):
        return False, 'release is not a record (needs %s)' % ', '.join(RELEASE_FIELDS)
    missing = [k for k in RELEASE_FIELDS if not release.get(k)]
    if missing:
        return False, 'release record missing: %s' % ', '.join(missing)
    if obj is not None and release['object'] != obj:
        return False, 'release is for %s, not %s' % (release['object'], obj)
    if scope_sha is not None and release['scope_sha'] != scope_sha:
        return False, 'scope changed since release (hash mismatch)'
    if now is not None and str(release['expires']) <= str(now):
        return False, 'release expired at %s' % release['expires']
    return True, 'release valid'


def gate(mode, action, release=None, context_ok=True, obj=None, scope_sha=None, now=None):
    """Decide one action. Reads always pass (if the Context is visible). Writes need
    mode 6 or above and a valid release record for this object and scope.
    Returns (allowed, reason)."""
    if not context_ok:
        return False, 'wrong Context: not visible to this identity'
    if action == 'read':
        return True, 'read allowed'
    if mode < 6:
        return False, 'mode %s is read-only; writes start at mode 6' % mode
    if not release:
        return False, 'no release for this write'
    ok, why = release_valid(release, obj, scope_sha, now)
    if not ok:
        return False, why
    return True, 'released write'


# ---------------------------------------------------------------- health loops
def perturbation_faults(edge):
    """Faults a health check must catch on one edge or index row."""
    faults = []
    if ppv_norm(edge.get('ppv')) == 'verified' and edge.get('evidence_state') != 'evidenced':
        faults.append('verified without evidence')
    v = edge.get('verb')
    if v and v not in VERBS:
        faults.append('verb outside the 27: %s' % v)
    if not v:
        faults.append('no verb')
    if edge.get('age_days') is not None and edge['age_days'] > edge.get('max_age_days', 30):
        faults.append('stale')
    if edge.get('context_expected') and edge.get('context') != edge.get('context_expected'):
        faults.append('wrong Context')
    # shared relationship rules: only FAIL findings are faults; INCOMPLETE is read with relationship_rules.mesh_edge_findings
    faults += [x[2] for x in RR.mesh_edge_findings(edge) if x[0] == RR.FAIL]
    return faults


def canary(found_refs, planted_refs):
    """Search canary: share of planted known items the index finds."""
    planted = list(planted_refs)
    if not planted:
        return None
    return sum(1 for p in planted if p in set(found_refs)) / len(planted)


def categorisation_agreement(assigned, gold):
    """Share of items whose assigned verb/mode/lens matches the gold set."""
    keys = [k for k in gold if k in assigned]
    if not keys:
        return None
    return sum(1 for k in keys if assigned[k] == gold[k]) / len(keys)


# ---------------------------------------------------------------- direction choice
def choose_direction(r, verb=None):
    """Which way the element faces, chosen from the mesh, not by hand.
    Weak Intelligence (little evidence)      -> internal: first use what the lake holds.
    Weak Canonical (rule unclear)            -> membrane: get its design judged.
    Weak Adaptability, or a Create-arc verb  -> external: attract new material.
    Ties break internal > membrane > external (cheapest and safest first)."""
    weak = weakest_leg(r)
    if weak == 'intelligence':
        return 'internal'
    if weak == 'canonical':
        return 'membrane'
    return 'external'


def engage(element):
    """One full engagement: Door (signal, direction) -> prompt -> contract.
    Returns the record the Node keeps. The AI call itself happens outside; this
    function never writes business data."""
    r = element.get('readings') or {}
    el = dict(element)
    el.setdefault('direction', choose_direction(r, el.get('verb')))
    el.setdefault('signal_type', classify_signal(el.get('origin', 'input')))
    prompt, contract = fractal_prompt(el)
    return {'uid': el.get('uid'), 'direction': el['direction'], 'signal_type': el['signal_type'],
            'verb': el.get('verb'), 'mode': el.get('mode'), 'prompt': prompt,
            'prompt_sha': sha256(prompt), 'contract': contract}
