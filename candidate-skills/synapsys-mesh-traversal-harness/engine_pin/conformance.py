"""Mesh-governed migration conformance: replay a migration step log through the mesh.

Pure logic, no Odoo import. Input is an append-only step log (schema: step, at, actor, node,
pathway, env, action, prestate, poststate, evidence, result, rollback, learning, method_step)
plus whatever D007 release records, D009 challenges and Steward verifications exist.

  Navigator  ranks what is held (UIQ: ranks, never permits)
  Engine     turns every step into an activation package and walks its journey
  Health     reads every node (Canonical, Intelligence, Adaptability), learns from refusals
  Audit      every attempt is a hash-chained event; the programme chain links every package
  Rollback   a reversal is its own released package (drill runs simulated, writes nothing)

Resolution follows the environment: the profile says which environments can be checked,
which step fields are required, and whether protected steps need independent assurance.
The replay is deterministic: the same inputs give the same programme audit head.
Status: CANDIDATE (Steward rules).
"""
import datetime

try:
    from . import fractal as F
    from . import library as L
    from . import oba as O
except ImportError:  # outside Odoo
    import fractal as F
    import library as L
    import oba as O

FIELDS = ('step', 'at', 'actor', 'node', 'pathway', 'env', 'action', 'prestate', 'poststate',
          'evidence', 'result', 'rollback', 'learning', 'method_step')
CHANGE_ONLY = ('prestate', 'rollback')   # a read has no prestate to restore and nothing to roll back
PROTECTED_ENVS = ('V19-PROD', 'ODOO.SH', 'V20-STAGING', 'V20-PROD')
DONE_RESULTS = ('VERIFIED', 'FILED', 'PUBLISHED', 'CORRECTED', 'DEFECT FOUND', 'NO CHANGE')

# Resolution profiles. 'envs' None = every environment can be checked.
PROFILES = {
    'local': {'envs': ('local',), 'required': ('step', 'action', 'result'),
              'assure_protected': False, 'note': 'pure logic only; no system reads'},
    'odoo_online': {'envs': ('V19-PROD', 'V20-PROD', 'SharePoint', 'GitHub', 'claude.ai', 'local', 'none'),
                    'required': ('step', 'at', 'actor', 'node', 'action', 'prestate', 'poststate',
                                 'evidence', 'result', 'rollback'),
                    'assure_protected': True, 'note': 'no Odoo.sh: branch and build steps are not applicable'},
    'odoo_sh': {'envs': None, 'required': FIELDS, 'assure_protected': True,
                'note': 'full resolution: every field, every environment, independent assurance on protected steps'},
}


def utc(at):
    d = datetime.datetime.fromisoformat(at)
    return d.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _blank(v):
    return v is None or (isinstance(v, str) and v.strip() in ('', '-')) or v == []


def classify(step):
    """read | record | protected. Protected = an action (pathway 5) on a governed system."""
    env = step.get('env', '')
    acts = 5 in (step.get('pathway') or [])
    if acts and any(env.startswith(p) for p in PROTECTED_ENVS):
        return 'protected'
    rb = (step.get('rollback') or '').lower()
    if acts or 3 in (step.get('pathway') or []) and not rb.startswith('n/a (read)'):
        return 'record'
    return 'read'


def env_available(step, profile):
    envs = PROFILES[profile]['envs']
    if envs is None:
        return True
    return any(e in step.get('env', '') for e in envs)


def _service(node, verb, mode, context):
    return L.element('verb', node, context=context, verb=verb, mode=mode, kind='migration_node')


def replay_step(step, profile, context, releases, challenges, verifies):
    """One step -> one package, walked as far as the evidence allows. Returns (pkg, finding)."""
    cls = classify(step)
    now = utc(step['at'])
    verb = {'protected': 'execute', 'record': 'package', 'read': 'evidences'}[cls]
    svc = _service(step['node'], verb, 6 if cls != 'read' else 1, context)
    writes = cls == 'protected'
    rb = step.get('rollback')
    scope = {'writes': writes, 'env': step.get('env'), 'action': step.get('action'),
             'target_ppv': 'verified' if writes and PROFILES[profile]['assure_protected'] else 'probable',
             'rollback': None if _blank(rb) or str(rb).lower().startswith('n/a') else rb}
    res = [{'ref': step.get('evidence') or 'none', 'approved': not _blank(step.get('evidence'))}]
    pkg = L.activation_package(svc, step['action'], scope, res, context, step['step'])
    pkg['step'] = step['step']
    pkg['step_sha'] = F.canon_sha(step)
    pkg['class'] = cls
    finding = None

    missing = [f for f in PROFILES[profile]['required'] if _blank(step.get(f))
               and not (cls == 'read' and f in CHANGE_ONLY)]
    if missing:
        L._audit(pkg, 'admit', 'mesh_door', False, 'step log missing: %s' % ', '.join(missing), None, now)
        return pkg, {'step': step['step'], 'kind': 'incomplete_record', 'detail': missing}
    if not env_available(step, profile):
        L._audit(pkg, 'admit', 'mesh_door', False, 'environment not in profile %s: %s' % (profile, step.get('env')), None, now)
        return pkg, {'step': step['step'], 'kind': 'not_applicable', 'detail': step.get('env')}

    def go(st, who, rc):
        return L.advance(pkg, st, who, rc, now=now)

    ok, _ = go('admit', 'mesh_door', {'ref': step['step'], 'step_sha': F.canon_sha(step)})   # binds the whole record
    if _blank(step.get('method_step')):
        ok, why = False, 'no method step recorded'
        L._audit(pkg, 'method_bound', 'D002', False, why, None, now)
        return pkg, {'step': step['step'], 'kind': 'method_unbound', 'detail': why}
    go('method_bound', 'D002', {'ref': F.sha256(step['method_step'])[:16]})
    if writes:
        ok, why = go('release', 'D007', releases.get(step['step']) or {'ref': 'none filed'})
        if not ok:
            real = step.get('result', '')
            kind = 'executed_outside_mesh' if real.startswith('VERIFIED') else 'attempted_without_release'
            return pkg, {'step': step['step'], 'kind': kind, 'detail': why, 'real_result': real}
    actor = step.get('actor') or 'unknown'
    ok, why = go('execute', 'worker', {'by': actor, 'writer': actor if cls != 'read' else None,
                                       'ref': step.get('evidence')})
    if not ok:
        return pkg, {'step': step['step'], 'kind': 'execute_refused', 'detail': why}
    if 'challenge' in [j['step'] for j in pkg['journey']]:
        ok, why = go('challenge', 'D009', challenges.get(step['step']) or {'ref': 'none'})
        if not ok:
            return pkg, {'step': step['step'], 'kind': 'awaiting_independent_challenge', 'detail': why}
        ok, why = go('verify', 'steward', verifies.get(step['step']) or {'ref': 'none'})
        if not ok:
            return pkg, {'step': step['step'], 'kind': 'awaiting_steward_verify', 'detail': why}
    if not any(str(step.get('result', '')).startswith(r) for r in DONE_RESULTS):
        why = 'result %s: not re-read, cannot close' % step.get('result')
        L._audit(pkg, 'close', 'mesh_navigator', False, why, None, now)
        return pkg, {'step': step['step'], 'kind': 'unverified_result', 'detail': why}
    go('close', 'mesh_navigator', {'ref': 'close:' + step['step']})
    return pkg, finding


def node_health(steps, packages, nodes):
    """Per node: Canonical = method recorded and node registered; Intelligence = steps closed
    with evidence; Adaptability = learning recorded. MIN roll-up for the programme."""
    out = {}
    for n in nodes:
        ss = [s for s in steps if s.get('node') == n]
        ps = [p for p in packages if p.get('step') in {s['step'] for s in ss}]
        sig = {'canonical': [not _blank(s.get('method_step')) for s in ss] + [n in nodes],
               'evidence': [p['status'] == 'closed' for p in ps],
               'adaptations': sum(1 for s in ss if not _blank(s.get('learning')))}
        r = F.readings(sig)
        r['ppv'] = F.ppv_min(p['node']['ppv'] for p in ps) if ps else 'none'
        r['severity'] = F.severity_for(r)
        r['steps'] = len(ss)
        out[n] = r
    prog = F.rollup(list(out.values()))
    return out, prog


def navigator(findings, packages):
    """UIQ ranks what is held. Production changes made outside the mesh rank first."""
    weight = {'executed_outside_mesh': 5, 'attempted_without_release': 4, 'awaiting_independent_challenge': 3,
              'awaiting_steward_verify': 3, 'incomplete_record': 2, 'unverified_result': 2,
              'method_unbound': 2, 'execute_refused': 2, 'not_applicable': 0}
    rows = [{'step': f['step'], 'kind': f['kind'], 'eligible': f['kind'] != 'not_applicable',
             'u': weight.get(f['kind'], 1), 'i': 1, 'q': 0, 'effort': 1} for f in findings]
    return O.prioritise(rows)


def rollback_drill(step, context, simulated_by='simulation'):
    """Rehearse release -> execute -> reverse for one protected step, with SIMULATED records.
    Writes nothing to any system; proves the mesh can carry a reversal end to end."""
    now = utc(step['at'])
    exp = (datetime.datetime.fromisoformat(step['at']) + datetime.timedelta(days=1)) \
        .astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    svc = _service(step['node'], 'execute', 6, context)
    p = L.activation_package(svc, step['action'], {'writes': True, 'target_ppv': 'verified',
                                                    'rollback': step['rollback'], 'simulated': True},
                             [{'ref': step['evidence'], 'approved': True}], context, 'DRILL-' + step['step'])

    def walk(pkg, rel_id):
        rel = {'release_id': rel_id, 'object': pkg['header']['uid'], 'scope_sha': L.scope_sha(pkg),
               'expires': exp, 'by': 'D007 (%s)' % simulated_by}
        seq = (('admit', 'mesh_door', {'ref': 'a'}), ('method_bound', 'D002', {'ref': 'm'}),
               ('release', 'D007', rel), ('execute', 'worker', {'by': 'worker (%s)' % simulated_by, 'writer': 'worker', 'ref': 'x'}),
               ('challenge', 'D009', {'by': 'D009 (%s)' % simulated_by, 'ref': 'c'}),
               ('verify', 'steward', {'by': 'steward (%s)' % simulated_by, 'ref': 'v'}),
               ('close', 'mesh_navigator', {'ref': 'z'}))
        for s, who, rc in seq:
            ok, why = L.advance(pkg, s, who, rc, now=now)
            if not ok:
                return False, '%s: %s' % (s, why)
        return True, 'closed'

    ok1, why1 = walk(p, 'SIM-REL-' + step['step'])
    rb = L.rollback_package(svc, p, 'drill: reverse %s' % step['step'], 'DRILL-RB-' + step['step'])
    ok2, why2 = walk(rb, 'SIM-REL-RB-' + step['step'])
    ok3, why3 = L.settle_rollback(p, rb, now=now)
    return {'step': step['step'], 'simulated': True, 'forward': why1, 'reversal': why2, 'settled': why3,
            'original_status': p['status'], 'original_ppv': p['node']['ppv'],
            'reversal_actions': rb['scope']['actions'],
            'audit_ok': L.verify_audit(p)[0] and L.verify_audit(rb)[0],
            'heads': {'original': p['audit'][-1]['hash'], 'reversal': rb['audit'][-1]['hash']},
            'passed': ok1 and ok2 and ok3 and p['status'] == 'reversed'}


def programme_chain(packages, source_sha):
    """Link every package's audit head into one chain, seeded by the source log hash."""
    prev, chain = source_sha, []
    for p in packages:
        ev = {'package': p['header']['uid'], 'step': p.get('step'), 'step_sha': p.get('step_sha'),
              'events': len(p.get('audit', [])),
              'head': p['audit'][-1]['hash'] if p.get('audit') else None,
              'status': p['status'], 'prev': prev}
        ev['hash'] = F.canon_sha(ev)
        chain.append(ev)
        prev = ev['hash']
    return chain


def verify_chain(chain, source_sha, packages=None):
    prev = source_sha
    for n, ev in enumerate(chain):
        body = {k: v for k, v in ev.items() if k != 'hash'}
        if body['prev'] != prev or F.canon_sha(body) != ev['hash']:
            return False, n
        if packages is not None:
            p = packages[n]
            if not L.verify_audit(p)[0] or (p['audit'][-1]['hash'] if p.get('audit') else None) != ev['head']:
                return False, n
        prev = ev['hash']
    return True, None


def run(log, source_sha, profile='odoo_sh', context='CTX-SS', extra_steps=(), releases=None,
        challenges=None, verifies=None, drill_steps=('S10',)):
    if profile not in PROFILES:
        raise ValueError('unknown profile %s' % profile)
    releases, challenges, verifies = releases or {}, challenges or {}, verifies or {}
    steps = list(log['steps']) + list(extra_steps)
    seen = set()
    dup = [s['step'] for s in steps if s['step'] in seen or seen.add(s['step'])]
    if dup:
        raise ValueError('duplicate step ids: %s' % dup)
    steps.sort(key=lambda s: (utc(s['at']), s['step']))
    packages, findings = [], []
    for s in steps:
        p, f = replay_step(s, profile, context, releases, challenges, verifies)
        packages.append(p)
        if f:
            findings.append(f)
    nodes = list(log.get('mesh_nodes', {}))
    health, prog = node_health(steps, packages, nodes)
    learned = L.learn(packages)
    chain = programme_chain(packages, source_sha)
    drills = [rollback_drill(s, context) for s in steps if s['step'] in drill_steps and classify(s) == 'protected']
    counts = {}
    for p in packages:
        counts[p['status']] = counts.get(p['status'], 0) + 1
    by_kind = {}
    for f in findings:
        by_kind[f['kind']] = by_kind.get(f['kind'], 0) + 1
    return {'profile': profile, 'profile_note': PROFILES[profile]['note'], 'context': context,
            'source_sha256': source_sha, 'steps': len(steps),
            'classes': {c: sum(1 for p in packages if p['class'] == c) for c in ('read', 'record', 'protected')},
            'package_status': counts, 'findings_by_kind': by_kind, 'findings': findings,
            'navigator': navigator(findings, packages), 'health': {'nodes': health, 'programme': prog},
            'learned_refusals': learned, 'rollback_drills': drills,
            'audit': {'events': sum(len(p.get('audit', [])) for p in packages),
                      'chain_ok': verify_chain(chain, source_sha, packages)[0],
                      'programme_head': chain[-1]['hash'] if chain else source_sha,
                      'chain': chain},
            'packages': [{'step': p['step'], 'class': p['class'], 'status': p['status'], 'ppv': p['node']['ppv'],
                          'next': (L.next_step(p) or {}).get('step'), 'audit': p.get('audit', [])} for p in packages]}
