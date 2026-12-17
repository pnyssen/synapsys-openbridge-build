"""Shared relationship rules (pure Python, no Odoo import): one definition, thin adapters on three surfaces.

Governed source: the Mesh registry (synapsys_mesh/data/mesh_registry_v0_3.json: 28 Nouns, 69 REL relationships,
196 clusters, K kinds with verb sets, 27 Verbs). Nothing here invents a rule: identity, direction, cardinality,
composition and Kinematic sets are READ from the registry; the few rules the registry does not state are marked
CANDIDATE and grant nothing.

Verdict model: a finding is (level, code, message). level FAIL = the relationship is wrong against a governed
definition; INCOMPLETE = a required fact is absent or unruled (never promoted to FAIL, never silently passed).
Adapters (all delegate to the functions below, so equivalent relationships get the same verdict everywhere):
  module   synapsys.service / synapsys.oba.link / synapsys.benefit constraints   -> module_*()
  mesh     fractal.perturbation_faults                                           -> mesh_edge_findings()
  migrate  loader_core.validate                                                  -> bundle_findings()
"""
import hashlib
import json
import os

RULES_API = 1          # bump when the adapter contract changes; the governed migration path pins it
FAIL, INCOMPLETE = 'FAIL', 'INCOMPLETE'
LINK_TYPES = ('DIRECT', 'INFLUENCES')   # V20 vocabulary. The catalogue word FOUNDS is read as DIRECT (mapping CANDIDATE).
_REG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'mesh_registry_v0_3.json')


def registry_sha256(path=_REG_PATH):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def f(level, code, msg):
    return (level, code, msg)


def fails(findings):
    return [x for x in findings if x[0] == FAIL]


# ---------------------------------------------------------------- registry binding
class Registry:
    """Read-only view of the governed registry. Everything below is derived from it."""

    def __init__(self, reg):
        self.els = {e['id']: e for e in reg['elements']}
        self.nouns = {i: e for i, e in self.els.items() if e['cls'] == 'N'}
        self.verbs = {e['label']: e for e in self.els.values() if e['cls'] == 'V'}
        self.modes = {'K-' + i.split('.K')[1]: frozenset(e.get('verbs') or [])
                      for i, e in self.els.items() if e['cls'] == 'K'}
        self.rels = {}
        for c in reg['clusters']:
            if not c['id'].startswith('MC-REL.'):
                continue
            d = {}
            for t, m in c['members']:
                d.setdefault(t, []).append(m)
            rid = c['id'][3:]
            e = self.els[rid]
            self.rels[rid] = {'from': tuple(d.get('from', ())), 'to': tuple(d.get('to', ())), 'card': e.get('card'),
                              'nature': e.get('nature'), 'boundary': e.get('boundary'), 'rules': e.get('rules') or []}
        self._labels = {e['label'].lower(): i for i, e in self.nouns.items()}

    @classmethod
    def load(cls, path=_REG_PATH):
        with open(path, encoding='utf-8') as fh:
            return cls(json.load(fh))

    # identity
    def resolve_noun(self, ref):
        if ref in self.nouns:
            return ref
        return self._labels.get(str(ref).lower())

    # edge: identity, existence, direction
    def edge_findings(self, rel_id, from_noun, to_noun):
        out = []
        a, b = self.resolve_noun(from_noun), self.resolve_noun(to_noun)
        if a is None:
            out.append(f(FAIL, 'ID1', 'unresolved Noun identity %r' % (from_noun,)))
        if b is None:
            out.append(f(FAIL, 'ID1', 'unresolved Noun identity %r' % (to_noun,)))
        rel = self.rels.get(rel_id)
        if rel is None:
            out.append(f(FAIL, 'ID2', 'unknown relationship %r' % (rel_id,)))
        if out:
            return out
        if a in rel['from'] and b in rel['to']:
            return []
        if b in rel['from'] and a in rel['to']:
            return [f(FAIL, 'DIR1', '%s declared %s -> %s, used %s -> %s' % (rel_id, rel['from'], rel['to'], a, b))]
        return [f(FAIL, 'REL1', '%s does not relate %s and %s' % (rel_id, a, b))]

    # cardinality over instances [(from_id, to_id)], registry card 'x:y' = from-side : to-side
    def cardinality_findings(self, rel_id, pairs):
        rel = self.rels.get(rel_id)
        if rel is None:
            return [f(FAIL, 'ID2', 'unknown relationship %r' % (rel_id,))]
        left, right = (rel['card'] or 'n:m').split(':')
        out, to_of, from_of = [], {}, {}
        for a, b in pairs:
            to_of.setdefault(a, set()).add(b)
            from_of.setdefault(b, set()).add(a)
        if right == '1':          # each from-instance has at most one to-instance
            out += [f(FAIL, 'CARD1', '%s: %s has %d targets, card %s' % (rel_id, a, len(s), rel['card']))
                    for a, s in sorted(to_of.items()) if len(s) > 1]
        if left == '1':           # each to-instance has at most one from-instance
            out += [f(FAIL, 'CARD1', '%s: %s has %d sources, card %s' % (rel_id, b, len(s), rel['card']))
                    for b, s in sorted(from_of.items()) if len(s) > 1]
        return out

    def composition_findings(self, rel_id, pairs):
        """Composition (nature 'composition') must be acyclic and a part may not be its own ancestor."""
        rel = self.rels.get(rel_id)
        if rel is None or rel['nature'] != 'composition':
            return []
        out, kids = [], {}
        for a, b in pairs:
            if a == b:
                out.append(f(FAIL, 'COMP1', '%s: %s composes itself' % (rel_id, a)))
            kids.setdefault(a, set()).add(b)

        def reach(x, seen):
            for y in kids.get(x, ()):
                if y in seen:
                    continue
                seen.add(y)
                reach(y, seen)
            return seen
        for a in sorted(kids):
            if a in reach(a, set()) and not any(a == o[2].split()[1] for o in out if o[1] == 'COMP1'):
                out.append(f(FAIL, 'COMP2', '%s: composition cycle through %s' % (rel_id, a)))
        return out

    # Kinematic: Verb identity and applicability by kind (registry K verb sets, not nested)
    def verb_findings(self, verb, kind=None):
        if verb not in self.verbs:
            return [f(FAIL, 'VB1', 'verb %r is not one of the %d governed verbs' % (verb, len(self.verbs)))]
        in_modes = [k for k, s in self.modes.items() if verb in s]
        if not in_modes:
            return [f(INCOMPLETE, 'VB2', 'verb %s is in no Kinematic kind (relation grammar; eligibility unruled)' % verb)]
        if kind and verb not in self.modes.get(kind, ()):
            return [f(FAIL, 'VB3', 'verb %s is not eligible for kind %s' % (verb, kind))]
        return []

    def movement_verbs(self):
        """The Verbs that move something (K-12 holds all 12). Relation-grammar and control Verbs are structural, not movements."""
        return frozenset(self.modes.get('K-12', ()))

    def shape_findings(self, shape, context_kind, movements=()):
        """Shape is never inferred from the Context kind: empty shape is INCOMPLETE. Shape set must sit inside the
        Context-kind set (candidate rule R-K3, follows from the kinematic contract) and cover declared movements."""
        out = []
        if not shape:
            return [f(INCOMPLETE, 'K1', 'shape is a GAP (Context kind %s gives eligibility, not shape)' % (context_kind,))]
        key = 'K-%s' % shape
        if key not in self.modes:
            return [f(FAIL, 'K0', 'shape %s is not a ruled shape' % shape)]
        sv = self.modes[key]
        if context_kind:
            if context_kind not in self.modes:
                out.append(f(FAIL, 'K0', 'Context kind %s is not a ruled kind' % context_kind))
            elif not sv <= self.modes[context_kind]:
                msg = 'shape %s allows %s outside Context kind %s' % (shape, sorted(sv - self.modes[context_kind]), context_kind)
                if rule_ruled('R-K3'):
                    out.append(f(FAIL, 'K3', msg))
                else:   # candidate: persists, holds execution, never silently passes or hard-fails before D002 rules
                    out.append(f(INCOMPLETE, 'K3', 'R-K3 unruled by D002 (candidate): ' + msg))
        else:
            out.append(f(INCOMPLETE, 'K3', 'Context kind unknown; shape fit unchecked'))
        for v in movements or ():
            out += self.verb_findings(v)
        unc = sorted(set(movements or ()) - sv)
        if unc:
            out.append(f(FAIL, 'K2', 'movements %s not covered by shape %s' % (unc, shape)))
        return out

    def service_findings(self, rec):
        """Service-Method-Context compatibility. rec: dict context_kind, shape, movements, method_kinds (kinds the
        Method is ruled for, if declared), primary_verb."""
        out = self.shape_findings(rec.get('shape'), rec.get('context_kind'), rec.get('movements') or ())
        if not rec.get('context_kind'):
            out.append(f(INCOMPLETE, 'S1', 'no Context'))
        if not rec.get('method'):
            out.append(f(INCOMPLETE, 'S2', 'no Method anchor'))
        mk = rec.get('method_kinds')
        if mk and rec.get('context_kind') and rec['context_kind'] not in mk:
            # No governed source binds a Method to kinds (registry: Method kind is via Shape only), so a declared mismatch is
            # reported as an unresolved candidate rule, never as a FAIL.
            out.append(f(INCOMPLETE, 'S3', 'CANDIDATE: Method declares kinds %s, Service Context kind %s (no governed Method-kind rule)' % (sorted(mk), rec['context_kind'])))
        pv = rec.get('primary_verb')
        if pv:
            out += [x for x in self.verb_findings(pv) if x[0] == FAIL or not rec.get('movements')]
        else:
            out.append(f(INCOMPLETE, 'V1', 'primary verb unbound'))
        return out


# ---------------------------------------------------------------- Value (OBA) relationships
def value_findings(reg, benefits, assets, links, outcomes=(), enabling=()):
    """benefits: {id: {chain, stage_chain, outcomes:[ids]}}; assets: {id: {chain}};
    links: [{benefit, asset, type, reason, ruling, chain}]; outcomes: {id: {chain, benefits}};
    enabling: [(asset_id, outcome_id)] (REL.ASSET_ENABLEMENT_OUTCOME instances).
    Uses registry cardinality: BENEFIT_REALISATION_ASSET n:1 (a Benefit realises at most one intended Asset)."""
    out = []
    direct = [(l['benefit'], l['asset']) for l in links if l.get('type') == 'DIRECT']
    out += reg.cardinality_findings('REL.BENEFIT_REALISATION_ASSET', direct)
    out += reg.cardinality_findings('REL.ASSET_ENABLEMENT_OUTCOME', list(enabling))
    for l in links:
        b, a = benefits.get(l['benefit']), assets.get(l['asset'])
        if b is None or a is None:
            out.append(f(FAIL, 'V0', 'link %s->%s: unresolved %s' % (l['benefit'], l['asset'], 'Benefit' if b is None else 'Asset')))
            continue
        if l.get('type') not in LINK_TYPES:
            out.append(f(FAIL, 'V1', 'link type %r is not DIRECT or INFLUENCES' % (l.get('type'),)))
        if l.get('type') == 'DIRECT':
            if b.get('chain') and a.get('chain') and b['chain'] != a['chain']:
                out.append(f(FAIL, 'V2', 'DIRECT link %s->%s crosses chains (%s, %s)' % (l['benefit'], l['asset'], b['chain'], a['chain'])))
            if not (l.get('reason') or l.get('ruling')):
                out.append(f(INCOMPLETE, 'V3', 'DIRECT link %s->%s has no contribution basis (reason or ruling)' % (l['benefit'], l['asset'])))
            if l.get('evidence_state') in ('none', 'None', ''):
                out.append(f(INCOMPLETE, 'V8', 'DIRECT link %s->%s is designated but its contribution is unevidenced (evidence_state none)' % (l['benefit'], l['asset'])))
    for bid, b in benefits.items():
        if b.get('stage_chain') and b.get('chain') and b['stage_chain'] != b['chain']:
            out.append(f(FAIL, 'V4', 'Benefit %s stage is in chain %s, Benefit in chain %s' % (bid, b['stage_chain'], b['chain'])))
        if not b.get('outcomes'):
            out.append(f(INCOMPLETE, 'V5', 'Benefit %s has no Outcome (REL.OUTCOME_REALISATION_BENEFIT)' % bid))
        for oid in b.get('outcomes') or ():
            o = outcomes.get(oid) if outcomes else None
            if outcomes and o is None:
                out.append(f(FAIL, 'V0', 'Benefit %s names unresolved Outcome %s' % (bid, oid)))
            elif o and o.get('chain') and b.get('chain') and o['chain'] != b['chain']:
                out.append(f(FAIL, 'V6', 'Benefit %s (chain %s) realises Outcome %s of chain %s' % (bid, b['chain'], oid, o['chain'])))
        if not any(l['benefit'] == bid and l.get('type') == 'DIRECT' for l in links):
            out.append(f(INCOMPLETE, 'V7', 'Benefit %s has no DIRECT link to an intended Asset' % bid))
    return out


# ---------------------------------------------------------------- adapters
_REG = None


def registry():
    global _REG
    if _REG is None:
        _REG = Registry.load()
    return _REG


def module_service_findings(rec):          # synapsys.service constraint
    return registry().service_findings(rec)


def module_link_findings(rec):             # synapsys.oba.link constraint
    out = []
    if rec['type'] not in LINK_TYPES:
        out.append(f(FAIL, 'V1', 'link type %r is not DIRECT or INFLUENCES' % rec['type']))
    if rec['type'] == 'DIRECT':
        if rec.get('benefit_chain') and rec.get('asset_chain') and rec['benefit_chain'] != rec['asset_chain']:
            out.append(f(FAIL, 'V2', 'DIRECT link crosses chains (%s, %s)' % (rec['benefit_chain'], rec['asset_chain'])))
        if not (rec.get('reason') or rec.get('ruling')):
            out.append(f(INCOMPLETE, 'V3', 'DIRECT link has no contribution basis (reason or ruling)'))
    return out


def mesh_edge_findings(edge):               # Mesh edge / health row
    r, out = registry(), []
    if 'semantic_movement' in edge:
        out += semantic_movement_findings(edge['semantic_movement'], edge)
    if edge.get('rel'):
        out += r.edge_findings(edge['rel'], edge.get('from'), edge.get('to'))
    if edge.get('verb') is not None and (edge.get('context_kind') or edge.get('shape') is not None):
        out += r.verb_findings(edge['verb'], edge.get('context_kind'))
    if edge.get('shape') is not None or edge.get('movements'):
        out += r.shape_findings(edge.get('shape'), edge.get('context_kind'), edge.get('movements') or ())
    if edge.get('link_type') is not None:
        out += module_link_findings({'type': edge['link_type'], 'benefit_chain': edge.get('benefit_chain'),
                                     'asset_chain': edge.get('asset_chain'), 'reason': edge.get('reason'),
                                     'ruling': edge.get('ruling')})
    return out


def bundle_findings(bundle):                # migration bundle: same functions, plus dependency closure
    r, out = registry(), []
    recs = bundle.get('records') or {}
    ids = {m: {x.get('id') for x in rows} for m, rows in recs.items()}
    for row in recs.get('synapsys.service', []):
        v = row.get('vals') or {}
        for x in r.shape_findings(v.get('shape'), v.get('context_kind'), v.get('movements') or ()):
            out.append((x[0], x[1], 'synapsys.service %s: %s' % (row.get('id'), x[2])))
    for row in recs.get('synapsys.oba.link', []):
        v = row.get('vals') or {}
        for x in module_link_findings({'type': v.get('type'), 'benefit_chain': v.get('benefit_chain'),
                                       'asset_chain': v.get('asset_chain'), 'reason': v.get('reason'),
                                       'ruling': v.get('ruling')}):
            out.append((x[0], x[1], 'synapsys.oba.link %s: %s' % (row.get('id'), x[2])))
    refs = {('synapsys.oba.link', 'benefit_id'): 'synapsys.benefit', ('synapsys.oba.link', 'asset_id'): 'synapsys.asset',
            ('synapsys.benefit', 'stage_id'): 'synapsys.value.chain.stage',
            ('synapsys.benefit', 'chain_id'): 'synapsys.value.chain', ('synapsys.asset', 'chain_id'): 'synapsys.value.chain',
            ('synapsys.outcome', 'chain_id'): 'synapsys.value.chain',
            ('synapsys.value.chain.stage', 'chain_id'): 'synapsys.value.chain'}
    for (model, fld), target in refs.items():
        for row in recs.get(model, []):
            ref = (row.get('vals') or {}).get(fld)
            if isinstance(ref, int) and ref not in ids.get(target, set()):
                out.append(f(FAIL, 'DEP1', '%s %s.%s -> %s %s not in bundle (dependency closure)' % (model, row.get('id'), fld, target, ref)))
    out += fractal_bundle_findings(recs.get('synapsys.fractal', []))
    if 'semantic_movements' in bundle:
        out += semantic_bundle_findings(bundle['semantic_movements'])
    direct = [((x.get('vals') or {}).get('benefit_id'), (x.get('vals') or {}).get('asset_id'))
              for x in recs.get('synapsys.oba.link', []) if (x.get('vals') or {}).get('type') == 'DIRECT']
    out += r.cardinality_findings('REL.BENEFIT_REALISATION_ASSET', direct)
    return out


# ---------------------------------------------------------------- load manifest (dependency-closed candidate)
def manifest_findings(m):
    """Candidate load manifest: unresolved identities, missing relationship dependencies, inconsistent composition,
    incomplete OBA links. Reads only the manifest; invents nothing. Stage lives on the Benefit (native model)."""
    out = []
    recs = m.get('records') or []
    by = {}
    for i, r in enumerate(recs):
        if not (r.get('source') or r.get('v19_id') or r.get('id')):
            out.append(f(FAIL, 'M1', 'record %d (%s) has no source identity' % (i, r.get('model'))))
        by.setdefault(r.get('model'), []).append(r)
    chains = {r['key'] for r in by.get('synapsys.value.chain', [])}
    stages = {r['key']: r for r in by.get('synapsys.value.chain.stage', [])}
    for k, s in stages.items():
        if s.get('chain') and s['chain'] not in chains:
            out.append(f(FAIL, 'M2', 'stage %s names chain %s not in manifest' % (k, s['chain'])))
    def keyed(model):    # a record with no identity is reported (M1) and cannot be referenced; it never crashes the check
        return {r['v19_id']: r for r in by.get(model, []) if r.get('v19_id') is not None}
    ben, out_, asset = keyed('synapsys.benefit'), keyed('synapsys.outcome'), keyed('synapsys.asset')
    for r in by.get('synapsys.outcome', []):
        if r.get('chain') not in chains:
            out.append(f(FAIL, 'M3', 'Outcome %s names chain %s not in manifest' % (r.get('v19_id'), r.get('chain'))))
        if r.get('stage'):
            out.append(f(FAIL, 'M4', 'Outcome %s carries a stage; the native Outcome has chain_id only (stage is on the Benefit)' % r.get('v19_id')))
    for bid, r in ben.items():
        if r.get('chain') not in chains:
            out.append(f(FAIL, 'M3', 'Benefit %s names chain %s not in manifest' % (bid, r.get('chain'))))
        st = r.get('stage')
        if not st:
            out.append(f(INCOMPLETE, 'M5', 'Benefit %s has no stage' % bid))
        elif st not in stages:
            out.append(f(FAIL, 'M2', 'Benefit %s stage %s not in manifest' % (bid, st)))
        elif stages[st].get('chain') and stages[st]['chain'] != r.get('chain'):
            out.append(f(FAIL, 'V4', 'Benefit %s stage %s is in chain %s, Benefit in %s' % (bid, st, stages[st]['chain'], r.get('chain'))))
        for oid in r.get('outcomes') or ():
            if oid not in out_:
                out.append(f(FAIL, 'M6', 'Benefit %s realises Outcome %s not in manifest' % (bid, oid)))
        if not r.get('outcomes'):
            out.append(f(INCOMPLETE, 'V5', 'Benefit %s has no Outcome' % bid))
    for a in asset.values():
        if a.get('rights_confirmed') is not True:
            out.append(f(INCOMPLETE, 'M7', 'Asset %s rights unverified' % a['v19_id']))
    links = by.get('synapsys.oba.link', [])
    for l in links:
        if l.get('type') == 'FOUNDS':
            out.append(f(INCOMPLETE, 'F1', 'catalogue term FOUNDS on link %s->%s; mapping to DIRECT is unruled, load it only after a ruling' % (l.get('benefit'), l.get('asset'))))
            l['type'] = 'DIRECT'      # evaluated as DIRECT (candidate reading) on a copy; native surfaces still reject FOUNDS
        if l.get('benefit') not in ben:
            out.append(f(FAIL, 'M8', 'OBA link names Benefit %s not in manifest' % l.get('benefit')))
        if l.get('asset') not in asset:
            out.append(f(FAIL, 'M8', 'OBA link names Asset %s not in manifest' % l.get('asset')))
    chain_of = {i: r.get('chain') for i, r in ben.items()}
    a_chain = {i: r.get('chain') for i, r in asset.items()}
    out += value_findings(registry(),
                          {i: {'chain': r.get('chain'), 'stage_chain': (stages.get(r.get('stage')) or {}).get('chain'),
                               'outcomes': r.get('outcomes')} for i, r in ben.items()},
                          {i: {'chain': r.get('chain')} for i, r in asset.items()},
                          [dict(l) for l in links], {i: {'chain': r.get('chain')} for i, r in out_.items()},
                          [tuple(e) for e in m.get('enabling') or ()])
    for r in by.get('synapsys.service', []):
        if r.get('shape'):
            out.append(f(FAIL, 'M9', 'service %s shape set as a value; it must stay a candidate until ruled' % r.get('code')))
        for d in r.get('dependency_services') or ():
            if d not in (m.get('service_codes_present') or ()):
                out.append(f(FAIL, 'M10', 'service %s depends on %s not present' % (r.get('code'), d)))
        if r.get('shape_candidate') is None and not r.get('shape'):
            out.append(f(INCOMPLETE, 'K1', 'service %s shape unset' % r.get('code')))
    if m.get('status') != 'CANDIDATE_NOT_RELEASED' and not (m.get('authority') or {}).get('d007_release'):
        out.append(f(FAIL, 'M11', 'released status without D007 release'))
    if not m.get('rollback'):
        out.append(f(FAIL, 'M12', 'no rollback'))
    return out


# ---------------------------------------------------------------- persistence versus autonomous execution
def eligibility(findings):
    """Separate two questions that one verdict must not conflate.
    persist: may the record be stored as a candidate (information capture)? Only a FAIL prevents it.
    execute: may a Flow movement run on it autonomously? A FAIL or any required INCOMPLETE prerequisite prevents it.
    holds: the INCOMPLETE prerequisites that hold execution (never promoted to FAIL, never silently dropped)."""
    bad = [x for x in findings if x[0] == FAIL]
    holds = [x for x in findings if x[0] == INCOMPLETE and not x[2].startswith('CANDIDATE')]
    cand = [x for x in findings if x[0] == INCOMPLETE and x[2].startswith('CANDIDATE')]
    return {'persist': not bad, 'execute': not bad and not holds, 'blocked_by': bad, 'holds': holds, 'candidate_notes': cand}


def semantic_execution_findings(verb, context_kind=None, movement=None, outer=None):
    """Execution needs a qualified semantic binding for a movement Verb. Structural relationships (relation-grammar Verbs,
    Benefit->Asset links, containment) are not movements and are never held here. Without an explicit envelope a movement
    Verb is held (SEM0); with one it is checked by the same resolver as every other entry point, which still holds on SEM11
    until a ruling adopts the binding."""
    if verb is None or verb not in registry().movement_verbs():
        return []
    if movement is None:
        return [f(INCOMPLETE, 'SEM0', 'movement verb %s has no qualified semantic binding' % verb)]
    o = {'verb': verb}
    if context_kind is not None:
        o['context_kind'] = context_kind
    return semantic_movement_findings(movement, dict(outer or {}, **o))


def module_service_eligibility(rec):
    return eligibility(registry().service_findings(rec) + semantic_execution_findings(
        rec.get('primary_verb'), rec.get('context_kind'), rec.get('semantic_movement')))


def mesh_edge_eligibility(edge):
    return eligibility(mesh_edge_findings(edge) + ([] if 'semantic_movement' in edge else semantic_execution_findings(
        edge.get('verb'), edge.get('context_kind'), None)))


def bundle_execution_eligibility(bundle):
    """Execution eligibility of a migration bundle: movement-Verb Services without a semantic envelope are held."""
    out = list(bundle_findings(bundle))
    have = {(m.get('target') or {}).get('id') for m in (bundle.get('semantic_movements') or []) if isinstance(m, dict)}
    for row in (bundle.get('records') or {}).get('synapsys.service', []):
        v = row.get('vals') or {}
        if v.get('primary_verb') and row.get('id') not in have:
            out += [(x[0], x[1], 'synapsys.service %s: %s' % (row.get('id'), x[2]))
                    for x in semantic_execution_findings(v.get('primary_verb'), v.get('context_kind'), None)]
    return eligibility(out)


# ---------------------------------------------------------------- Fractal (FRACTAL_CONTRACT_v1.1, CURRENT 2026-11-30)
# Candidate rules become enforcing FAILs only when D002 files a ruling. An entry is {'path': WM path, 'sha256': hash};
# empty until that ruling exists. Nothing here is a ruling by this lane.
RULINGS = {}


def rule_ruled(name):
    """A ruling counts only when its entry was authenticated by verify_ruling (bytes read back, sha256 recomputed and
    equal, the rule name present in the text). A bare path+sha claim never lifts a hold."""
    r = RULINGS.get(name)
    return bool(r and r.get('path') and _is_sha(r.get('sha256')) and r.get('verified_sha256') == r.get('sha256'))


def verify_ruling(name, path, sha256, read_bytes):
    """Authenticate a filed ruling. read_bytes(path) -> bytes of the filed document (e.g. a byte-preserving WM read).
    Returns (ok, reason). On success RULINGS[name] is set; on failure nothing changes."""
    import hashlib
    if not _is_sha(sha256):
        return False, 'sha256 is not a 64-hex digest'
    try:
        data = read_bytes(path)
    except Exception as e:                                   # unreadable is not ruled
        return False, 'ruling not readable: %s' % e
    if not isinstance(data, (bytes, bytearray)) or not data:
        return False, 'ruling empty or not bytes'
    if hashlib.sha256(data).hexdigest() != sha256:
        return False, 'recomputed sha256 differs from the claimed one'
    if name.encode() not in data:
        return False, 'ruling text does not name %s' % name
    RULINGS[name] = {'path': path, 'sha256': sha256, 'verified_sha256': sha256}
    return True, 'verified'


SIGNALS = ('observed', 'empirical', 'precession')   # Steward 2 Nov 10:23, reaffirmed 30 Nov
SUPERSEDED_SIGNALS = ('perturbation',)               # kernel v4.2 still lists it; v1.1 makes it an ecosystem behaviour, not a Signal slot
ATTRIBUTES = ('canonical', 'intelligence', 'adaptability')
EFFECTS = ('positive', 'negative', 'neutral', 'unobserved')
MODALITIES = ('text', 'voice', 'image', 'number', 'record')   # physical modality; distinct from Signal class
EXPRESSIONS = ('expression', 'measurement', 'realisation')
SEVERITY = ('ok', 'watch', 'gap', 'breach')
PPV_ORDER = ('none', 'potential', 'probable', 'verified')


def fractal_findings(node, parent=None, _seen=None, evidence=None):
    """Recursive conformance of one fractal node and its children (same contract at every scale, no copied authority).
    node: {id, signal, attributes{canonical,intelligence,adaptability}, expressions{..}, severity, ppv, rollup{..},
           authority, self_authorising, authority_from, children[]}"""
    _seen = set() if _seen is None else _seen
    out, nid = [], node.get('id')
    if nid in _seen:
        return [f(FAIL, 'FR0', 'node %s repeats in its own tree (cycle)' % nid)]
    _seen = _seen | {nid}
    sig = (node.get('signal') or '').lower()
    if not sig:
        out.append(f(INCOMPLETE, 'FR1', 'node %s has no Signal' % nid))
    elif sig in SUPERSEDED_SIGNALS:
        out.append(f(INCOMPLETE, 'FR1', 'CANDIDATE: node %s uses Signal %r; Fractal Contract v1.1 reads Perturbation as an ecosystem behaviour (Signal is Observed, Empirical, Precession); unresolved against kernel v4.2' % (nid, sig)))
    elif sig not in SIGNALS:
        out.append(f(FAIL, 'FR1', 'node %s Signal %r is not Observed, Empirical or Precession' % (nid, sig)))
    attrs = node.get('attributes')
    if attrs is None:
        out.append(f(INCOMPLETE, 'FR2', 'node %s has no Attributes' % nid))
    else:
        if not isinstance(attrs, dict):
            out.append(f(FAIL, 'FR2', 'node %s Attributes collapsed to a single value; Canonical, Intelligence and Adaptability are independent and disagreement is preserved' % nid))
        else:
            miss = [a for a in ATTRIBUTES if attrs.get(a) is None]
            if miss:
                out.append(f(INCOMPLETE, 'FR2', 'node %s Attributes missing %s (an empty leg counts as 0, never averaged away)' % (nid, miss)))
    ex = node.get('expressions')
    if ex is not None and isinstance(ex, dict):
        for k, v in ex.items():
            if k not in EXPRESSIONS:
                out.append(f(FAIL, 'FR3', 'node %s Expression %r is not Expression, Measurement or Realisation' % (nid, k)))
        if ex.get('realisation') is not None and ex.get('realisation') == ex.get('expression') and node.get('claims_identical'):
            out.append(f(INCOMPLETE, 'FR4', 'CANDIDATE: Expressions are correlated with Realisation, not identical; one-to-one reading unconfirmed'))
    out += _effect_findings(node, nid, ex, evidence)
    if node.get('native_realisation_claim') and node.get('observation') is None:
        out.append(f(INCOMPLETE, 'FR7', 'node %s native Realisation is Observed Outcome but its evidence is free text; no typed observation reference is bound, so the claim is held, not accepted' % nid))
    out += _modality_findings(node, nid, evidence)
    if node.get('self_authorising'):
        out.append(f(FAIL, 'FR5', 'node %s self-authorises; a node is addressable and callable, never self-authorising' % nid))
    if parent is not None and node.get('authority_from') == 'parent':
        out.append(f(FAIL, 'FR5', 'node %s copies authority from parent %s; the same contract applies at every scale without copying authority' % (nid, parent.get('id'))))
    kids = node.get('children') or []
    if node.get('rollup') is not None:
        exp = _rollup(kids)
        got = node['rollup']
        for k in ATTRIBUTES + ('ppv', 'severity'):
            if got.get(k) != exp.get(k):
                out.append(f(FAIL, 'FR6', 'node %s roll-up %s is %r, children give %r (severity MAX, PPV MIN, legs MIN; empty child counts)' % (nid, k, got.get(k), exp.get(k))))
    for ch in kids:
        out += fractal_findings(ch, node, _seen, evidence)
    return out


_HEX64 = frozenset('0123456789abcdef')


def _is_sha(x):
    return isinstance(x, str) and len(x) == 64 and set(x) <= _HEX64


def _is_ref(r):
    return (isinstance(r, dict) and isinstance(r.get('db'), str) and r.get('db') and isinstance(r.get('model'), str)
            and r.get('model') and isinstance(r.get('id'), int) and not isinstance(r.get('id'), bool) and r['id'] > 0)


def _effect_findings(node, nid, ex, evidence):
    """FR7. An observed effect (positive, negative, neutral) needs a typed observation reference resolved against
    authoritative evidence whose subject, Context, effect, measurement and time agree with the node. A bare Realisation
    label is not evidence. A potential effect is a different field and needs none. evidence(kind, key) -> record|None."""
    out = []
    pot = node.get('potential_effect')
    if pot is not None and pot not in EFFECTS:
        out.append(f(FAIL, 'FR7', 'node %s potential_effect %r is not positive, negative, neutral or unobserved' % (nid, pot)))
    eff = node.get('effect')
    if eff is None:
        return out
    if eff not in EFFECTS:
        return out + [f(FAIL, 'FR7', 'node %s effect %r is not positive, negative, neutral or unobserved' % (nid, eff))]
    if eff == 'unobserved':
        return out
    obs = node.get('observation')
    if obs is None:
        return out + [f(INCOMPLETE, 'FR7', 'node %s asserts a %s effect with no typed observation reference; UNOBSERVED is not neutral and a Realisation label is not evidence' % (nid, eff))]
    if not isinstance(obs, dict) or not _is_ref(obs.get('ref')):
        return out + [f(FAIL, 'FR7', 'node %s observation reference is not a typed (db, model, positive id)' % nid)]
    if evidence is None:
        return out + [f(INCOMPLETE, 'FR7', 'node %s observation %s is not resolved: no authoritative evidence adapter supplied' % (nid, obs['ref']))]
    rec = evidence('observation', (obs['ref']['db'], obs['ref']['model'], obs['ref']['id']))
    if rec is None:
        return out + [f(INCOMPLETE, 'FR7', 'node %s observation %s does not resolve in authoritative evidence' % (nid, obs['ref']))]
    for k, want in (('subject', nid), ('effect', eff), ('context', node.get('context'))):
        if want is not None and rec.get(k) != want:
            out.append(f(FAIL, 'FR7', 'node %s observation %s %s is %r, node says %r' % (nid, obs['ref'], k, rec.get(k), want)))
    if rec.get('measurement') is None or isinstance(rec.get('measurement'), bool):
        out.append(f(FAIL, 'FR7', 'node %s observation %s carries no measurement' % (nid, obs['ref'])))
    elif 'measurement' in obs and obs['measurement'] != rec['measurement']:
        out.append(f(FAIL, 'FR7', 'node %s measurement %r differs from the observed record %r' % (nid, obs['measurement'], rec['measurement'])))
    if not rec.get('observed_at'):
        out.append(f(FAIL, 'FR7', 'node %s observation %s carries no observation time' % (nid, obs['ref'])))
    return out


def _modality_findings(node, nid, evidence):
    """FR8. A cross-modal derivation needs structured provenance: source modality, both linked nodes, source hash,
    derivation identity, fidelity and Context; the source hash is verified against authoritative evidence."""
    out = []
    mod = node.get('modality')
    if mod is not None and mod not in MODALITIES:
        out.append(f(FAIL, 'FR8', 'node %s modality %r is not text, voice, image, number or record' % (nid, mod)))
    src = node.get('derived_from')
    if src is None or src == mod:
        return out
    if src not in MODALITIES:
        return out + [f(FAIL, 'FR8', 'node %s derived_from %r is not a modality' % (nid, src))]
    pv = node.get('provenance')
    if pv is None:
        return out + [f(INCOMPLETE, 'FR8', 'node %s is derived across modalities (%s -> %s) without provenance' % (nid, src, mod))]
    if not isinstance(pv, dict):
        return out + [f(FAIL, 'FR8', 'node %s provenance is not a structured record (a bare value is not provenance)' % nid)]
    bad = []
    if pv.get('source_modality') != src:
        bad.append('source_modality %r != derived_from %r' % (pv.get('source_modality'), src))
    if not _is_sha(pv.get('source_sha256')):
        bad.append('source_sha256 is not a 64-hex digest')
    if not (isinstance(pv.get('derivation_id'), str) and pv['derivation_id'].strip()):
        bad.append('no derivation identity')
    fid = pv.get('fidelity')
    if isinstance(fid, bool) or not isinstance(fid, (int, float)) or not 0 <= fid <= 1:
        bad.append('fidelity is not a number in [0,1]')
    if pv.get('target_node') != nid:
        bad.append('target_node %r is not this node' % (pv.get('target_node'),))
    if pv.get('source_node') is None or pv.get('source_node') == nid:
        bad.append('source_node missing or self-referential')
    if node.get('context') is not None and pv.get('context') != node.get('context'):
        bad.append('context %r != node context %r' % (pv.get('context'), node.get('context')))
    if bad:
        return out + [f(FAIL, 'FR8', 'node %s provenance invalid: %s' % (nid, '; '.join(bad)))]
    if evidence is None:
        return out + [f(INCOMPLETE, 'FR8', 'node %s provenance source hash is unverified: no authoritative evidence adapter supplied' % nid)]
    rec = evidence('source', pv['source_sha256'])
    if rec is None:
        return out + [f(INCOMPLETE, 'FR8', 'node %s source %s does not resolve in authoritative evidence' % (nid, pv['source_sha256'][:12]))]
    if rec.get('modality') != src or rec.get('node') != pv['source_node']:
        out.append(f(FAIL, 'FR8', 'node %s source evidence is %r/%r, provenance claims %r/%r' % (nid, rec.get('modality'), rec.get('node'), src, pv['source_node'])))
    return out



def _rollup(children):
    if not children:
        return {'canonical': 0.0, 'intelligence': 0.0, 'adaptability': 0.0, 'ppv': 'none', 'severity': 'gap'}
    legs = {k: min(((c.get('attributes') or {}).get(k) or 0.0) for c in children) for k in ATTRIBUTES}
    ppv = min((c.get('ppv') or 'none' for c in children), key=lambda v: PPV_ORDER.index(v) if v in PPV_ORDER else 0)
    sev = max((c.get('severity') or 'ok' for c in children), key=lambda v: SEVERITY.index(v) if v in SEVERITY else 0)
    legs.update({'ppv': ppv, 'severity': sev})
    return legs


def fractal_node_from_vals(rid, v):
    """Map a synapsys.fractal record (free-text fields) to the node shape. The Signal is read from the first word of
    its text only when that word is a vocabulary term; otherwise it is unclassified (None), never guessed."""
    first = ((v.get('signal') or '').strip().split() or [''])[0].strip(':,.').lower()
    sig = first if first in SIGNALS + SUPERSEDED_SIGNALS else None
    return {'id': rid, 'signal': sig,
            'attributes': {a: v.get(a) for a in ATTRIBUTES},
            'expressions': {k: v.get(k) for k in EXPRESSIONS if v.get(k) is not None},
            'context': v.get('context_id'),
            'subject': (v.get('res_model'), v.get('res_id')),
            # Native fields only: there is no effect, modality or provenance column, so none is fabricated. A native
            # Observed Outcome is a claim whose evidence is free text; it holds until a typed observation is bound.
            'native_realisation_claim': v.get('realisation') == 'outcome',
            'parent_ref': v.get('parent_id')}


def fractal_bundle_findings(rows):
    """Recursive Fractal rules over bundle rows (parent_id builds the tree). Free text is never classified by guess."""
    out, byid = [], {}
    for row in rows:
        byid[row.get('id')] = fractal_node_from_vals(row.get('id'), row.get('vals') or {})
    for nid, n in byid.items():          # cycle via parent_id
        seen, cur = set(), nid
        while cur is not None and cur in byid:
            if cur in seen:
                out.append(f(FAIL, 'FR0', 'synapsys.fractal %s is in a parent cycle' % nid))
                break
            seen.add(cur)
            cur = byid[cur]['parent_ref']
    for nid, n in byid.items():
        if n['parent_ref'] is not None and n['parent_ref'] not in byid:
            continue                       # dependency closure is reported by DEP1
        for x in fractal_findings({k: v for k, v in n.items() if k != 'parent_ref'}):
            if x[1] != 'FR0':
                out.append((x[0], x[1], 'synapsys.fractal %s: %s' % (nid, x[2])))
    return out


def module_fractal_findings(rid, vals, parent_chain):
    """Module constraint view of one synapsys.fractal record: parent chain cycle plus the node rules. parent_chain is the
    list of ancestor ids (nearest first)."""
    out = []
    if rid is not None and rid in parent_chain:
        out.append(f(FAIL, 'FR0', 'fractal %s is its own ancestor (parent cycle)' % rid))
    n = fractal_node_from_vals(rid, vals)
    n.pop('parent_ref', None)
    return out + [x for x in fractal_findings(n) if x[1] != 'FR0']

# Form reweave candidate (non-authorising; review only)
from collections import defaultdict, deque



def semantic_findings(reg, edge):
    """Use Registry.verb_findings; resolve explicit, typed subject references.
    Evidence and Context/rights are caller-provided observations, not trusted
    merely because a fixture includes them. Native adapters must resolve them.
    """
    out = []
    def add(level, code, message):
        out.append((level, code, message))
    if not isinstance(edge, dict):
        return [(FAIL, 'SEM12', 'Malformed semantic movement envelope')]
    if edge.get('verb') != 'challenge':
        return [(INCOMPLETE, 'SEM0', 'No qualified semantic binding for this verb')]
    a, b = edge.get('source') or {}, edge.get('target') or {}
    if not isinstance(a, dict) or not isinstance(b, dict):
        return [(FAIL, 'SEM12', 'Malformed semantic endpoint')]
    kind = edge.get('context_kind')
    if not kind:
        add(INCOMPLETE, 'SEM1', 'Context kind missing')
    else:
        out.extend(reg.verb_findings('challenge', kind))
    if a.get('role') != 'Challenge' or b.get('role') not in ('Service', 'Pattern'):
        add(INCOMPLETE, 'SEM2', 'Endpoint roles outside candidate scope')
        return out
    if a.get('model') != 'synapsys.fractal' or a.get('edge') != 'CHALLENGES':
        add(FAIL, 'SEM3', 'Challenge must be an explicitly classified Fractal edge')
    expected_model = {'Service':'synapsys.service','Pattern':'synapsys.pattern'}[b['role']]
    if b.get('model') != expected_model:
        add(FAIL, 'SEM4', 'Target role/model mismatch')
    for node in (a,b):
        if not isinstance(node.get('id'), int) or isinstance(node.get('id'), bool) or node['id'] <= 0:
            add(INCOMPLETE, 'SEM5', 'Stable endpoint identity missing')
    if not a.get('evidence_ref'):
        add(INCOMPLETE, 'SEM6', 'Evidence reference missing')
    if not a.get('context') or not b.get('context'):
        add(INCOMPLETE, 'SEM7', 'Context unresolved')
    elif a['context'] != b['context']:
        add(FAIL, 'SEM7', 'Cross-Context challenge needs separately qualified binding')
    if (a.get('subject_model'), a.get('subject_id')) != (b.get('model'), b.get('id')):
        add(FAIL, 'SEM8', 'Fractal subject does not resolve to target')
    if a.get('claims_authority'):
        add(FAIL, 'SEM9', 'Challenge cannot decide or grant authority')
    if edge.get('rights_state') != 'verified' or edge.get('evidence_state') != 'verified':
        add(INCOMPLETE, 'SEM10', 'Rights/evidence require independently resolved native observations')
    # No ruling for this candidate: always hold execution even if fixture passes.
    if not rule_ruled('SEM11'):          # lifts only when D002 files an adoption ruling (path + sha256) in RULINGS
        add(INCOMPLETE, 'SEM11', 'Candidate binding not adopted; review only')
    return out


def review_eligible(findings):
    return all(level == INCOMPLETE and code == 'SEM11' for level, code, _ in findings) and bool(findings)


def affected_closure(changed, dependencies, known_nodes, max_nodes=100000):
    """Transitive reverse dependencies: dependency -> dependent. No unproved
    absence of impact. Missing node or oversized graph returns explicit hold.
    Known_nodes must come from the exact pinned source graph.
    """
    known = set(known_nodes)
    if not set(changed) <= known:
        return {'state':'INCOMPLETE','affected':[], 'unresolved':sorted(set(changed)-known)}
    reverse = defaultdict(set)
    unknown = set()
    for prerequisite, dependent in dependencies:
        unknown.update({prerequisite, dependent}-known)
        reverse[prerequisite].add(dependent)
    if unknown:
        return {'state':'INCOMPLETE','affected':[], 'unresolved':sorted(unknown)}
    seen, q = set(), deque(sorted(set(changed)))
    while q:
        n = q.popleft()
        if n in seen:
            continue
        seen.add(n)
        if len(seen) > max_nodes:
            return {'state':'INCOMPLETE','affected':sorted(seen), 'unresolved':['closure limit']}
        q.extend(sorted(reverse[n]-seen))
    return {'state':'CANDIDATE_CLOSURE','affected':sorted(seen), 'unresolved':[]}

# Appended to relationship_rules.py by prepare_integration.py.
# Explicit candidate envelopes only. No authority, adoption or native effect.


def semantic_movement_findings(movement, outer=None):
    if not isinstance(movement, dict):
        return [f(FAIL, 'SEM12', 'Malformed semantic movement envelope')]
    if any(not isinstance(movement.get(k), dict) for k in ('source', 'target')):
        return [f(INCOMPLETE, 'SEM12', 'Typed semantic endpoints required')]
    if movement.get('context_kind') is not None and not isinstance(movement['context_kind'], str):
        return [f(FAIL, 'SEM12', 'Malformed Context kind')]
    if outer:
        for key in ('verb', 'context_kind'):
            if outer.get(key) is not None and outer[key] != movement.get(key):
                return [f(FAIL, 'SEM13', 'Semantic envelope conflicts with outer ' + key)]
    # The previous semantic_findings always holds execution on SEM11.
    return semantic_findings(registry(), movement)


def module_semantic_findings(movement):
    """Entry point for a future entitled native adapter. Not a live model constraint."""
    return semantic_movement_findings(movement)


def semantic_bundle_findings(movements):
    """Candidate envelope qualification; native loader schema remains to be qualified."""
    if not isinstance(movements, list) or not movements:
        return [f(INCOMPLETE, 'SEM12', 'Nonempty semantic movement list required')]
    return [finding for movement in movements for finding in semantic_movement_findings(movement)]


def registry_impact(raw, changed):
    """Derive explicit dependencies, not a parallel registry or complete native impact proof."""
    elements = raw.get('elements') or []
    clusters = raw.get('clusters') or []
    ids = [e['id'] for e in elements] + [c['id'] for c in clusters]
    if len(set(ids)) != len(ids):
        return {'state': 'INCOMPLETE', 'affected': [], 'unresolved': ['duplicate registry identity']}
    by_verb = {e['label']: e['id'] for e in elements if e['cls'] == 'V'}
    edges = [(member, c['id']) for c in clusters for _, member in c['members']]
    for e in elements:
        if e['cls'] == 'K':
            for verb in e.get('verbs', []):
                if verb not in by_verb:
                    return {'state': 'INCOMPLETE', 'affected': [], 'unresolved': [verb]}
                edges.append((by_verb[verb], e['id']))
    result = affected_closure(changed, edges, ids)
    result.update({'scope': 'EXPLICIT_REGISTRY_ONLY', 'native_impact_verified': False,
                   'node_count': len(ids), 'edge_count': len(edges)})
    return result


# ---- reuse measurement semantics (candidate for D002-MFD / D004; SB-02 BEN-SS-REUSE-001)
# Registration is not reuse; "affected" is not proven application. Only a source-verified application of a PRE-EXISTING
# Asset/Method/Pattern counts, once per record, with Context/rights fit and evidence. Everything else is unresolved or excluded.
REUSE_RELATIONS = ('registered', 'affected', 'applied')


def reuse_classification(rec):
    """rec: {relation: registered|affected|applied|None, pre_existing: bool|None, context_ok: bool|None,
    rights_ok: bool|None, evidence_ref: str|None, source_verified: bool|None}.
    Returns ('COUNTED'|'EXCLUDED'|'UNRESOLVED', reason). Unknown is never read as absence of reuse."""
    rel = rec.get('relation')
    if rel not in REUSE_RELATIONS:
        return ('UNRESOLVED', 'no recorded relation to an Asset/Method/Pattern (link coverage gap, not absence of reuse)')
    if rel == 'registered':
        return ('EXCLUDED', 'registration by this record is creation, not reuse')
    if rel == 'affected':
        return ('UNRESOLVED', 'affected is not proven application')
    if rec.get('pre_existing') is False:
        return ('EXCLUDED', 'applied item was new, not previously existing')
    for key, why in (('pre_existing', 'pre-existence'), ('context_ok', 'Context fit'), ('rights_ok', 'rights'),
                     ('source_verified', 'source verification')):
        if rec.get(key) is not True:
            return ('UNRESOLVED', '%s not established' % why)
    if not rec.get('evidence_ref'):
        return ('UNRESOLVED', 'evidence missing')
    return ('COUNTED', 'source-verified application of a pre-existing item')


def reuse_pop_identity(x):
    """The population side of the identity check, symmetric with reuse_identity: (db, model, positive int id), nothing else.
    True, 1.0 and '1' are not ids even though True == 1 and 1.0 == 1 would otherwise match a contribution."""
    if not isinstance(x, (tuple, list)) or len(x) != 3:
        return None
    db, model, rid = x
    for part in (db, model):               # a name is non-empty text with no leading/trailing or whitespace-only form
        if not isinstance(part, str) or not part or part != part.strip():
            return None
    if type(rid) is not int or rid <= 0:
        return None
    return (db, model, rid)


def reuse_identity(rec):
    """Verified source identity (database, model, record id). Numeric ids are meaningless across models or databases, so a
    record without all three, or not marked verified, has no identity and is never accepted."""
    src = rec.get('source')
    if not isinstance(src, dict):
        return None
    db, model, rid = src.get('db'), src.get('model'), src.get('id')
    if src.get('verified') is not True:
        return None
    return reuse_pop_identity((db, model, rid))


def reuse_resolve_record(contribs):
    """All contributions of ONE record resolved together, independent of order. Returns (verdict, reason).
    A verified prior application counts once unless verified applications contradict each other; creation-only
    exclusion needs complete verified coverage; anything unknown stays unresolved (never read as absence)."""
    res = [reuse_classification(c) for c in contribs]
    applied = [c for c in contribs if c.get('relation') == 'applied' and c.get('source_verified') is True]
    pre = {c.get('pre_existing') for c in applied if c.get('pre_existing') is not None}
    if pre == {True, False}:
        return ('UNRESOLVED', 'material contradiction between verified applications (pre-existing and new)')
    if any(v == 'COUNTED' for v, _ in res):
        return ('COUNTED', 'source-verified application of a pre-existing item')
    if any(v == 'UNRESOLVED' for v, _ in res):
        return ('UNRESOLVED', next(r for v, r in res if v == 'UNRESOLVED'))
    # everything is an exclusion (registration or a new item): needs complete verified coverage to stand
    if all(c.get('source_verified') is True for c in contribs) and all(c.get('coverage_complete') is True for c in contribs):
        return ('EXCLUDED', 'creation only, with complete verified coverage')
    return ('UNRESOLVED', 'exclusion not supported by complete verified coverage')


def reuse_measure(records, population=None):
    """records: contribution rows (several may share one identity). population: explicit in-scope identities
    [(db, model, id), ...]. Result is independent of row order; same numeric id in different models stays distinct.
    share_counted is a number only when the population is declared and nothing is unresolved or mis-identified."""
    groups, errors = {}, []
    for r in records:
        ident = reuse_identity(r)
        if ident is None:
            errors.append('contribution without verified source identity')
            continue
        groups.setdefault(ident, []).append(r)
    pop = None
    if population is not None:
        if not isinstance(population, (list, tuple, set, frozenset)):
            errors.append('population is not a collection of identities')
            population = []
        pop = set()
        for x in population:
            ident = reuse_pop_identity(x)
            if ident is None:
                errors.append('malformed population identity %r' % (x,))
            elif ident in pop:
                errors.append('duplicate population identity %r' % (ident,))
            pop.add(ident) if ident is not None else None
    if pop is not None:
        for ident in sorted(groups, key=repr):
            if ident not in pop:
                errors.append('foreign identity %r not in population' % (ident,))
        groups = {k: v for k, v in groups.items() if k in pop}
    verdicts = {k: reuse_resolve_record(v)[0] for k, v in groups.items()}
    out = {'COUNTED': 0, 'EXCLUDED': 0, 'UNRESOLVED': 0}
    for v in verdicts.values():
        out[v] += 1
    if pop is not None:
        missing = sorted(pop - set(verdicts), key=repr)
        out['UNRESOLVED'] += len(missing)        # a population row with no contribution is unknown, not zero
        out['missing_population_rows'] = len(missing)
    out['total'] = out['COUNTED'] + out['EXCLUDED'] + out['UNRESOLVED']
    out['errors'] = errors
    determinable = pop is not None and pop and not out['UNRESOLVED'] and not errors
    out['share_counted'] = (out['COUNTED'] / len(pop)) if determinable else None
    return out


# ---------------------------------------------------------------- native evidence adapters (existing V20 models only)
NATIVE_OBSERVATION_MODEL = 'synapsys.outcome'
NATIVE_EFFECTS = ('positive', 'negative', 'neutral')


def native_evidence(read, db, gaps=None):
    """Resolver for fractal_findings(evidence=...) over the EXISTING native models: synapsys.outcome (observed, observed_date,
    ppv, context_id, measure) and synapsys.fractal.benefit (effect_direction). read(model, id) -> dict of field values or None.
    No parallel observation register. A native Outcome carries no observed value field, so a measurement cannot be resolved
    and the observation stays unresolved (INCOMPLETE) until D002/D004 rule where the observed value lives.
    Every reason a reference does not resolve is appended to gaps."""
    gaps = [] if gaps is None else gaps

    def resolve(kind, key):
        if kind != 'observation':
            return None
        d, m, i = key
        if d != db or m != NATIVE_OBSERVATION_MODEL:
            gaps.append('ref (%s, %s) is not a %s record in %s' % (d, m, NATIVE_OBSERVATION_MODEL, db))
            return None
        o = read(m, i)
        if not o:
            gaps.append('outcome %s not found' % i)
            return None
        if not o.get('observed'):
            gaps.append('outcome %s is not observed by a human' % i)
            return None
        if o.get('ppv') not in ('probable', 'verified'):
            gaps.append('outcome %s PPV %r is below probable' % (i, o.get('ppv')))
            return None
        if not o.get('observed_date'):
            gaps.append('outcome %s has no observed_date' % i)
            return None
        links = [l for l in (o.get('fractal_benefit_links') or []) if l.get('effect_direction') in NATIVE_EFFECTS]
        if len(links) != 1:
            gaps.append('outcome %s has %d usable Fractal-Benefit effect_direction links (need exactly one)' % (i, len(links)))
            return None
        if o.get('measurement') is None:
            gaps.append('native synapsys.outcome has no observed measurement field')
            return None
        return {'subject': links[0].get('fractal_id'), 'context': o.get('context'), 'effect': links[0]['effect_direction'],
                'measurement': o['measurement'], 'observed_at': o['observed_date']}
    resolve.gaps = gaps
    return resolve


def native_challenge_envelope(fractal, target, context_kind):
    """Model-qualified semantic movement envelope from NATIVE rows: fractal = synapsys.fractal values, target = the record
    it points at ({'model','id','context','role'}). Free-text evidence is not an evidence reference, and rights are not
    resolvable from these models, so both stay unresolved rather than being asserted."""
    return {'verb': 'challenge', 'context_kind': context_kind,
            'rights_state': 'unresolved',
            'evidence_state': 'unresolved',      # native evidence_state is a free label, not an independently verified state
            'source': {'role': 'Challenge', 'model': 'synapsys.fractal', 'edge': fractal.get('edge'), 'id': fractal.get('id'),
                       'context': fractal.get('context'), 'evidence_ref': None,
                       'subject_model': fractal.get('res_model'), 'subject_id': fractal.get('res_id')},
            'target': {'role': target.get('role'), 'model': target.get('model'), 'id': target.get('id'), 'context': target.get('context')}}
