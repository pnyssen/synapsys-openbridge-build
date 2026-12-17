"""Positive traversal (lawful movements pass) and containment (invalid movements held or refused). OFFLINE / CANDIDATE."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import traverse as T   # noqa: E402

E = T.Engine()
REG = E.reg


def rec(**kw):
    return T.package(E, 'n', kw.pop('verb', 'derive'), kw.pop('mode', 6), kw.pop('scope', {'writes': False, 'target_ppv': 'probable'}), kw.pop('pid', 'P'))


def prot(**kw):
    sc = {'writes': True, 'target_ppv': 'verified', 'rollback': 'revert'}
    sc.update(kw.pop('scope', {}))
    return T.package(E, 'n', 'execute', kw.pop('mode', 6), sc, kw.pop('pid', 'PP'))


def upto(pkg, stop):
    """Advance with valid simulated receipts until the next step is `stop`."""
    for st, who, rc in T.sim_receipts(E, pkg):
        if st == stop:
            return
        assert E.L.advance(pkg, st, who, rc, now=T.NOW)[0]


class Pin(unittest.TestCase):
    def test_engine_pinned_to_form_branch_commit(self):
        self.assertEqual(E.drift, [])
        self.assertEqual(T.PIN['source_commit'], 'ea637f2b87168dec19c40b2632f880e49d0d5c81')

    def test_drift_is_detected_not_ignored(self):
        import shutil, tempfile
        d = tempfile.mkdtemp()
        shutil.copytree(os.path.join(T.HERE, 'engine_pin'), os.path.join(d, 'e'))
        open(os.path.join(d, 'e', 'oba.py'), 'a').write('\n# drift\n')
        with self.assertRaises(T.EngineDrift):
            T.Engine(engine_dir=os.path.join(d, 'e'), allow_drift=False)


class Structural(unittest.TestCase):
    def test_shared_engine_counts(self):
        c = T.rel_coverage(E)
        self.assertEqual((c['nouns'], c['verbs'], c['rels']), (28, 27, 69))

    def test_every_declared_pair_passes_and_every_reverse_is_refused(self):
        c = T.rel_coverage(E)
        self.assertEqual((c['forward_refused'], c['reverse_accepted']), (0, 0))
        self.assertGreaterEqual(c['pairs'], 69)

    def test_operational_and_value_routes_exist_and_pass(self):
        for name, wp in (('op', T.ROUTE_OPERATIONAL), ('val', T.ROUTE_VALUE)):
            r = T.route(E, wp)
            self.assertTrue(r, name)
            self.assertTrue(all(h['verdict'] == 'PASS' and h['executes'] is False for h in r))
        rels = [h['rel'] for h in T.route(E, T.ROUTE_OPERATIONAL)]
        self.assertIn('REL.SERVICE_ENABLEMENT_METHOD', rels)
        self.assertIn('REL.METHOD_LINEAGE_PATTERN', rels)

    def test_no_route_for_unreachable_pair(self):
        # Mesh is reached only through the cross-cutting *_ALL overlays, which are not used for planning
        self.assertEqual(T.route(E, ['N.FRACTAL', 'N.MESH']), [])
        self.assertTrue(E.reg.edge_findings('REL.FRACTAL_EVIDENCE_ALL', 'N.FRACTAL', 'N.MESH') == [])   # the overlay itself is lawful

    def test_reversed_hop_refused(self):
        h = T.hop(E, 'REL.SERVICE_ENABLEMENT_METHOD', 'N.METHOD', 'N.SERVICE')
        self.assertEqual(h['verdict'], 'REFUSED')
        self.assertEqual(h['findings'][0][1], 'DIR1')

    def test_wrong_relationship_unknown_rel_unknown_noun_refused(self):
        self.assertEqual(T.hop(E, 'REL.SERVICE_ENABLEMENT_METHOD', 'N.SERVICE', 'N.PURPOSE')['findings'][0][1], 'REL1')
        self.assertEqual(T.hop(E, 'REL.NOPE', 'N.SERVICE', 'N.METHOD')['findings'][0][1], 'ID2')
        self.assertEqual(T.hop(E, 'REL.SERVICE_ENABLEMENT_METHOD', 'N.SERVICE', 'N.GHOST')['findings'][0][1], 'ID1')

    def test_cardinality_and_composition_contained(self):
        self.assertTrue(REG.cardinality_findings('REL.CONTEXT_COMPOSITION_PURPOSE', [('c1', 'p1'), ('c1', 'p2')]))
        self.assertTrue(REG.cardinality_findings('REL.CONTEXT_COMPOSITION_PURPOSE', [('c1', 'p1'), ('c2', 'p1')]))
        self.assertEqual(REG.cardinality_findings('REL.CONTEXT_COMPOSITION_PURPOSE', [('c1', 'p1'), ('c2', 'p2')]), [])
        self.assertTrue(REG.composition_findings('REL.CONTEXT_COMPOSITION_PURPOSE', [('a', 'b'), ('b', 'a')]))
        self.assertEqual(REG.composition_findings('REL.CONTEXT_COMPOSITION_PURPOSE', [('a', 'b'), ('b', 'c')]), [])


class Executable(unittest.TestCase):
    def test_stage_movements_pass_at_platform_kind(self):
        for s, v in T.STAGE_MOVES:
            self.assertEqual(T.movement(E, v, 'K-12')['verdict'], 'PASS', (s, v))

    def test_structural_verbs_are_held_not_executed(self):
        p = T.verb_partition(E)
        self.assertEqual((len(p['movement']), len(p['structural_hold_vb2']), p['total']), (12, 15, 27))
        for v in p['structural_hold_vb2']:
            self.assertEqual(T.movement(E, v, 'K-12')['verdict'], 'HELD', v)

    def test_unknown_verb_and_relationship_id_used_as_verb_refused(self):
        self.assertEqual(T.movement(E, 'teleport', 'K-12')['verdict'], 'REFUSED')
        self.assertEqual(T.movement(E, 'REL.SERVICE_ENABLEMENT_METHOD', 'K-12')['verdict'], 'REFUSED')

    def test_verb_outside_kind_refused(self):
        self.assertEqual(T.movement(E, 'evidences', 'K-6')['verdict'], 'REFUSED')
        self.assertEqual(T.movement(E, 'transform', 'K-8')['verdict'], 'REFUSED')
        self.assertEqual(T.movement(E, 'execute', 'K-1')['verdict'], 'REFUSED')
        self.assertEqual(T.movement(E, 'sense', 'K-99')['verdict'], 'REFUSED')

    def test_goal_at_offering_kind_is_partly_refused(self):
        v = [T.movement(E, v, 'K-6')['verdict'] for _, v in T.STAGE_MOVES]
        self.assertIn('REFUSED', v)
        self.assertIn('PASS', v)

    def test_service_method_context_binding(self):
        ok = {'context_kind': 'K-12', 'shape': '12', 'movements': ['derive'], 'method': 'D002-RULE', 'primary_verb': 'derive'}
        self.assertEqual(E.verdict(REG.service_findings(ok)), 'PASS')
        self.assertEqual(E.verdict(REG.service_findings(dict(ok, method=None))), 'HELD')
        self.assertEqual(E.verdict(REG.service_findings(dict(ok, primary_verb='teleport'))), 'REFUSED')
        self.assertEqual(E.verdict(REG.service_findings(dict(ok, shape='3', movements=['evidences']))), 'REFUSED')
        self.assertEqual(E.verdict(REG.service_findings(dict(ok, shape=None))), 'HELD')


class EngineSteps(unittest.TestCase):
    def test_record_package_closes_with_audit_chain(self):
        p = rec()
        r = T.walk(E, p, T.sim_receipts(E, p))
        self.assertEqual((r['status'], r['audit_ok']), ('closed', True))
        self.assertEqual(r['ppv_in_fixture_SIMULATED'], 'probable')

    def test_protected_write_without_release_holds_at_release(self):
        p = prot()
        r = T.walk(E, p, T.sim_receipts(E, p, release=False))
        self.assertEqual((r['status'], r['next']), ('active', 'release'))
        self.assertEqual([t['step'] for t in r['trace']], ['admit', 'method_bound'])
        self.assertTrue(all(t['ok'] for t in r['trace']))
        ok, why = E.L.advance(p, 'execute', 'worker', {'by': 'w', 'writer': 'w', 'ref': 'x'}, now=T.NOW)
        self.assertFalse(ok)
        self.assertIn('out of order', why)

    def test_simulated_release_walks_full_journey_and_stays_simulated(self):
        p = prot()
        r = T.walk(E, p, T.sim_receipts(E, p))
        self.assertEqual(r['status'], 'closed')
        self.assertIn('SIMULATED', p['journey'][2]['receipt']['by'])

    def test_out_of_order_and_wrong_actor_refused(self):
        p = rec()
        self.assertFalse(E.L.advance(p, 'execute', 'worker', {'by': 'w', 'ref': 'x'}, now=T.NOW)[0])
        self.assertFalse(E.L.advance(p, 'admit', 'worker', {'ref': 'x'}, now=T.NOW)[0])
        self.assertFalse(E.L.advance(p, 'admit', 'mesh_door', None, now=T.NOW)[0])

    def test_release_for_other_object_changed_scope_or_expired_refused(self):
        for over in ({'object': 'other'}, {'scope_sha': '0' * 64}, {'expires': '2026-12-15T00:00:00Z'}, {'by': ''}):
            p = prot()
            upto(p, 'release')
            self.assertFalse(E.L.advance(p, 'release', 'D007', T.sim_release(E, p, **over), now=T.NOW)[0], over)

    def test_scope_edit_after_release_voids_it(self):
        p = prot()
        upto(p, 'release')
        rel = T.sim_release(E, p)
        p['scope']['rollback'] = 'a different plan'
        self.assertFalse(E.L.advance(p, 'release', 'D007', rel, now=T.NOW)[0])

    def test_write_needs_rollback_plan_and_write_mode(self):
        p = prot(scope={'rollback': None})
        upto(p, 'release')
        ok, why = E.L.advance(p, 'release', 'D007', T.sim_release(E, p), now=T.NOW)
        self.assertFalse(ok)
        self.assertIn('rollback', why)
        q = prot(mode=1)
        upto(q, 'release')
        self.assertTrue(E.L.advance(q, 'release', 'D007', T.sim_release(E, q), now=T.NOW)[0])
        ok, why = E.L.advance(q, 'execute', 'worker', {'by': 'w', 'writer': 'w', 'ref': 'x'}, now=T.NOW)
        self.assertFalse(ok)
        self.assertIn('read-only', why)

    def test_write_needs_one_named_writer(self):
        p = prot()
        upto(p, 'execute')
        self.assertFalse(E.L.advance(p, 'execute', 'worker', {'by': 'w', 'ref': 'x'}, now=T.NOW)[0])

    def test_unapproved_resource_blocks_execute(self):
        p = rec()
        p['resources'][0]['approved'] = False
        upto(p, 'execute')
        ok, why = E.L.advance(p, 'execute', 'worker', {'by': 'w', 'ref': 'x'}, now=T.NOW)
        self.assertFalse(ok)
        self.assertIn('not approved', why)

    def test_executor_cannot_challenge_or_verify(self):
        p = prot()
        upto(p, 'challenge')
        self.assertFalse(E.L.advance(p, 'challenge', 'D009', {'by': 'worker-A', 'ref': 'c'}, now=T.NOW)[0])
        self.assertFalse(E.L.advance(p, 'challenge', 'D009', {'ref': 'c'}, now=T.NOW)[0])
        self.assertTrue(E.L.advance(p, 'challenge', 'D009', {'by': 'D009-sim', 'ref': 'c'}, now=T.NOW)[0])
        self.assertFalse(E.L.advance(p, 'verify', 'steward', {'by': 'worker-A', 'ref': 'v'}, now=T.NOW)[0])

    def test_second_writer_refused(self):
        p = prot()
        upto(p, 'execute')
        self.assertTrue(E.L.advance(p, 'execute', 'worker', {'by': 'w1', 'writer': 'w1', 'ref': 'x'}, now=T.NOW)[0])
        self.assertEqual(p['writer'], 'w1')
        p['journey'][4].update(state='pending')       # replay the step with a different writer
        self.assertFalse(E.L.advance(p, 'execute', 'worker', {'by': 'w2', 'writer': 'w2', 'ref': 'x'}, now=T.NOW)[0])

    def test_closed_package_takes_no_more_steps(self):
        p = rec()
        T.walk(E, p, T.sim_receipts(E, p))
        self.assertFalse(E.L.advance(p, 'close', 'mesh_navigator', {'ref': 'z'}, now=T.NOW)[0])

    def test_audit_tamper_detected_and_refusals_audited(self):
        p = rec()
        T.walk(E, p, T.sim_receipts(E, p))
        self.assertTrue(E.L.verify_audit(p)[0])
        p['audit'][1]['why'] = 'edited'
        self.assertFalse(E.L.verify_audit(p)[0])
        q = rec()
        E.L.advance(q, 'execute', 'worker', {'by': 'w', 'ref': 'x'}, now=T.NOW)
        self.assertEqual(q['audit'][-1]['ok'], False)
        self.assertTrue(q['refusals'])


class GoalTraversal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = T.traverse_goal(E)

    def test_door_admits_only_own_context_and_known_signal(self):
        s = self.r['stages']['mesh_signal']
        self.assertTrue(s['admit_own_context'][0])
        self.assertFalse(s['admit_other_context'][0])
        self.assertFalse(s['admit_unknown_type'][0])

    def test_navigator_ranks_never_permits(self):
        n = self.r['stages']['navigator']
        self.assertEqual(n['order'][-1], 'WO-held-urgent')
        self.assertEqual(n['permission_fields'], [])

    def test_summary_claims_stay_offline(self):
        s = self.r['summary']
        self.assertTrue(s['positive_traversal_offline'] and s['containment_offline'])
        self.assertEqual(s['realised'], 'UNOBSERVED')
        self.assertTrue(s['simulated_receipts'])

    def test_replay_contains_each_planted_defect(self):
        self.assertEqual(self.r['replay']['findings'], T.EXPECTED_FINDINGS)
        self.assertEqual(self.r['replay']['package_status'].get('closed'), 2)

    def test_out_of_mesh_change_ranks_first(self):
        self.assertEqual(self.r['replay']['navigator'][0][:2], ('G4', 'executed_outside_mesh'))

    def test_audit_chain_and_rollback_drill(self):
        self.assertTrue(self.r['replay']['chain_ok'])
        d = self.r['replay']['rollback_drills'][0]
        self.assertTrue(d['passed'] and d['simulated'])

    def test_replay_is_deterministic(self):
        self.assertEqual(T.traverse_goal(E)['replay']['programme_head'], self.r['replay']['programme_head'])

    def test_health_sees_refusals_and_unfinished_value_chain(self):
        self.assertTrue(self.r['replay']['learned_refusals'])
        f = list(self.r['stages']['mesh_health']['oba_faults_on_unfinished_chain'].values())[0]
        self.assertIn('outcome links to no benefit', f)

    def test_removing_step_log_defect_removes_finding(self):
        log = copy.deepcopy(T.STEP_LOG)
        log['steps'] = [s for s in log['steps'] if s['step'] != 'G4']
        run = E.C.run(log, 'x' * 64, profile='odoo_online', context='CTX-FIX', drill_steps=())
        self.assertNotIn('executed_outside_mesh', run['findings_by_kind'])

    def test_bare_word_is_not_a_release(self):
        run = E.C.run(copy.deepcopy(T.STEP_LOG), 'x' * 64, profile='odoo_online', context='CTX-FIX',
                      releases={'G3': {'ref': 'trust me'}}, drill_steps=())
        self.assertEqual({f['step']: f['kind'] for f in run['findings']}['G3'], 'attempted_without_release')


if __name__ == '__main__':
    unittest.main()
