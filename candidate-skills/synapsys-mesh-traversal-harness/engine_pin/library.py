"""SynapSys mesh library: one fractal, many element classes. Pure logic, no Odoo import.

Every element, whatever its class, has the same parts:
  Header  - who it is (Mesh ID, class, Context, verb, mode, owner)
  Door    - what may enter (signal type, admission rule)
  Gate    - what may leave or act (mode, release, rights)
  Node    - its readings (Canonical, Intelligence, Adaptability), PPV, severity, receipts
A collection (a catalogue, a library, the Navigator) is itself an element: it has its own
Header, Door, Gate and Node, and its Node is the MIN roll-up of its members.

What differs by class is the profile: whether it can act, which directions it faces,
which governance steps its packages must pass. Status: CANDIDATE (Steward rules).
"""
try:
    from . import fractal as F
except ImportError:  # loaded outside Odoo (tests, outside service)
    import fractal as F

# ---------------------------------------------------------------- element classes
# noun  = data; is read, prompts about itself, never acts.
# verb  = a service; has a goal, is activated through a package.
# collection = holds members (service catalogue, canonical library, register, navigator).
# package = a work object: scope, resources, approvals and journey; itself a fractal.
# interface = a crossing to an outside capability (n8n workflow, Odoo agent, external AI).
# surface = a screen or lens skin; a projection of nodes, never a source.
CLASSES = {
    'noun':       {'acts': False, 'members': False, 'directions': ('internal', 'membrane', 'external'),
                   'default_verb': 'sense'},
    'verb':       {'acts': True,  'members': True,  'directions': ('internal', 'membrane', 'external'),
                   'default_verb': 'execute'},
    'collection': {'acts': False, 'members': True,  'directions': ('internal', 'membrane'),
                   'default_verb': 'parent'},
    'package':    {'acts': True,  'members': True,  'directions': ('internal', 'membrane', 'external'),
                   'default_verb': 'commit'},
    'interface':  {'acts': True,  'members': False, 'directions': ('external',),
                   'default_verb': 'route'},
    'surface':    {'acts': False, 'members': True,  'directions': ('internal',),
                   'default_verb': 'evidences'},
}


def element(cls, oid, context=None, verb=None, mode=1, owner=None, version='1', **extra):
    """Build any element with the same four parts."""
    if cls not in CLASSES:
        raise ValueError('unknown class %s' % cls)
    prof = CLASSES[cls]
    verb = verb or prof['default_verb']
    if verb not in F.VERBS:
        raise ValueError('verb outside the 27: %s' % verb)
    e = {
        'header': {'uid': F.mesh_uid(cls, context, extra.pop('kind', cls), oid, version),
                   'class': cls, 'context': context, 'verb': verb, 'mode': mode, 'owner': owner},
        'door': {'admits': list(F.SIGNAL_TYPES), 'requires_context': context is not None},
        'gate': {'acts': prof['acts'], 'directions': prof['directions']},
        'node': {'canonical': None, 'intelligence': None, 'adaptability': None,
                 'ppv': 'none', 'severity': 'gap', 'receipts': []},
        'members': [] if prof['members'] else None,
    }
    e.update(extra)
    return e


def door_admit(el, signal_type, context):
    """Door: admit a signal only of a known type and from the element's own Context."""
    if signal_type not in el['door']['admits']:
        return False, 'unknown signal type'
    if el['door']['requires_context'] and context != el['header']['context']:
        return False, 'wrong Context'
    return True, 'admitted'


def add_member(collection, member):
    if collection['members'] is None:
        raise ValueError('%s does not hold members' % collection['header']['class'])
    if member['header']['uid'] == collection['header']['uid']:
        raise ValueError('an element cannot contain itself')
    collection['members'].append(member)


def refresh(el):
    """Node of a holder = MIN roll-up of its members (recursively). Same rule at every scale."""
    if el['members']:
        kids = [refresh(m) for m in el['members']]
        r = F.rollup(kids)
        el['node'].update({k: r[k] for k in ('canonical', 'intelligence', 'adaptability', 'ppv', 'severity')})
    return el['node']


def self_prompt(el, sources=(), goal=None, direction=None):
    """Any element asks the AI about itself. Direction must be one its class may face."""
    n = el['node']
    r = {k: n[k] for k in ('canonical', 'intelligence', 'adaptability')}
    d = direction or F.choose_direction(r)
    if d not in el['gate']['directions']:
        d = el['gate']['directions'][0]
    h = el['header']
    return F.engage({'uid': h['uid'], 'name': h['uid'], 'kind': h['class'], 'context': h['context'],
                     'verb': h['verb'], 'mode': h['mode'], 'ppv': n['ppv'], 'readings': r,
                     'direction': d, 'sources': list(sources), 'goal': goal})


# ---------------------------------------------------------------- activation packages
# The governance steps a package can need. Which ones it needs follows from its scope.
STEPS = ('admit', 'method_bound', 'rule', 'release', 'execute', 'challenge', 'verify', 'close')
STEP_OWNER = {'admit': 'mesh_door', 'method_bound': 'D002', 'rule': 'D001', 'release': 'D007',
              'execute': 'worker', 'challenge': 'D009', 'verify': 'steward', 'close': 'mesh_navigator'}


def journey_for(scope):
    """Required steps from the package's scope. Reads-only skip rule and release.
    Canon or adoption change needs D001. Any protected write needs D007.
    Every package that claims Verified needs an independent D009 challenge first."""
    steps = ['admit', 'method_bound']
    if scope.get('changes_canon') or scope.get('adoption'):
        steps.append('rule')
    if scope.get('writes'):
        steps.append('release')
    steps.append('execute')
    if scope.get('target_ppv', 'probable') == 'verified':
        steps += ['challenge', 'verify']
    steps.append('close')
    return steps


def activation_package(service, goal, scope, resources, context, pid):
    """A verb (service) is activated through a package. The package is itself an element
    (class 'package') that carries its scope, its approved resources and its journey."""
    if service['header']['class'] not in ('verb', 'interface'):
        raise ValueError('only a verb or interface can be activated')
    if not goal:
        raise ValueError('a package needs a goal')
    p = element('package', pid, context=context, verb=service['header']['verb'],
                mode=service['header']['mode'], kind='work_object')
    p.update({'service_uid': service['header']['uid'], 'goal': goal, 'scope': dict(scope),
              'resources': [dict(r, approved=bool(r.get('approved'))) for r in resources],
              'journey': [{'step': s, 'owner': STEP_OWNER[s], 'state': 'pending', 'receipt': None}
                          for s in journey_for(scope)],
              'status': 'prepared', 'writer': None})
    return p


def next_step(pkg):
    for s in pkg['journey']:
        if s['state'] != 'done':
            return s
    return None


ASSURED_BY = ('execute', 'challenge', 'verify')   # receipts that must name the person or lane


def _now():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def scope_sha(pkg):
    """Hash of what a release releases: the package id plus its scope."""
    return F.canon_sha({'package': pkg['header']['uid'], 'scope': pkg['scope']})


def _audit(pkg, step, actor, ok, why, receipt, now):
    """Every attempt, accepted or refused, is one hash-chained audit event on the package."""
    log = pkg.setdefault('audit', [])
    prev = log[-1]['hash'] if log else '0' * 64
    ev = {'seq': len(log) + 1, 'at': now, 'package': pkg['header']['uid'], 'step': step,
          'actor': actor, 'ok': ok, 'why': why,
          'receipt_sha': F.canon_sha(receipt) if receipt else None, 'prev': prev}
    ev['hash'] = F.canon_sha(ev)
    log.append(ev)
    if not ok:
        pkg.setdefault('refusals', []).append((step, why))
    return ok, why


def verify_audit(pkg):
    """Recompute the chain. Returns (ok, first_bad_seq_or_None)."""
    prev = '0' * 64
    for ev in pkg.get('audit', []):
        body = {k: v for k, v in ev.items() if k != 'hash'}
        if body['prev'] != prev or F.canon_sha(body) != ev['hash']:
            return False, ev.get('seq')
        prev = ev['hash']
    return True, None


def advance(pkg, step, actor, receipt, mode=None, now=None):
    """Move a package one step. Steps go in order; each needs a receipt from its owner.
    Execute, challenge and verify receipts must say who ('by'); the executor may not also
    challenge or verify. A write needs a valid D007 release record for this package and
    scope, a rollback plan, and one named writer. Every attempt is audited; refusals are
    kept on the package for Mesh Health to learn from."""
    now = now or _now()
    ok, why = _check(pkg, step, actor, receipt, mode, now)
    if not ok:
        return _audit(pkg, step, actor, False, why, receipt, now)
    s = next_step(pkg)
    if step == 'execute':
        pkg['writer'] = receipt.get('writer') or pkg['writer']
    s.update(state='done', receipt=receipt)
    pkg['node']['receipts'].append({'step': step, 'by': receipt.get('by') or actor, 'ref': receipt.get('ref') or receipt.get('release_id')})
    pkg['status'] = 'closed' if next_step(pkg) is None else 'active'
    if pkg['status'] == 'closed':  # Verified only with a Steward verify receipt
        pkg['node']['ppv'] = 'verified' if _receipt_of(pkg, 'verify') else 'probable'
    return _audit(pkg, step, actor, True, 'ok', receipt, now)


def _check(pkg, step, actor, receipt, mode, now):
    if pkg['status'] in ('reversed', 'superseded'):
        return False, 'package %s: no further steps' % pkg['status']
    s = next_step(pkg)
    if s is None:
        return False, 'package already closed'
    if s['step'] != step:
        return False, 'out of order: next is %s' % s['step']
    if actor != s['owner']:
        return False, '%s cannot do %s (owner %s)' % (actor, step, s['owner'])
    if not receipt:
        return False, 'no receipt'
    if step in ASSURED_BY and not receipt.get('by'):
        return False, '%s receipt must name who did it (by)' % step
    writes = bool(pkg['scope'].get('writes'))
    if step == 'release':
        if writes and not pkg['scope'].get('rollback'):
            return False, 'a write needs a rollback plan in its scope before release'
        ok, why = F.release_valid(receipt, pkg['header']['uid'], scope_sha(pkg), now)
        if not ok:
            return False, why
    if step == 'execute':
        missing = [r['ref'] for r in pkg['resources'] if not r['approved']]
        if missing:
            return False, 'resources not approved: %s' % ', '.join(missing)
        if writes:
            ok, why = F.gate(mode if mode is not None else pkg['header']['mode'], 'write',
                             _receipt_of(pkg, 'release'), obj=pkg['header']['uid'],
                             scope_sha=scope_sha(pkg), now=now)
            if not ok:
                return False, why
            if not receipt.get('writer'):
                return False, 'a write needs one named writer'
        if pkg['writer'] and receipt.get('writer') and pkg['writer'] != receipt.get('writer'):
            return False, 'second writer on the same object'
    if step in ('challenge', 'verify'):
        exe = _receipt_of(pkg, 'execute') or {}
        if receipt.get('by') == exe.get('by') or (exe.get('writer') and receipt.get('by') == exe.get('writer')):
            return False, 'self-assurance: the executor cannot %s' % step
    return True, 'ok'


def _receipt_of(pkg, step):
    for s in pkg['journey']:
        if s['step'] == step and s['state'] == 'done':
            return s['receipt']
    return None


# ---------------------------------------------------------------- rollback: a reversal is itself a package
def rollback_package(service, original, reason, pid):
    """Reverse an executed write. The reversal is its own package, with its own D007
    release, executor and journey; it carries the original's rollback plan as its actions,
    and its own rollback is to re-apply the original. Nothing is undone without a release."""
    if not _receipt_of(original, 'execute'):
        raise ValueError('nothing to roll back: %s was not executed' % original['header']['uid'])
    plan = original['scope'].get('rollback')
    if not plan:
        raise ValueError('%s has no rollback plan' % original['header']['uid'])
    if not reason:
        raise ValueError('a rollback needs a reason')
    scope = {'writes': True, 'reverses': original['header']['uid'], 'reason': reason,
             'actions': plan, 'rollback': {'reapply': original['header']['uid']},
             'target_ppv': original['scope'].get('target_ppv', 'probable')}
    return activation_package(service, 'Reverse %s: %s' % (original['header']['uid'], reason), scope,
                              [dict(r) for r in original['resources']], original['header']['context'], pid)


def settle_rollback(original, rb, now=None):
    """Once the reversal closes, the original is marked reversed (its PPV falls back to
    potential: a reversed change claims nothing) and both sides are linked and audited."""
    now = now or _now()
    if rb['scope'].get('reverses') != original['header']['uid']:
        return _audit(original, 'rollback', 'mesh_navigator', False, 'reversal is for another package', None, now)
    if rb['status'] != 'closed':
        return _audit(original, 'rollback', 'mesh_navigator', False, 'reversal not closed', None, now)
    original['status'] = 'reversed'
    original['reversed_by'] = rb['header']['uid']
    original['node']['ppv'] = 'potential'
    return _audit(original, 'rollback', 'mesh_navigator', True, 'reversed by %s' % rb['header']['uid'],
                  {'reversal': rb['header']['uid'], 'audit_head': rb['audit'][-1]['hash']}, now)


def interface_call(interface, pkg, payload_ref):
    """A crossing to an outside capability (e.g. an n8n workflow). The outbound call
    carries the package id and is only valid once the package has reached execute."""
    if interface['header']['class'] != 'interface':
        raise ValueError('not an interface')
    s = next_step(pkg)
    if not s or s['step'] != 'execute':
        return None, 'package not at execute'
    return {'interface': interface['header']['uid'], 'package': pkg['header']['uid'],
            'payload_ref': payload_ref, 'expects_readback': True}, 'ok'


# ---------------------------------------------------------------- health: nourish and learn
def nourish(pkg, available):
    """Mesh Health checks the package has what it needs. available = {ref: {'fresh': bool,
    'rights': bool}}. Returns the list of shortfalls (empty = nourished)."""
    out = []
    for r in pkg['resources']:
        a = available.get(r['ref'])
        if a is None:
            out.append('%s missing' % r['ref'])
        elif not a.get('fresh'):
            out.append('%s stale' % r['ref'])
        elif not a.get('rights'):
            out.append('%s no rights' % r['ref'])
    return out


def learn(closed_packages):
    """Mesh Health learns from finished journeys: per verb, how many closed and where
    packages were refused. This is the growing expertise in managing packages."""
    by_verb = {}
    for p in closed_packages:
        v = p['header']['verb']
        rec = by_verb.setdefault(v, {'closed': 0, 'refusals': {}})
        if p['status'] == 'closed':
            rec['closed'] += 1
        for step, why in p.get('refusals', []):
            rec['refusals'][step] = rec['refusals'].get(step, 0) + 1
    return by_verb


# ---------------------------------------------------------------- swarm
def spawn(service, contexts, capacity):
    """Respawn one instance of a verb per Context, up to capacity. Each instance is its
    own element with its own node, so instances never share a writer."""
    if service['header']['class'] != 'verb':
        raise ValueError('only verbs spawn')
    out = []
    for c in list(contexts)[:max(0, int(capacity))]:
        h = service['header']
        out.append(element('verb', '%s~%s' % (h['uid'].split('.')[3], c), context=c,
                           verb=h['verb'], mode=h['mode'], kind=h['uid'].split('.')[2]))
    return out


def pulse(elements):
    """One pulse across a swarm: refresh each, then report the breaches and gaps."""
    report = {'count': len(elements), 'breach': [], 'gap': []}
    for e in elements:
        n = refresh(e)
        if n['severity'] in ('breach', 'gap'):
            report[n['severity']].append(e['header']['uid'])
    return report


# ---------------------------------------------------------------- clusters
# Ready-made clusters: which element classes deploy together for a kind of thing.
CLUSTERS = {
    'data_item':        ['noun'],
    'service':          ['verb', 'package', 'interface'],
    'catalogue':        ['collection', 'verb'],
    'screen':           ['surface', 'collection'],
    'lens':             ['surface', 'collection', 'package'],
    'external_workflow': ['interface', 'package'],
    'navigator':        ['collection', 'package', 'surface'],
}
