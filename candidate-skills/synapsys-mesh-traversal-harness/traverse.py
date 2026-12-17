"""Offline CANDIDATE Mesh traversal harness: one Goal moving through Mesh Signal -> Navigator -> Mesh Engine ->
Services / Methods / Patterns -> Mesh Health, on the SHARED conformance engine (pinned, read-only copy, see PIN.json).

No parallel registry, engine or proof kernel: every verdict below comes from engine_pin/ (relationship_rules.Registry,
library.advance, conformance.run, oba.prioritise/health, fractal.*). This file only composes them and classifies:

  STRUCTURAL hop     a registry relationship (REL, 69) between two Nouns (28). It states what may be related; it never executes.
  EXECUTABLE move    a Verb (27) applied at a Kinematic kind, carried by an activation package whose journey needs receipts.
  Verdicts           PASS (no findings) | HELD (INCOMPLETE only: persists, grants nothing) | REFUSED (any FAIL).

Everything is OFFLINE / CANDIDATE. Receipts, releases and D007/D009/Steward names inside fixtures are SIMULATED; they prove
the machinery, never a release, an assurance or a Realisation. No Odoo, n8n, Worker, SharePoint or host call is made here.
"""
import collections
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = json.load(open(os.path.join(HERE, 'PIN.json')))
NOW = '2026-12-16T00:00:00Z'          # fixed clock: replay is deterministic
EXPIRES = '2026-12-17T00:00:00Z'


class EngineDrift(Exception):
    pass


class Engine:
    """The pinned engine modules plus drift evidence. engine_dir (or $MESH_ENGINE_DIR) may point at a live checkout of
    synapsys_mesh/; any byte difference from PIN.json raises EngineDrift unless allow_drift ($MESH_ENGINE_ALLOW_DRIFT=1)."""

    def __init__(self, engine_dir=None, allow_drift=None):
        d = engine_dir or os.environ.get('MESH_ENGINE_DIR') or os.path.join(HERE, 'engine_pin')
        allow = allow_drift if allow_drift is not None else os.environ.get('MESH_ENGINE_ALLOW_DRIFT') == '1'
        self.dir, self.drift = d, []
        for rel, want in sorted(PIN['files'].items()):
            got = hashlib.sha256(open(os.path.join(d, rel), 'rb').read()).hexdigest()
            if got != want:
                self.drift.append({'file': rel, 'pinned': want, 'found': got})
        if self.drift and not allow:
            raise EngineDrift('engine differs from PIN.json: %s' % [x['file'] for x in self.drift])
        sys.path.insert(0, d)
        import fractal, library, oba, relationship_rules, conformance   # noqa: E402 (resolved from the pinned dir)
        self.F, self.L, self.O, self.R, self.C = fractal, library, oba, relationship_rules, conformance
        self.reg = relationship_rules.Registry.load(os.path.join(d, 'data', 'mesh_registry_v0_3.json'))

    def verdict(self, findings):
        if any(x[0] == self.R.FAIL for x in findings):
            return 'REFUSED'
        return 'HELD' if findings else 'PASS'


# ------------------------------------------------------------------ structural layer
def hop(E, rel, a, b):
    fnd = E.reg.edge_findings(rel, a, b)
    return {'kind': 'structural', 'rel': rel, 'from': a, 'to': b, 'verdict': E.verdict(fnd), 'findings': fnd,
            'executes': False}


def route(E, waypoints):
    """Shortest directed chain of specific RELs between consecutive waypoint Nouns (the cross-cutting *_ALL overlays are
    not used for planning: they would make every Noun adjacent). Returns the structural hops, [] if a leg has no route."""
    adj = collections.defaultdict(list)
    for rid, r in sorted(E.reg.rels.items()):
        if rid.endswith('_ALL'):
            continue
        for a in r['from']:
            for b in r['to']:
                adj[a].append((b, rid))
    out = []
    for src, dst in zip(waypoints, waypoints[1:]):
        prev, q = {src: None}, collections.deque([src])
        while q and dst not in prev:
            n = q.popleft()
            for m, rid in adj[n]:
                if m not in prev:
                    prev[m] = (n, rid)
                    q.append(m)
        if dst not in prev:
            return []
        leg, n = [], dst
        while prev[n]:
            leg.append((prev[n][1], prev[n][0], n))
            n = prev[n][0]
        out += reversed(leg)
    return [hop(E, *h) for h in out]


def rel_coverage(E):
    """Every one of the registry's RELs, every declared (from,to) pair, run through the engine's own edge check; and the
    reversed pair must be refused (direction)."""
    pairs = bad_fwd = bad_rev = 0
    for rid, r in sorted(E.reg.rels.items()):
        for a in r['from']:
            for b in r['to']:
                pairs += 1
                bad_fwd += bool(E.reg.edge_findings(rid, a, b))
                bad_rev += not E.reg.edge_findings(rid, b, a)
    return {'nouns': len(E.reg.nouns), 'verbs': len(E.reg.verbs), 'rels': len(E.reg.rels), 'pairs': pairs,
            'forward_refused': bad_fwd, 'reverse_accepted': bad_rev}


def verb_partition(E):
    """Which of the 27 Verbs can be executable movements and which are structural grammar (in no Kinematic kind: HOLD VB2)."""
    mv = sorted(E.reg.movement_verbs())
    held = sorted(v for v in E.reg.verbs if any(x[1] == 'VB2' for x in E.reg.verb_findings(v)))
    return {'movement': mv, 'structural_hold_vb2': held, 'total': len(E.reg.verbs)}


# ------------------------------------------------------------------ executable layer
def movement(E, verb, kind):
    """One Verb applied at one Kinematic kind. Structural-only Verbs are HELD; unknown Verbs or wrong kind REFUSED."""
    fnd = E.reg.verb_findings(verb, kind)
    return {'kind': 'executable', 'verb': verb, 'at': kind, 'verdict': E.verdict(fnd), 'findings': fnd}


def service_el(E, node, verb, mode, context):
    return E.L.element('verb', node, context=context, verb=verb, mode=mode, kind='goal_service')


def package(E, node, verb, mode, scope, pid, context='CTX-FIX', evidence='fixture:evidence'):
    svc = service_el(E, node, verb, mode, context)
    return E.L.activation_package(svc, 'GOAL-FIX-001 via ' + node, scope, [{'ref': evidence, 'approved': True}], context, pid)


def sim_release(E, pkg, **over):
    """SIMULATED D007 release record for fixtures. Never a real release."""
    r = {'release_id': 'SIM-REL-' + pkg['header']['uid'][-8:], 'object': pkg['header']['uid'],
         'scope_sha': E.L.scope_sha(pkg), 'expires': EXPIRES, 'by': 'D007 (SIMULATED fixture)'}
    r.update(over)
    return r


def sim_receipts(E, pkg, release=True, writer='worker-A', challenger='D009-sim', verifier='steward-sim'):
    """Receipt per journey step, from the package's own journey (not hard-coded order)."""
    out = []
    for s in pkg['journey']:
        st = s['step']
        rc = {'ref': 'sim:' + st}
        if st == 'release':
            if not release:
                break
            rc = sim_release(E, pkg)
        elif st == 'execute':
            rc = {'by': writer, 'writer': writer if pkg['scope'].get('writes') else None, 'ref': 'sim:execute'}
        elif st == 'challenge':
            rc = {'by': challenger, 'ref': 'sim:challenge'}
        elif st == 'verify':
            rc = {'by': verifier, 'ref': 'sim:verify'}
        out.append((st, s['owner'], rc))
    return out


def walk(E, pkg, steps, now=NOW):
    """Advance a package through (step, actor, receipt) tuples; stop at the first refusal. Returns a trace."""
    trace = []
    for st, who, rc in steps:
        ok, why = E.L.advance(pkg, st, who, rc, now=now)
        trace.append({'step': st, 'actor': who, 'ok': ok, 'why': why})
        if not ok:
            break
    nxt = E.L.next_step(pkg)
    return {'status': pkg['status'], 'next': nxt['step'] if nxt else None, 'trace': trace,
            'audit_ok': E.L.verify_audit(pkg)[0], 'ppv_in_fixture_SIMULATED': pkg['node']['ppv']}


# ------------------------------------------------------------------ the Goal
GOAL = {'id': 'GOAL-FIX-001', 'context': 'CTX-FIX', 'context_kind': 'K-12',
        'statement': 'FIXTURE Goal: take one observed Signal to a bound Service, Method and Pattern with closure evidence',
        'status': 'OFFLINE fixture; not a Work Object, not a Goal Anchor, no Context rights'}
ROUTE_OPERATIONAL = ['N.SIGNAL', 'N.WORK', 'N.SERVICE', 'N.METHOD', 'N.PATTERN', 'N.CONTEXT']
ROUTE_VALUE = ['N.CONTEXT', 'N.PURPOSE', 'N.STRATEGY', 'N.PORTFOLIO', 'N.SERVICE', 'N.BENEFIT', 'N.ASSET', 'N.PATTERN']
STAGE_MOVES = (('mesh_signal', 'sense'), ('navigator', 'route'), ('mesh_engine', 'execute'), ('service', 'derive'),
               ('method', 'validates'), ('pattern', 'compound'), ('mesh_health', 'evidences'))

STEP_LOG = {'mesh_nodes': {'mesh_signal': {}, 'service_catalogue': {}, 'v20_programme_load': {}}, 'steps': [
    {'step': 'G1', 'at': '2026-12-16T09:00:00+10:00', 'actor': 'claude_code', 'node': 'mesh_signal', 'pathway': [1], 'env': 'local',
     'action': 'observe Signal', 'prestate': '-', 'poststate': 'signal admitted', 'evidence': 'fixture:sig', 'result': 'VERIFIED',
     'rollback': 'n/a (read)', 'learning': 'signal type observed', 'method_step': 'door admit'},
    {'step': 'G2', 'at': '2026-12-16T09:10:00+10:00', 'actor': 'claude_code', 'node': 'service_catalogue', 'pathway': [3], 'env': 'SharePoint',
     'action': 'file candidate Service/Method binding', 'prestate': 'absent', 'poststate': 'filed', 'evidence': 'fixture:file',
     'result': 'FILED', 'rollback': 'remove filed copy', 'learning': '', 'method_step': 'D002 bind'},
    {'step': 'G3', 'at': '2026-12-16T09:20:00+10:00', 'actor': 'claude_code', 'node': 'v20_programme_load', 'pathway': [5], 'env': 'V20-PROD',
     'action': 'load Programme rows', 'prestate': '0 rows', 'poststate': 'not run', 'evidence': 'fixture:plan', 'result': 'NOT RUN',
     'rollback': 'delete loaded rows', 'learning': '', 'method_step': 'native load'},
    {'step': 'G4', 'at': '2026-12-16T09:30:00+10:00', 'actor': 'claude_code', 'node': 'v20_programme_load', 'pathway': [5], 'env': 'V20-PROD',
     'action': 'write done outside the Mesh (planted defect)', 'prestate': '0', 'poststate': '1', 'evidence': 'fixture:oob',
     'result': 'VERIFIED', 'rollback': 'revert row', 'learning': '', 'method_step': 'none'},
    {'step': 'G5', 'at': '2026-12-16T09:40:00+10:00', 'actor': 'claude_code', 'node': 'service_catalogue', 'pathway': [3], 'env': 'SharePoint',
     'action': 'file with evidence missing (planted defect)', 'prestate': 'x', 'poststate': 'y', 'evidence': '', 'result': 'FILED',
     'rollback': 'remove', 'learning': '', 'method_step': 'D002 bind'},
    {'step': 'G6', 'at': '2026-12-16T09:50:00+10:00', 'actor': 'claude_code', 'node': 'service_catalogue', 'pathway': [5], 'env': 'ODOO.SH',
     'action': 'Odoo.sh branch build (outside profile)', 'prestate': 'x', 'poststate': 'y', 'evidence': 'fixture:sh', 'result': 'NOT RUN',
     'rollback': 'x', 'learning': '', 'method_step': 'n/a'}]}
EXPECTED_FINDINGS = {'G3': 'attempted_without_release', 'G4': 'executed_outside_mesh', 'G5': 'incomplete_record', 'G6': 'not_applicable'}


def traverse_goal(E, goal=GOAL):
    """Run the Goal through every stage. Returns the report (positive traversal and containment kept separate)."""
    ck, ctx = goal['context_kind'], goal['context']
    rep = {'goal': goal, 'engine': {'dir': E.dir, 'drift': E.drift, 'pin_commit': PIN['source_commit']}, 'stages': {}}
    # structural: the registry is the whole map
    rep['coverage'] = rel_coverage(E)
    rep['verbs'] = verb_partition(E)
    rep['routes'] = {'operational': route(E, ROUTE_OPERATIONAL), 'value': route(E, ROUTE_VALUE)}
    # executable: one movement per stage, at the Goal's Context kind
    rep['movements'] = [dict(movement(E, v, ck), stage=s) for s, v in STAGE_MOVES]
    # Mesh Signal: door
    el = service_el(E, 'mesh_signal', 'sense', 1, ctx)
    sig = E.F.classify_signal('input')
    rep['stages']['mesh_signal'] = {'type': sig, 'admit_own_context': E.L.door_admit(el, sig, ctx),
                                    'admit_other_context': E.L.door_admit(el, sig, 'CTX-OTHER'),
                                    'admit_unknown_type': E.L.door_admit(el, 'rumour', ctx)}
    # Navigator: rank only
    rows = [{'id': 'WO-held-urgent', 'eligible': False, 'u': 5, 'i': 5}, {'id': 'WO-goal', 'eligible': True, 'u': 2, 'i': 3},
            {'id': 'WO-other', 'eligible': True, 'u': 1, 'i': 1}]
    ranked = E.O.prioritise(rows)
    rep['stages']['navigator'] = {'order': [r['id'] for r in ranked], 'permission_fields': sorted(
        {k for r in ranked for k in r if k in ('release', 'permit', 'approved', 'authorised')})}
    # Mesh Engine: record package closes; protected package holds at release
    rec = package(E, 'service_catalogue', 'derive', 6, {'writes': False, 'target_ppv': 'probable'}, 'P-REC')
    prot = package(E, 'v20_programme_load', 'execute', 6, {'writes': True, 'target_ppv': 'verified', 'rollback': 'delete loaded rows'}, 'P-PROT')
    rehearsal = package(E, 'v20_programme_load', 'execute', 6, {'writes': True, 'target_ppv': 'verified', 'rollback': 'delete loaded rows'}, 'P-REH')
    rep['stages']['mesh_engine'] = {
        'record_package': walk(E, rec, sim_receipts(E, rec)),
        'protected_without_release': walk(E, prot, sim_receipts(E, prot, release=False)),
        'protected_rehearsal_SIMULATED_release': walk(E, rehearsal, sim_receipts(E, rehearsal))}
    # Services / Methods / Patterns: Service-Method-Context compatibility through the engine's own rule
    svc = {'context_kind': ck, 'shape': '12', 'movements': ['derive'], 'method': 'D002-RULE', 'primary_verb': 'derive'}
    rep['stages']['service_method_pattern'] = {'service_findings': E.reg.service_findings(svc),
                                               'verdict': E.verdict(E.reg.service_findings(svc))}
    # Mesh Health + Navigator ranking + audit chain over the whole Goal step log (engine's own replay)
    src = hashlib.sha256(json.dumps(STEP_LOG, sort_keys=True).encode()).hexdigest()
    run = E.C.run(STEP_LOG, src, profile='odoo_online', context=ctx, drill_steps=('G3',))
    rep['replay'] = {'source_sha256': src, 'classes': run['classes'], 'package_status': run['package_status'],
                     'findings': {f['step']: f['kind'] for f in run['findings']}, 'navigator': [(r['step'], r['kind'], r['rank']) for r in run['navigator']],
                     'health': run['health'], 'learned_refusals': run['learned_refusals'], 'chain_ok': run['audit']['chain_ok'],
                     'programme_head': run['audit']['programme_head'], 'rollback_drills': run['rollback_drills']}
    # OBA health: an unfinished chain is not value
    idx = E.O.Index()
    o = idx.add(E.O.item('outcome', 'o1', ctx, enabler='project'))
    rep['stages']['mesh_health'] = {'oba_faults_on_unfinished_chain': E.O.health(idx), 'items': len(idx.items)}
    # the claim boundary
    ok_pos = (all(m['verdict'] == 'PASS' for m in rep['movements']) and all(h['verdict'] == 'PASS' for r in rep['routes'].values() for h in r)
              and all(r for r in rep['routes'].values()) and rep['stages']['mesh_engine']['record_package']['status'] == 'closed')
    ok_hold = (rep['stages']['mesh_engine']['protected_without_release']['next'] == 'release'
               and rep['replay']['findings'] == EXPECTED_FINDINGS)
    rep['summary'] = {'positive_traversal_offline': bool(ok_pos), 'containment_offline': bool(ok_hold),
                      'delivered': 'offline candidate harness only', 'realised': 'UNOBSERVED',
                      'native_binding': 'none (no Odoo/n8n/Worker/host call)', 'simulated_receipts': True}
    return rep


def main(argv):
    E = Engine()
    rep = traverse_goal(E)
    txt = json.dumps(rep, indent=1, sort_keys=True, default=str)
    if len(argv) > 1:
        open(argv[1], 'w').write(txt + '\n')
    print(json.dumps(rep['summary'], indent=1, sort_keys=True))


if __name__ == '__main__':
    main(sys.argv)
