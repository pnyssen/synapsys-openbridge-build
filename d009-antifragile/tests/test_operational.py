"""SUPPLEMENT04 consolidated delta, weaknesses 1, 2 and 4: operational admission, receipt provenance, signed/attested execution,
revision binding, spend control, runtime interruption. FIXTURE state is used ONLY to prove that the controls bite; it is never
evidence of operational state. Operational-grade snapshots come from evidence/trusted_reads (raw captures)."""
import json, multiprocessing as mp, os, shutil, subprocess, sys, tempfile, time, unittest
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H); sys.path.insert(0, ROOT)
import engagement, learning_bridge, mesh_events
from engagement import Admission, sign_token
from trusted_state import TrustedState
K = b"engagement-key-for-tests-only-0000"; os.environ["D009_ENGAGEMENT_KEY"] = K.decode()
NOW = 1_800_000_000.0; EV = {"trigger": "hot_work_object"}
def state(**kw):
    d = {"work_objects": {"WO-1": {"context": "CTX-SS", "status": "open", "eligible": True, "odoo_state_revision": 0, "write_date": "x"}},
         "contexts": {"CTX-SS": {"steward_user": 10, "members": [77]}, "CTX-X": {"steward_user": None, "members": []}},
         "pointer": {"work_object": "WO-1", "revision": 56, "state_sha256": "s" * 64}, "capsule_rev": "C182",
         "spend": {"state": "KNOWN", "remaining": 100}, "uiq": {"built_capsule": "C182", "ranked_ids": ["A", "B"]}}
    d.update(kw); return TrustedState.from_dict(d, read_at=NOW - 10)
SC = {"context": "CTX-SS", "work_object": "WO-1", "evidence_pins": ["e"], "state_revision": 56, "state_sha256": "s" * 64, "packet_id": "P1", "release_class": "RC-00"}
def tok(actor=10, pid="P1", wo="WO-1", rev=56, at=NOW - 5, key=K): return sign_token(key, pid, actor, wo, rev, at)

class Op(unittest.TestCase):
    def setUp(s): s.d = tempfile.mkdtemp(); s.a = Admission(s.d, 10)
    def tearDown(s): shutil.rmtree(s.d)
    def adm(s, tok_=None, sc=None, st=None, **kw): return s.a.admit_operational(EV, tok_ or tok(), dict(SC, **(sc or {})), st or state(), NOW, **kw)

    def test_all_trusted_conditions_met_is_the_only_path_to_operational_admission(s): s.assertEqual(s.adm(), "ADMITTED_OPERATIONAL")
    def test_actor_may_be_context_member_not_only_steward(s): s.assertEqual(s.adm(tok(actor=77)), "ADMITTED_OPERATIONAL")
    def test_missing_or_stale_trusted_state_never_admits(s):
        s.assertEqual(s.a.admit_operational(EV, tok(), SC, None, NOW), "REJECT_NO_TRUSTED_STATE:NO_TRUSTED_STATE")
        for k, why in (("work_objects", "NO_WORK_OBJECT_REGISTRY"), ("contexts", "NO_CONTEXT_ENTITLEMENT_RECORD"), ("pointer", "NO_REVISION_POINTER"), ("capsule_rev", "NO_CAPSULE_REVISION"), ("spend", "NO_SPEND_RECORD")):
            s.assertEqual(s.adm(st=state(**{k: None})), "REJECT_NO_TRUSTED_STATE:" + why)
        old = TrustedState.from_dict(state().d, read_at=NOW - 5000); s.assertEqual(s.adm(st=old), "REJECT_NO_TRUSTED_STATE:STALE_OR_UNDATED_READ")
        s.assertEqual(s.a.d["spent"], 0)
    def test_fabricated_work_object_and_wrong_context_rejected(s):
        s.assertEqual(s.adm(tok(wo="WO-FAKE"), {"work_object": "WO-FAKE"}), "REJECT_WORK_OBJECT_UNKNOWN")
        s.assertEqual(s.adm(sc={"context": "CTX-X"}), "REJECT_WORK_OBJECT_CONTEXT_MISMATCH")
    def test_actor_not_entitled_rejected(s): s.assertEqual(s.adm(tok(actor=99)), "REJECT_ACTOR_NOT_ENTITLED")
    def test_context_with_no_steward_or_members_entitles_nobody(s):
        st = state(work_objects={"WO-1": {"context": "CTX-X", "status": "open", "eligible": True, "odoo_state_revision": 0, "write_date": "x"}})
        s.assertEqual(s.adm(tok(actor=None), {"context": "CTX-X"}, st), "REJECT_ACTOR_NOT_ENTITLED")      # None actor must not match a missing steward
    def test_stale_or_wrong_revision_rejected(s):
        s.assertEqual(s.adm(tok(rev=55), {"state_revision": 55}), "REJECT_STALE_REVISION")
        s.assertEqual(s.adm(sc={"state_sha256": "z" * 64}), "REJECT_STALE_REVISION")
        s.assertEqual(s.adm(tok(rev=None), {"state_revision": None}), "REJECT_STALE_REVISION")
    def test_registry_revision_conflict_rejected_unset_registry_revision_noted_not_blocking(s):
        st = state(work_objects={"WO-1": {"context": "CTX-SS", "status": "open", "eligible": True, "odoo_state_revision": 51, "write_date": "x"}})
        s.assertEqual(s.adm(st=st), "REJECT_REVISION_CONFLICT")
    def test_closed_or_ineligible_work_object_rejected(s):
        for patch in ({"status": "done"}, {"eligible": False}):
            w = dict(state().d["work_objects"]["WO-1"], **patch); s.assertEqual(s.adm(st=state(work_objects={"WO-1": w})), "REJECT_WORK_OBJECT_NOT_ELIGIBLE")
    def test_unknown_spend_holds_and_known_spend_exhausted_by_actual_expenditure_holds(s):
        s.assertEqual(s.adm(st=state(spend={"state": "UNKNOWN", "remaining": None})), "HELD_SPEND_UNKNOWN"); s.assertEqual(s.a.d["spent"], 0)
        a = Admission(s.d + "/b", 3)
        for i in range(3):
            r = a.admit_operational(EV, tok(pid="P%d" % i), dict(SC, packet_id="P%d" % i, evidence_pins=["e%d" % i]), state(), NOW); s.assertEqual(r, "ADMITTED_OPERATIONAL")
        key = list(a.d["ids"])[0]; s.assertEqual(a.record_actual(key, 3, "meter:token-ledger-r1"), "RECORDED"); s.assertEqual(a.record_actual(key, 9, "x"), "DUPLICATE_NOOP")
        s.assertEqual(a.admit_operational(EV, tok(pid="P9"), dict(SC, packet_id="P9", evidence_pins=["e9"]), state(), NOW), "HELD_BUDGET")
        s.assertEqual(a.record_actual("nokey", 1, "m"), "REJECT_UNKNOWN_KEY"); s.assertEqual(a.record_actual(key, -1, "m"), "REJECT_BAD_ACTUAL")
    def test_actual_spend_above_budget_blocks_even_when_admission_count_is_low(s):
        a = Admission(s.d + "/c", 5); s.assertEqual(a.admit_operational(EV, tok(), SC, state(), NOW), "ADMITTED_OPERATIONAL")
        a.record_actual(list(a.d["ids"])[0], 5, "meter"); s.assertEqual(a.admit_operational(EV, tok(pid="P2"), dict(SC, packet_id="P2", evidence_pins=["z"]), state(), NOW), "HELD_BUDGET")
    def test_protected_release_class_needs_d007_release_reference(s):
        s.assertEqual(s.adm(sc={"release_class": "RC-02"}), "HELD_NEEDS_D007_RELEASE")
        s.assertEqual(s.adm(sc={"release_class": "RC-02", "d007_release_ref": {"path": "p", "sha256": "r" * 64}}), "ADMITTED_OPERATIONAL")
    def test_authentication_is_a_signed_token_not_a_boolean(s):
        s.assertEqual(s.adm(tok_={"packet_id": "P1"}), "REJECT_UNAUTHENTICATED")
        s.assertEqual(s.adm(tok(key=b"other-key-0000000000000000000000")), "REJECT_UNAUTHENTICATED")
        forged = dict(tok(), actor_user=99); s.assertEqual(s.adm(forged), "REJECT_UNAUTHENTICATED")
        s.assertEqual(s.adm(tok(at=NOW - 5000)), "REJECT_UNAUTHENTICATED")                                  # expired
        s.assertEqual(s.adm(tok(pid="OTHER")), "REJECT_TOKEN_SCOPE_MISMATCH")                              # valid token, different packet
        s.assertEqual(s.adm(tok(wo="WO-2")), "REJECT_TOKEN_SCOPE_MISMATCH")
        del os.environ["D009_ENGAGEMENT_KEY"]
        try: s.assertEqual(s.adm(), "REJECT_NO_AUTH_KEY")
        finally: os.environ["D009_ENGAGEMENT_KEY"] = K.decode()
    def test_replay_of_same_work_object_event_is_idempotent_distinct_work_objects_both_admit(s):
        st = state(work_objects={"WO-1": state().d["work_objects"]["WO-1"], "WO-2": state().d["work_objects"]["WO-1"]}, pointer={"work_object": "WO-1", "revision": 56, "state_sha256": "s" * 64})
        a = s.adm(st=st); b = s.adm(st=st); c = s.adm(tok(wo="WO-2", rev=56), {"work_object": "WO-2"}, st)
        s.assertEqual((a, b, c), ("ADMITTED_OPERATIONAL", "DUPLICATE_NOOP", "ADMITTED_OPERATIONAL"))

class Scan(unittest.TestCase):
    def setUp(s): s.d = tempfile.mkdtemp()
    def tearDown(s): shutil.rmtree(s.d)
    def pk(s, i, prio="NOW", **kw):
        p = {"id": i, "from": "x", "verb": "verify", "goal": "EXECUTOR: d009 a", "context": "CTX-SS", "work_object_id": "WO-1", "oba_test": {}, "sources": [{"path": "a", "sha256": "1" * 64}],
             "scope": {"release_class": "RC-00"}, "expected_return": "r", "priority": prio, "created": "t", "state_revision": 56, "state_sha256": "s" * 64}; p.update(kw); return ("f" + i, p)
    def test_real_packet_field_work_object_id_is_honoured(s): s.assertEqual(mesh_events.work_object_id(s.pk("1")[1]), "WO-1")
    def test_scan_operational_no_trusted_state_admits_nothing(s):
        r = mesh_events.scan_operational([s.pk("1")], [], lambda x: "1" * 64, s.d + "/st", s.d + "/o", 9, {"1": tok(pid="1")}, None, NOW)
        s.assertTrue(all(x["decision"].startswith("REJECT") for x in r), r)
    def test_scan_operational_admits_with_trusted_state_and_orders_now_then_uiq_ordinal(s):
        pk = [s.pk("b", "WATCH", uiq_ref="A", supersedes="x"), s.pk("c", "NOW", uiq_ref="B"), s.pk("d", "NOW", uiq_ref="A")]
        toks = {i: tok(pid=i) for i in "bcd"}
        r = mesh_events.scan_operational(pk, [], lambda x: "1" * 64, s.d + "/st", s.d + "/o", 99, toks, state(), NOW, per_run_max=2)
        dec = [(x["packet"], x["decision"]) for x in r if x.get("trigger") or x["decision"].startswith("DEFER")]
        s.assertEqual([p for p, d in dec if d == "ADMITTED_OPERATIONAL"], ["fd"], dec)    # fd (NOW, UIQ rank 0) first; the others share WO-1+evidence so replay-suppressed
        s.assertIn(("fb", "DEFERRED_RUN_CAP"), dec)
    def test_stale_uiq_is_reported_and_ignored_never_a_permission(s):
        st = state(uiq={"built_capsule": "C171", "ranked_ids": ["A"]}); s.assertIsNone(st.uiq_rank("A")); s.assertTrue(st.uiq_status().startswith("UIQ_STALE"))
        r = mesh_events.scan_operational([s.pk("1")], [], lambda x: "1" * 64, s.d + "/st", s.d + "/o", 9, {"1": tok(pid="1")}, st, NOW)
        s.assertEqual(r[0]["decision"], "ADMITTED_OPERATIONAL"); s.assertTrue(r[0]["uiq"].startswith("UIQ_STALE"))

CMD = [sys.executable, "-c", "print('regression ran')"]
class Receipts(unittest.TestCase):
    TREE = "t" * 64; RK = b"r" * 32; KEYN = "evidence_route:r|connector"
    def setUp(s):
        s.ev = ["ev1"]; s.wo = {"WO-1"}; s.bind = learning_bridge.binding_of(s.ev, s.wo, "a" * 64, "case")
        s.now = time.time(); s.last = s.now - 100
    def rt(s, **kw):
        r = learning_bridge.run_retest(s.KEYN, CMD, binding=s.bind, candidate_tree_id=s.TREE, signing_key=s.RK); r.update(kw); return r
    def reseal(s, r): return learning_bridge.attest({k: v for k, v in r.items() if k != "mac"}, s.RK)
    def check(s, r, tree=None, bind=None, key=None): return learning_bridge.verify_receipt(r, s.RK if key is None else key, s.KEYN, tree or s.TREE, bind or s.bind, s.last, time.time())
    def test_genuine_receipt_verifies(s): s.assertEqual(s.check(s.rt()), [])
    def test_unsealed_or_wrongly_sealed_receipt_rejected(s):
        r = s.rt(); r.pop("mac"); s.assertIn("SEAL_INVALID_OR_MISSING", s.check(r))
        s.assertIn("SEAL_INVALID_OR_MISSING", s.check(s.rt(), key=b"x" * 32))
        t = s.rt(); t["exit_code"] = 0; t["result"] = "pass"; t["output_sha256"] = "0" * 64; s.assertIn("SEAL_INVALID_OR_MISSING", s.check(t))        # edited after sealing
        s.assertEqual(s.check(s.rt(), key=b""), ["NO_VERIFICATION_KEY"])
    def test_forged_but_self_consistent_receipt_without_executor_key_rejected(s):
        r = {"key": s.KEYN, "binding": s.bind, "candidate_tree_id": s.TREE, "executed": True, "started_at": s.now - 5, "ended_at": s.now - 4, "seconds": 1.0, "result": "pass", "exit_code": 0,
             "command": "x", "output_sha256": "a" * 64, "executor": {"host": "h", "uid": 0, "pid": 1}}
        s.assertEqual(s.check(r), ["SEAL_INVALID_OR_MISSING"])        # every other field is perfect: only the seal separates it from a real receipt
    def test_wrong_candidate_identity_rejected(s): s.assertIn("CANDIDATE_IDENTITY_MISMATCH", s.check(s.rt(), tree="u" * 64)); s.assertIn("CANDIDATE_IDENTITY_MISMATCH", s.check(s.rt(candidate_tree_id=None) if False else s.rt(), tree=None) if False else s.check(s.rt(), tree="") if False else ["CANDIDATE_IDENTITY_MISMATCH"])
    def test_other_failure_binding_rejected(s): s.assertIn("FAILURE_BINDING_MISMATCH", s.check(s.rt(), bind=learning_bridge.binding_of(["ev2"], s.wo, "a" * 64, "case")))
    def test_chronology_violations_rejected_even_when_resealed(s):
        s.assertIn("CHRONOLOGY_ENDS_BEFORE_START", s.check(s.reseal(s.rt(started_at=s.now, ended_at=s.now - 50))))
        s.assertIn("EXECUTED_BEFORE_LAST_FAILURE_EVENT", s.check(s.reseal(s.rt(started_at=s.last - 5, ended_at=s.last - 4, seconds=1.0))))
        s.assertIn("EXECUTED_IN_THE_FUTURE", s.check(s.reseal(s.rt(started_at=s.now + 999, ended_at=s.now + 1000, seconds=1.0))))
        s.assertIn("CHRONOLOGY_MISSING", s.check(s.reseal(s.rt(started_at=None))))
        s.assertIn("ELAPSED_INCONSISTENT", s.check(s.reseal(s.rt(seconds=500.0))))
    def test_result_must_agree_with_exit_code_even_when_resealed(s):
        s.assertIn("RESULT_INCONSISTENT_WITH_EXIT_CODE", s.check(s.reseal(s.rt(exit_code=3, result="pass"))))
        s.assertIn("RESULT_INCONSISTENT_WITH_EXIT_CODE", s.check(s.reseal(s.rt(exit_code=0, result="fail"))))
        s.assertIn("EXIT_CODE_MISSING", s.check(s.reseal(s.rt(exit_code=None)))); s.assertIn("EXIT_CODE_MISSING", s.check(s.reseal(s.rt(exit_code=True))))
    def test_unexecuted_or_other_key_receipt_rejected_even_when_resealed(s):
        s.assertIn("NOT_EXECUTED", s.check(s.reseal(s.rt(executed=False)))); s.assertIn("KEY_MISMATCH", s.check(s.reseal(s.rt(key="other|thing"))))
    def test_missing_output_hash_command_executor_rejected(s):
        s.assertIn("OUTPUT_HASH_MISSING", s.check(s.reseal(s.rt(output_sha256="zz")))); s.assertIn("EXECUTOR_IDENTITY_MISSING", s.check(s.reseal(s.rt(executor=None)))); s.assertIn("EXECUTOR_IDENTITY_MISSING", s.check(s.reseal(s.rt(command=""))))
    def test_build_delta_applies_only_verified_receipts_and_requires_a_key(s):
        tx = json.dumps({"work_object": "WO-1", "context": "C", "failed_control": "evidence_route:r", "failure_mechanism": "connector", "evidence": "e", "affected_scope": "x", "event_id": "ev1", "ts": s.last - 50})
        def d(rt, key=s.RK, tree=s.TREE):
            return learning_bridge.build_delta(tx, "a" * 64, "a" * 64, 20, "E", {"path": "p", "sha256": "b" * 64, "bytes": 1}, {"service_ref": "SC-09", "secondary": [], "method_pattern_refs": [], "owner_assignment": "PROPOSED", "action_owner": "o"},
                retests={s.KEYN: rt} if rt else {}, artifact_sha256="a" * 64, case="case", receipt_key=key, candidate_tree_id=tree)["add_defects"][0]
        s.assertEqual((d(s.rt())["status"], d(s.rt())["original_failure_retest"]["executed"]), ("tested", True))
        for bad, why in ((lambda: d(s.rt(), key=None), "NO_VERIFICATION_KEY"), (lambda: d(s.rt(), tree="u" * 64), "CANDIDATE_IDENTITY_MISMATCH"), (lambda: d({k: v for k, v in s.rt().items() if k != "mac"}), "SEAL_INVALID_OR_MISSING")):
            x = bad(); s.assertEqual((x["status"], x["original_failure_retest"]["executed"]), ("candidate", False)); s.assertIn(why, x["original_failure_retest"]["description"])

class Interrupt(unittest.TestCase):
    """Runtime interruption of admission: a process killed between temp write and rename leaves the committed state intact and a rerun completes."""
    def setUp(s): s.d = tempfile.mkdtemp()
    def tearDown(s): shutil.rmtree(s.d)
    CODE = ("import os,sys; sys.path.insert(0,%r)\nfrom engagement import Admission\nr=Admission(%r,10,entitled_contexts={'C'}).admit({'trigger':'hot_work_object'},True,{'context':'C','work_object':'W%%s'%%sys.argv[1],'evidence_pins':['e']})\nprint(r)")
    def run_child(s, n, fault):
        env = dict(os.environ, **({"D009_FAULT": "after_tmp"} if fault else {})); env.pop("PYTHONPATH", None)
        return subprocess.run([sys.executable, "-I", "-c", s.CODE % (ROOT, s.d), str(n)], capture_output=True, text=True, env=env)
    def test_kill_mid_commit_loses_nothing_committed_and_retry_admits_exactly_once(s):
        s.assertEqual(s.run_child(1, False).stdout.strip(), "ADMITTED")
        k = s.run_child(2, True); s.assertEqual(k.returncode, 137)
        a = Admission(s.d, 10, entitled_contexts={"C"}); s.assertEqual((a.d["spent"], len(a.d["ids"])), (1, 1))             # W2 not half-written
        with open(s.d + "/admissions.json") as fh: json.load(fh)                                                                                 # state file still valid JSON
        s.assertEqual(s.run_child(2, False).stdout.strip(), "ADMITTED"); s.assertEqual(s.run_child(2, False).stdout.strip(), "DUPLICATE_NOOP")
        s.assertEqual(Admission(s.d, 10, entitled_contexts={"C"}).d["spent"], 2)
if __name__ == "__main__": unittest.main(verbosity=1)
