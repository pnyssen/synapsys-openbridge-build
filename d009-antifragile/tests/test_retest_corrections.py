"""SUPPLEMENT04 correction package: T01, T03, T10, T11, T14, T15, T22 and the optional-registry bypass challenge.
Each test states the SUPPLEMENT04 condition it answers. Fixtures prove the controls bite; they are not operational evidence."""
import json, os, shutil, sys, tempfile, unittest
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H); sys.path.insert(0, ROOT); sys.path.insert(0, H)
import engagement, mesh_events as M, affected_tests, return_consumer
from engagement import Admission, aperture, primary_trigger
from test_contract_binding import pkt, H as sha, ok
from test_operational import state, SC, tok, NOW, K

def scan(d, packets, returns=(), lookup=ok, budget=50, **kw):
    return M.scan_contract(packets, list(returns), lookup, d + "/st", d + "/o", budget, True, 1_000_000, entitled_contexts={"CTX-X"}, **kw)

def spent(d):
    with open(d + "/st/admissions.json") as f: return json.load(f)["spent"]

class Corr(unittest.TestCase):
    def setUp(s): s.d = tempfile.mkdtemp()
    def tearDown(s): shutil.rmtree(s.d)

    # T01 proactive discovery
    def test_t01_unaddressed_hot_packet_is_discovered_as_advisory_never_admitted(s):
        r = scan(s.d, [("u", pkt("u1", goal="someone else", priority="NOW"))], fixture_mode=True)
        s.assertEqual(r[0]["decision"], "DISCOVERED_UNADDRESSED_ADVISORY"); s.assertFalse(r[0]["admitted"]); s.assertEqual(r[0]["units"], 0)
        s.assertEqual(r[0]["authority"], "none"); s.assertIn("hot_work_object", r[0]["triggers"])
        s.assertFalse(os.path.exists(s.d + "/st/admissions.json"))                # nothing charged, nothing admitted
    def test_t01_unaddressed_without_trigger_or_malformed_is_still_ignored(s):
        r = scan(s.d, [("a", pkt("a", goal="x")), ("b", {"goal": "x"}), ("c", "junk")], fixture_mode=True)
        s.assertEqual([x["decision"] for x in r], ["IGNORED_NOT_ADDRESSED"] * 3)
    def test_t01_advisory_cap_bounds_discovery_noise(s):
        pk = [("u%d" % i, pkt("u%d" % i, goal="x", priority="NOW")) for i in range(30)]
        d = [x["decision"] for x in scan(s.d, pk, fixture_mode=True)]
        s.assertEqual(d.count("DISCOVERED_UNADDRESSED_ADVISORY"), 20); s.assertEqual(d.count("IGNORED_NOT_ADDRESSED"), 10)

    # T03 anticipatory assurance
    def test_t03_addressed_case_at_acceptance_distance_one_triggers_before_the_boundary(s):
        r = scan(s.d, [("p", pkt("p1", acceptance_distance=1))], fixture_mode=True)
        s.assertEqual(r[0]["trigger"], "acceptance_boundary"); s.assertEqual(r[0]["decision"], "ADMITTED")
        s.assertEqual(scan(s.d + "x", [("p", pkt("p2", acceptance_distance=2))], fixture_mode=True)[0]["decision"], "NO_TRIGGER")
    def test_t03_bool_is_not_a_distance(s):
        s.assertEqual(M.signals(pkt("b", acceptance_distance=True), [], ok, 0), [])

    # T10 corrected candidate
    def test_t10_changed_candidate_triggers_and_schedules_affected_tests(s):
        tm = affected_tests.build_map(ROOT, H)
        p = pkt("c1", candidate_tree_id="b" * 64, changed_paths=["engagement.py"])
        r = scan(s.d, [("p", p)], returns=[{"packet_id": "c1", "status": "PASS", "candidate_tree_id": "a" * 64}], fixture_mode=True, test_map=tm)
        s.assertEqual(r[0]["trigger"], "candidate_change"); s.assertEqual(r[0]["affected_reason"], "MAPPED")
        s.assertIn("test_operational.py", r[0]["affected_tests"]); s.assertNotIn("test_preservation.py", r[0]["affected_tests"])
    def test_t10_same_candidate_no_trigger_and_unmapped_path_widens_to_all_tests(s):
        p = pkt("c2", candidate_tree_id="a" * 64)
        s.assertEqual(scan(s.d, [("p", p)], returns=[{"packet_id": "c2", "status": "PASS", "candidate_tree_id": "a" * 64}], fixture_mode=True)[0]["decision"], "NO_TRIGGER")
        tm = affected_tests.build_map(ROOT, H)
        t, why = affected_tests.affected(["README.md"], tm); s.assertEqual(sorted(t), sorted(tm["tests"])); s.assertTrue(why.startswith("UNMAPPED"))
        t, why = affected_tests.affected([], tm); s.assertEqual(why, "NO_CHANGED_PATHS_GIVEN")

    # T11 Work Object separation
    def test_t11_distinct_work_objects_same_context_and_evidence_both_admitted_replay_suppressed(s):
        a = pkt("1", parent_work_object_id="WO-A", priority="NOW"); b = pkt("2", parent_work_object_id="WO-B", priority="NOW"); a2 = pkt("3", parent_work_object_id="WO-A", priority="NOW")
        r = scan(s.d, [("1", a), ("2", b), ("3", a2)], fixture_mode=True, work_object_contexts={"WO-A": "CTX-X", "WO-B": "CTX-X"})
        s.assertEqual([x["decision"] for x in r], ["ADMITTED", "ADMITTED", "DUPLICATE_NOOP"])

    # registry bypass challenge (D009 additional material challenge)
    def test_registry_optional_in_legacy_admit_is_a_confirmed_bypass_and_default_scanner_now_fails_closed(s):
        legacy = Admission(s.d + "/legacy", 9, entitled_contexts={"CTX-X"})                    # registry omitted, as the original optional config
        s.assertEqual(legacy.admit({"trigger": "hot_work_object"}, True, {"context": "CTX-X", "work_object": "WO-INVENTED", "evidence_pins": ["e"]}), "ADMITTED")
        r = scan(s.d, [("p", pkt("z", parent_work_object_id="WO-INVENTED", priority="NOW"))])  # production default, no registry supplied
        s.assertEqual(r[0]["decision"], "REJECT_NO_WORK_OBJECT_REGISTRY")
        closed = Admission(s.d + "/closed", 9, entitled_contexts={"CTX-X"}, registry_required=True)
        s.assertEqual(closed.admit({"trigger": "hot_work_object"}, True, {"context": "CTX-X", "work_object": "WO-X", "evidence_pins": ["e"]}), "REJECT_NO_WORK_OBJECT_REGISTRY")
    def test_registry_supplied_empty_dict_is_not_a_bypass(s):
        r = scan(s.d, [("p", pkt("z", parent_work_object_id="WO-X", priority="NOW"))], work_object_contexts={})
        s.assertEqual(r[0]["decision"], "REJECT_WORK_OBJECT_UNKNOWN")
    def test_operational_path_has_no_optional_registry(s):
        a = Admission(s.d, 10)
        os.environ["D009_ENGAGEMENT_KEY"] = K.decode()
        st = state(work_objects={"WO-2": {"context": "CTX-SS", "status": "open", "eligible": True, "odoo_state_revision": 0, "write_date": "x"}})   # WO-1 absent from the trusted registry
        s.assertEqual(a.admit_operational({"trigger": "hot_work_object"}, tok(), SC, st, NOW), "REJECT_WORK_OBJECT_UNKNOWN")

    # T14 / T15 proportional, caller-independent units
    def test_t14_units_are_proportional_and_one_decision_covers_all_triggers(s):
        p = pkt("m1", priority="NOW"); r = scan(s.d, [("p", p)], returns=[{"packet_id": "m1", "status": "FAIL"}, {"packet_id": "m1", "status": "HOLD"}], lookup=lambda x: None, fixture_mode=True)
        s.assertEqual(len(r), 1); s.assertEqual((r[0]["tier"], r[0]["units"]), ("material", 3))
        r2 = scan(s.d + "r", [("p", pkt("h1", priority="NOW"))], fixture_mode=True); s.assertEqual((r2[0]["tier"], r2[0]["units"]), ("routine", 1))
        s.assertEqual(spent(s.d), 3); s.assertEqual(spent(s.d + "r"), 1)
    def test_t15_units_cannot_be_supplied_by_caller_or_packet(s):
        a = Admission(s.d, 10); os.environ["D009_ENGAGEMENT_KEY"] = K.decode()
        sc = dict(SC, units=0, cost=0, per_event_cost=0)                                             # attempts to under-charge are ignored
        s.assertEqual(a.admit_operational({"trigger": "material_defect", "units": 0, "cost": 0}, tok(), sc, state(), NOW), "ADMITTED_OPERATIONAL")
        s.assertEqual(a.d["spent"], 3)
        s.assertEqual(a.admit_operational({"trigger": "not_a_trigger"}, tok(), SC, state(), NOW), "REJECT_UNKNOWN_TRIGGER")
    def test_t15_material_does_not_fit_a_two_unit_budget_routine_does(s):
        a = Admission(s.d, 2); os.environ["D009_ENGAGEMENT_KEY"] = K.decode()
        s.assertEqual(a.admit_operational({"trigger": "material_defect"}, tok(), SC, state(), NOW), "HELD_BUDGET")
        s.assertEqual(a.admit_operational({"trigger": "hot_work_object"}, tok(), SC, state(), NOW), "ADMITTED_OPERATIONAL")
    def test_primary_trigger_order_is_total_and_deterministic(s):
        s.assertEqual(primary_trigger(["hot_work_object", "material_defect", "acceptance_boundary"]), "material_defect")
        s.assertEqual(primary_trigger(["assurance_delay", "hot_work_object"]), "hot_work_object"); s.assertIsNone(primary_trigger(["x"]))
        s.assertEqual(aperture("unknown"), ("routine", 1))

    # T22 false completion gate
    def test_t22_marker_only_completion_is_held(s):
        b = b"status: D009_ASSURANCE_COMPLETE\nverdict: HOLD\n\n## Reviewer text\n(none)\n"
        import hashlib
        w = {"id": "w", "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
        g = return_consumer.completion_gate(return_consumer.consume(w, b)); s.assertEqual(g["gate"], "HOLD_FALSE_COMPLETION"); s.assertIn("COMPLETION_LABEL_OVERSTATES", g["flags"])
    def test_t22_unverified_or_mismatched_bytes_are_never_complete(s):
        s.assertEqual(return_consumer.completion_gate({"status": "UNVERIFIED_NOT_RETRIEVED", "flags": []})["gate"], "HOLD_NOT_VERIFIED")
        s.assertEqual(return_consumer.completion_gate({"status": "MISMATCH", "flags": []})["gate"], "HOLD_NOT_VERIFIED")
    def test_t22_clean_pass_with_execution_statement_is_only_a_candidate_never_acceptance(s):
        import hashlib
        b = b"status: REVIEWED\nverdict: PASS\n\nI executed 12 tests, all pass.\n\nverdict: PASS\n"
        w = {"id": "w", "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
        g = return_consumer.completion_gate(return_consumer.consume(w, b)); s.assertEqual(g["gate"], "COMPLETE_CANDIDATE_NOT_ACCEPTANCE"); s.assertEqual(g["flags"], [])

    def test_aperture_table_tiers_are_exactly_as_declared(s):
        for t in ("material_defect", "repeated_failure", "acceptance_boundary", "missing_evidence"): s.assertEqual(aperture(t), ("material", 3), t)
        for t in ("hot_work_object", "candidate_change", "corrected_return", "assurance_delay"): s.assertEqual(aperture(t), ("routine", 1), t)
    def test_changed_test_file_maps_to_itself_only(s):
        tm = affected_tests.build_map(ROOT, H); s.assertEqual(affected_tests.affected(["test_operational.py"], tm), (["test_operational.py"], "MAPPED"))
    def test_t22_verified_non_pass_verdict_without_flags_is_still_held(s):
        s.assertEqual(return_consumer.completion_gate({"status": "RETURN_PRESENT_VERIFIED", "verdict_last": "HOLD", "flags": []})["gate"], "HOLD_FALSE_COMPLETION")
    def test_t22_static_pass_without_execution_statement_is_held(s):
        s.assertEqual(return_consumer.completion_gate({"status": "RETURN_PRESENT_VERIFIED", "verdict_last": "PASS", "flags": ["PASS_WITHOUT_EXECUTION_STATEMENT"]})["gate"], "HOLD_FALSE_COMPLETION")

if __name__ == "__main__": unittest.main()
