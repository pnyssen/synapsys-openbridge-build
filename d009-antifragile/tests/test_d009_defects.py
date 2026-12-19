"""Regression for the independent D009 verdict (Codex, SUPPLEMENT03, commit 279c399). Each test reproduces the
original failing observation first (the same case as D009's T09/T15, T11, T12, T02, T18) and asserts the corrected behaviour.
Raw D009 scripts were not available to this lane (tgz not reachable); cases are rebuilt from the verdict's text."""
import json, multiprocessing as mp, os, shutil, sys, tempfile, unittest
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.dirname(H))
import engagement, mesh_events, learning_bridge
from engagement import Admission
from evidence_transport import _r, _w
SC={"work_object":"CTX-A","evidence_pins":["pin1"]}; EV={"trigger":"material_defect"}

def _contender(args):
    state, barrier, ent, out = args
    a = Admission(state, 100, entitled_contexts=ent)        # prestate loaded before the race
    barrier.wait(); out.put(a.admit(EV, True, SC))

class AtomicAdmission(unittest.TestCase):          # defect 1 (T09, T15)
    def setUp(s): s.d=tempfile.mkdtemp()
    def tearDown(s): shutil.rmtree(s.d)
    def test_d009_same_prestate_two_contenders_exactly_one_admit(s):
        a=Admission(s.d,1,entitled_contexts={"CTX-A"}); b=Admission(s.d,1,entitled_contexts={"CTX-A"})   # both built before either admits
        r=sorted([a.admit(EV,True,SC), b.admit(EV,True,SC)])
        s.assertEqual(r,["ADMITTED","DUPLICATE_NOOP"]); s.assertEqual(Admission(s.d,1,{"CTX-A"}).d["spent"],1)
    def test_real_process_race_exactly_one_effect(s):
        ctx=mp.get_context("fork"); n=12; bar=ctx.Barrier(n); q=ctx.Queue()
        ps=[ctx.Process(target=_contender,args=((s.d,bar,{"CTX-A"},q),)) for _ in range(n)]
        [p.start() for p in ps]; [p.join(60) for p in ps]; res=[q.get(timeout=5) for _ in range(n)]
        s.assertEqual(res.count("ADMITTED"),1,res); s.assertEqual(res.count("DUPLICATE_NOOP"),n-1)
        s.assertEqual(json.loads(_r(s.d+"/admissions.json"))["spent"],1)
    def test_budget_never_exceeded_under_race(s):
        ctx=mp.get_context("fork"); n=10; bar=ctx.Barrier(n); q=ctx.Queue()
        def run(i):
            a=Admission(s.d,3,entitled_contexts={"CTX-A"}); bar.wait(); q.put(a.admit({"trigger":"material_defect"},True,{"work_object":"CTX-A","evidence_pins":["p%d"%i]}))
        ps=[ctx.Process(target=run,args=(i,)) for i in range(n)]
        [p.start() for p in ps]; [p.join(60) for p in ps]; res=[q.get(timeout=5) for _ in range(n)]
        s.assertEqual(res.count("ADMITTED"),3,res); s.assertEqual(res.count("HELD_BUDGET"),7); s.assertEqual(Admission(s.d,3,{"CTX-A"}).d["spent"],3)
    def test_crash_before_commit_leaves_state_intact_then_one_admit(s):
        a=Admission(s.d,5,entitled_contexts={"CTX-A"}); orig=os.replace
        def boom(*x): raise OSError("crash before rename")
        engagement.os.replace=boom
        try:
            with s.assertRaises(OSError): a.admit(EV,True,SC)
        finally: engagement.os.replace=orig
        s.assertEqual(a.d["spent"],0); s.assertEqual(a.admit(EV,True,SC),"ADMITTED"); s.assertEqual(a.admit(EV,True,SC),"DUPLICATE_NOOP")

class ContextScope(unittest.TestCase):             # defect 2 (T11, T12)
    def setUp(s): s.d=tempfile.mkdtemp()
    def tearDown(s): shutil.rmtree(s.d)
    def test_d009_foreign_context_with_auth_true_is_rejected_and_writes_nothing(s):
        a=Admission(s.d,5,entitled_contexts={"CTX-A"})
        r=a.admit(EV,True,{"work_object":"CTX-FOREIGN","evidence_pins":["x"]})
        s.assertEqual(r,"REJECT_CONTEXT_NOT_ENTITLED"); s.assertFalse(os.path.exists(s.d+"/admissions.json"))
    def test_no_rights_record_fails_closed(s):
        s.assertEqual(Admission(s.d,5).admit(EV,True,SC),"REJECT_NO_RIGHTS_RECORD"); s.assertFalse(os.path.exists(s.d+"/admissions.json"))
    def test_entitlement_checked_before_budget_and_dedup(s):
        a=Admission(s.d,0,entitled_contexts={"CTX-A"})
        s.assertEqual(a.admit(EV,True,{"work_object":"CTX-FOREIGN","evidence_pins":["x"]}),"REJECT_CONTEXT_NOT_ENTITLED")
    def test_packet_cannot_grant_itself_entitlement(s):
        p={"id":"1","from":"x","verb":"verify","goal":"EXECUTOR: d009 a","context":"CTX-FOREIGN","oba_test":{},"sources":[{"path":"a","sha256":"0"*64}],
           "scope":{"release_class":"RC-00","entitled_contexts":["CTX-FOREIGN"]},"expected_return":"r","priority":"NOW","created":"t","entitled_contexts":["CTX-FOREIGN"]}
        r=mesh_events.scan_contract([("p",p)],[],lambda x:None,s.d+"/st",s.d+"/o",9,True,0,entitled_contexts={"CTX-A"})
        s.assertTrue(all(x["decision"]=="REJECT_CONTEXT_NOT_ENTITLED" for x in r),r)
    def test_d009_unknown_or_inactive_release_class_is_held_not_admitted(s):
        for rc in ("RC-99","RC-07","","protected_install","PPV-ADVANCE"):
            p={"id":"1","from":"x","verb":"verify","goal":"EXECUTOR: d009 a","context":"CTX-A","oba_test":{},"sources":[{"path":"a","sha256":"0"*64}],
               "scope":{"release_class":rc},"expected_return":"r","priority":"NOW","created":"t"}
            r=mesh_events.scan_contract([("p",p)],[],lambda x:None,s.d+"/st",s.d+"/o",9,True,0,entitled_contexts={"CTX-A"})
            s.assertEqual(r[0]["decision"],"REPORT_MALFORMED_TO_WORKER",rc)
        s.assertFalse(os.path.exists(s.d+"/st/admissions.json"))

class RunCap(unittest.TestCase):                   # T02, adjacent fix in the same module
    def test_d009_idle_watch_packets_do_not_use_the_slot_and_hot_wins(s):
        d=tempfile.mkdtemp()
        try:
            def pk(i,pr,ctx="CTX-A",pins=None):
                return ("p"+i,{"id":i,"from":"x","verb":"verify","goal":"EXECUTOR: d009 a","context":ctx,"oba_test":{},"sources":[{"path":"a","sha256":"1"*64}],
                    "scope":{"release_class":"RC-00"},"expected_return":"r","priority":pr,"created":"t"})
            idle=[pk("a%d"%i,"WATCH") for i in range(3)]; hot=pk("z","NOW")
            for order in (idle+[hot], [hot]+idle):                 # reversed arrival order, cap of one slot
                shutil.rmtree(d+"/st",ignore_errors=True)
                r=mesh_events.scan_contract(order,[],lambda x:"1"*64,d+"/st",d+"/o",9,True,0,per_run_max=1,entitled_contexts={"CTX-A"})
                s.assertEqual([x["packet"] for x in r if x.get("decision")=="ADMITTED"],["pz"])
                s.assertEqual(sum(x["decision"]=="NO_TRIGGER" for x in r),3); s.assertFalse(any(x["decision"]=="DEFERRED_RUN_CAP" for x in r))
            shutil.rmtree(d+"/st",ignore_errors=True)               # WATCH with a real trigger competes with Hot: Hot first
            watch=[pk("w%d"%i,"WATCH") for i in range(2)]
            r=mesh_events.scan_contract(watch+[hot],[],lambda x:None,d+"/st",d+"/o",9,True,0,per_run_max=1,entitled_contexts={"CTX-A"})
            s.assertEqual({x["packet"] for x in r if x.get("decision")=="ADMITTED"},{"pz"}); s.assertEqual(sum(x["decision"]=="DEFERRED_RUN_CAP" for x in r),2)
        finally: shutil.rmtree(d)

class LearningTruth(unittest.TestCase):            # defect 3 (T18)
    BASE="a"*64
    def delta(s, rec_lines, retests=None):
        return learning_bridge.build_delta("\n".join(json.dumps(r) for r in rec_lines),s.BASE,s.BASE,20,"E-X",{"path":"p","sha256":"b"*64,"bytes":1},
            {"service_ref":"SC-09","secondary":[],"method_pattern_refs":[],"owner_assignment":"PROPOSED","action_owner":"o"},retests=retests)
    def rec(s,ctl,mech,**kw):
        r={"work_object":"WO","context":"C","failed_control":ctl,"failure_mechanism":mech,"evidence":"new fixture defect","affected_scope":"x","event_id":"ev-"+mech}
        r.update(kw); return r
    def test_d009_unseen_defect_is_pending_never_pass(s):
        d=s.delta([s.rec("evidence_route:new_route","novel_mechanism")])["add_defects"][0]
        rt=d["original_failure_retest"]; s.assertEqual((rt["executed"],rt["result"],d["status"]),(False,"not_run","candidate"))
        s.assertNotIn("pass",json.dumps(d).lower().replace("passed",""))
    def test_retest_for_other_key_is_not_borrowed(s):
        other=learning_bridge.run_retest(learning_bridge.key_of("evidence_route:wm_exact_bytes","connector"),[sys.executable,"-c","pass"])
        d=s.delta([s.rec("evidence_route:new_route","novel_mechanism")],{other["key"]:other})["add_defects"][0]
        s.assertFalse(d["original_failure_retest"]["executed"]); s.assertEqual(d["status"],"candidate")
    def test_recorded_only_after_real_execution_and_matches_raw_result(s):
        key=learning_bridge.key_of("evidence_route:new_route","novel_mechanism")
        rt=learning_bridge.run_retest(key,[sys.executable,"-c","print('regression ran'); raise SystemExit(0)"])
        d=s.delta([s.rec("evidence_route:new_route","novel_mechanism")],{key:rt})["add_defects"][0]
        r=d["original_failure_retest"]; s.assertTrue(r["executed"]); s.assertEqual(r["result"],"pass"); s.assertIn(rt["output_sha256"],r["measured"]); s.assertEqual(d["status"],"tested")
    def test_failed_retest_recorded_as_fail_and_stays_candidate(s):
        key=learning_bridge.key_of("evidence_route:new_route","novel_mechanism")
        rt=learning_bridge.run_retest(key,[sys.executable,"-c","raise SystemExit(3)"]); d=s.delta([s.rec("evidence_route:new_route","novel_mechanism")],{key:rt})["add_defects"][0]
        s.assertEqual((d["original_failure_retest"]["result"],d["status"]),("fail","candidate"))
    def test_mislabelled_retest_inner_key_is_not_applied(s):
        key=learning_bridge.key_of("evidence_route:new_route","novel_mechanism")
        rt=learning_bridge.run_retest(learning_bridge.key_of("other","thing"),[sys.executable,"-c","pass"])
        d=s.delta([s.rec("evidence_route:new_route","novel_mechanism")],{key:rt})["add_defects"][0]
        s.assertFalse(d["original_failure_retest"]["executed"]); s.assertEqual(d["status"],"candidate")
    def test_hand_made_retest_without_execution_is_ignored(s):
        key=learning_bridge.key_of("evidence_route:new_route","novel_mechanism")
        fake={"key":key,"executed":False,"result":"pass","command":"x","exit_code":0,"seconds":0,"output_sha256":"c"*64}
        d=s.delta([s.rec("evidence_route:new_route","novel_mechanism")],{key:fake})["add_defects"][0]
        s.assertFalse(d["original_failure_retest"]["executed"]); s.assertEqual(d["status"],"candidate")
    def test_existing_register_checker_accepts_pending_and_rejects_overclaim(s):
        import importlib.util
        spec=importlib.util.spec_from_file_location("chk",H+"/fixtures/evolve/learning_register_check.py"); chk=importlib.util.module_from_spec(spec); spec.loader.exec_module(chk)
        reg=json.loads(_r(H+"/fixtures/evolve/learning_register_v0.1.json")); wm="05_AI_RETURNS_HASHED/x.md"
        dl=learning_bridge.build_delta(json.dumps(s.rec("evidence_route:new_route","novel_mechanism")),s.BASE,s.BASE,16,"E-D009-TRANSPORT",{"path":wm,"sha256":"b"*64,"bytes":5},
            {"service_ref":"SC-09","secondary":[],"method_pattern_refs":[],"owner_assignment":"PROPOSED","action_owner":"o"})
        m=learning_bridge.apply(reg,True,dl); s.assertEqual(chk.check(m),[])
        bad=json.loads(json.dumps(m)); bad["defects"][-1]["status"]="tested"; s.assertNotEqual(chk.check(bad),[])
if __name__=="__main__": unittest.main(verbosity=1)
