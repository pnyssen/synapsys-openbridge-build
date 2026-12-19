"""Regression for the independent D009 verdict (Codex, SUPPLEMENT03, commit 279c399). Each test reproduces the
original failing observation first (the same case as D009's T09/T15, T11, T12, T02, T18) and asserts the corrected behaviour.
Raw D009 scripts were not available to this lane (tgz not reachable); cases are rebuilt from the verdict's text."""
import json, multiprocessing as mp, os, shutil, sys, tempfile, time, unittest
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.dirname(H))
import engagement, mesh_events, learning_bridge
from engagement import Admission
from evidence_transport import _r, _w
SC={"context":"CTX-A","work_object":"WO-1","evidence_pins":["pin1"]}; EV={"trigger":"material_defect"}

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
            a=Admission(s.d,3,entitled_contexts={"CTX-A"}); bar.wait(); q.put(a.admit({"trigger":"material_defect"},True,{"context":"CTX-A","work_object":"WO-%d"%i,"evidence_pins":["p%d"%i]}))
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
        r=a.admit(EV,True,{"context":"CTX-FOREIGN","work_object":"WO-F","evidence_pins":["x"]})
        s.assertEqual(r,"REJECT_CONTEXT_NOT_ENTITLED"); s.assertFalse(os.path.exists(s.d+"/admissions.json"))
    def test_no_rights_record_fails_closed(s):
        s.assertEqual(Admission(s.d,5).admit(EV,True,SC),"REJECT_NO_RIGHTS_RECORD"); s.assertFalse(os.path.exists(s.d+"/admissions.json"))
    def test_entitlement_checked_before_budget_and_dedup(s):
        a=Admission(s.d,0,entitled_contexts={"CTX-A"})
        s.assertEqual(a.admit(EV,True,{"context":"CTX-FOREIGN","work_object":"WO-F","evidence_pins":["x"]}),"REJECT_CONTEXT_NOT_ENTITLED")
    def test_packet_cannot_grant_itself_entitlement(s):
        p={"id":"1","from":"x","verb":"verify","goal":"EXECUTOR: d009 a","context":"CTX-FOREIGN","oba_test":{},"sources":[{"path":"a","sha256":"0"*64}],
           "scope":{"release_class":"RC-00","entitled_contexts":["CTX-FOREIGN"]},"expected_return":"r","priority":"NOW","created":"t","entitled_contexts":["CTX-FOREIGN"]}
        r=mesh_events.scan_contract([("p",p)],[],lambda x:None,s.d+"/st",s.d+"/o",9,True,0,entitled_contexts={"CTX-A"},fixture_mode=True)
        s.assertTrue(all(x["decision"]=="REJECT_CONTEXT_NOT_ENTITLED" for x in r),r)
    def test_d009_unknown_or_inactive_release_class_is_held_not_admitted(s):
        for rc in ("RC-99","RC-07","","protected_install","PPV-ADVANCE"):
            p={"id":"1","from":"x","verb":"verify","goal":"EXECUTOR: d009 a","context":"CTX-A","oba_test":{},"sources":[{"path":"a","sha256":"0"*64}],
               "scope":{"release_class":rc},"expected_return":"r","priority":"NOW","created":"t"}
            r=mesh_events.scan_contract([("p",p)],[],lambda x:None,s.d+"/st",s.d+"/o",9,True,0,entitled_contexts={"CTX-A"},fixture_mode=True)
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
                r=mesh_events.scan_contract(order,[],lambda x:"1"*64,d+"/st",d+"/o",9,True,0,per_run_max=1,entitled_contexts={"CTX-A"},fixture_mode=True)
                s.assertEqual([x["packet"] for x in r if x.get("decision")=="ADMITTED"],["pz"])
                s.assertEqual(sum(x["decision"]=="NO_TRIGGER" for x in r),3); s.assertFalse(any(x["decision"]=="DEFERRED_RUN_CAP" for x in r))
            shutil.rmtree(d+"/st",ignore_errors=True)               # WATCH with a real trigger competes with Hot: Hot first
            watch=[pk("w%d"%i,"WATCH") for i in range(2)]
            r=mesh_events.scan_contract(watch+[hot],[],lambda x:None,d+"/st",d+"/o",9,True,0,per_run_max=1,entitled_contexts={"CTX-A"},fixture_mode=True)
            s.assertEqual({x["packet"] for x in r if x.get("decision")=="ADMITTED"},{"pz"}); s.assertEqual(sum(x["decision"]=="DEFERRED_RUN_CAP" for x in r),2)
        finally: shutil.rmtree(d)

class LearningTruth(unittest.TestCase):            # defect 3 (T18) + SUPPLEMENT04 receipt identity
    KEY=b"k"*32; TREE="t"*64; BASE="a"*64; ART="c"*64; CASE="tests/test_wiring.py::R.test_wm_bad_base64_and_missing_drop_and_403"
    def rec(s,ctl,mech,wo="WO",eid=None,ts=100.0,evd="new fixture defect"):
        return {"work_object":wo,"context":"C","failed_control":ctl,"failure_mechanism":mech,"evidence":evd,"affected_scope":"x","event_id":eid or "ev-"+mech,"ts":ts}
    def lines(s,*recs): return "\n".join(json.dumps(r) for r in recs)
    def delta(s, text, retests=None, art=None, case=None):
        return learning_bridge.build_delta(text,s.BASE,s.BASE,20,"E-X",{"path":"p","sha256":"b"*64,"bytes":1},
            {"service_ref":"SC-09","secondary":[],"method_pattern_refs":[],"owner_assignment":"PROPOSED","action_owner":"o"},
            retests=retests,artifact_sha256=art if art is not None else s.ART,case=case if case is not None else s.CASE,receipt_key=s.KEY,candidate_tree_id=s.TREE)["add_defects"][0]
    def receipt(s,text,ctl,mech,argv=None,art=None,case=None):
        ev,wo=learning_bridge.events_for(text,ctl,mech); key=learning_bridge.key_of(ctl,mech)
        return learning_bridge.run_retest(key,argv or [sys.executable,"-c","print('regression ran')"],binding=learning_bridge.binding_of(ev,wo,art or s.ART,case or s.CASE),candidate_tree_id=s.TREE,signing_key=s.KEY)
    def test_d009_unseen_defect_is_pending_never_pass(s):
        d=s.delta(s.lines(s.rec("evidence_route:new_route","novel_mechanism")))
        rt=d["original_failure_retest"]; s.assertEqual((rt["executed"],rt["result"],d["status"]),(False,"not_run","candidate"))
    def test_genuine_matching_receipt_is_recorded_pass(s):
        tx=s.lines(s.rec("evidence_route:r","connector","WO-A","inc-a")); rt=s.receipt(tx,"evidence_route:r","connector")
        d=s.delta(tx,{rt["key"]:rt}); r=d["original_failure_retest"]; s.assertEqual((r["executed"],r["result"],d["status"]),(True,"pass","tested")); s.assertIn(rt["output_sha256"],r["measured"])
    def test_d009_receipt_from_incident_a_does_not_pass_incident_b(s):
        a=s.lines(s.rec("evidence_route:r","connector","WO-A","inc-a",evd="evidence A")); b=s.lines(s.rec("evidence_route:r","connector","WO-B","inc-b",evd="DIFFERENT evidence B"))
        rt=s.receipt(a,"evidence_route:r","connector"); key=rt["key"]
        s.assertEqual(s.delta(a,{key:rt})["original_failure_retest"]["result"],"pass")           # its own incident: pass
        db=s.delta(b,{key:rt}); s.assertEqual((db["original_failure_retest"]["executed"],db["original_failure_retest"]["result"],db["status"]),(False,"not_run","candidate"))
    def test_stale_receipt_after_a_new_same_mechanism_event_is_not_applied(s):
        a=s.rec("evidence_route:r","connector","WO-A","inc-a",ts=100.0); rt=s.receipt(s.lines(a),"evidence_route:r","connector")
        later=s.rec("evidence_route:r","connector","WO-A","inc-a2",ts=time.time()+1000)        # new event after the receipt, same control and mechanism
        d=s.delta(s.lines(a,later),{rt["key"]:rt}); s.assertFalse(d["original_failure_retest"]["executed"]); s.assertEqual(d["status"],"candidate")
    def test_receipt_for_other_artifact_or_other_case_is_not_applied(s):
        tx=s.lines(s.rec("evidence_route:r","connector","WO-A","inc-a"))
        for kw in ({"art":"d"*64},{"case":"tests/other.py::X"}):
            rt=s.receipt(tx,"evidence_route:r","connector",**kw); d=s.delta(tx,{rt["key"]:rt}); s.assertFalse(d["original_failure_retest"]["executed"],kw)
    def test_receipt_executed_before_the_event_is_not_applied(s):
        tx=s.lines(s.rec("evidence_route:r","connector","WO-A","inc-a",ts=time.time()+5000)); rt=s.receipt(tx,"evidence_route:r","connector")
        s.assertFalse(s.delta(tx,{rt["key"]:rt})["original_failure_retest"]["executed"])
    def test_receipt_without_binding_or_without_artifact_or_case_is_not_applied(s):
        tx=s.lines(s.rec("evidence_route:r","connector","WO-A","inc-a")); key=learning_bridge.key_of("evidence_route:r","connector")
        rt=learning_bridge.run_retest(key,[sys.executable,"-c","pass"])                         # no binding
        s.assertFalse(s.delta(tx,{key:rt})["original_failure_retest"]["executed"])
        rt=s.receipt(tx,"evidence_route:r","connector"); s.assertFalse(learning_bridge.build_delta(tx,s.BASE,s.BASE,20,"E",{"path":"p","sha256":"b"*64,"bytes":1},{"service_ref":"SC-09","secondary":[],"method_pattern_refs":[],"owner_assignment":"PROPOSED","action_owner":"o"},retests={key:rt})["add_defects"][0]["original_failure_retest"]["executed"])
    def test_other_key_retest_is_not_borrowed(s):
        other=learning_bridge.run_retest(learning_bridge.key_of("evidence_route:wm_exact_bytes","connector"),[sys.executable,"-c","pass"])
        d=s.delta(s.lines(s.rec("evidence_route:new_route","novel_mechanism")),{other["key"]:other}); s.assertFalse(d["original_failure_retest"]["executed"])
    def test_failed_retest_recorded_as_fail_and_stays_candidate(s):
        tx=s.lines(s.rec("evidence_route:r","connector","WO-A","inc-a")); rt=s.receipt(tx,"evidence_route:r","connector",argv=[sys.executable,"-c","raise SystemExit(3)"])
        d=s.delta(tx,{rt["key"]:rt}); s.assertEqual((d["original_failure_retest"]["result"],d["status"]),("fail","candidate"))
    def test_mislabelled_inner_key_and_unexecuted_receipts_are_ignored(s):
        tx=s.lines(s.rec("evidence_route:r","connector","WO-A","inc-a")); key=learning_bridge.key_of("evidence_route:r","connector")
        rt=s.receipt(tx,"evidence_route:r","connector"); bad=dict(rt,key="other|thing"); s.assertFalse(s.delta(tx,{key:bad})["original_failure_retest"]["executed"])
        fake=dict(rt,executed=False); s.assertFalse(s.delta(tx,{key:fake})["original_failure_retest"]["executed"])
    def test_existing_register_checker_accepts_pending_and_rejects_overclaim(s):
        import importlib.util
        spec=importlib.util.spec_from_file_location("chk",H+"/fixtures/evolve/learning_register_check.py"); chk=importlib.util.module_from_spec(spec); spec.loader.exec_module(chk)
        reg=json.loads(_r(H+"/fixtures/evolve/learning_register_v0.1.json")); wm="05_AI_RETURNS_HASHED/x.md"
        dl=learning_bridge.build_delta(s.lines(s.rec("evidence_route:new_route","novel_mechanism")),s.BASE,s.BASE,16,"E-D009-TRANSPORT",{"path":wm,"sha256":"b"*64,"bytes":5},
            {"service_ref":"SC-09","secondary":[],"method_pattern_refs":[],"owner_assignment":"PROPOSED","action_owner":"o"},artifact_sha256=s.ART,case=s.CASE)
        m=learning_bridge.apply(reg,True,dl); s.assertEqual(chk.check(m),[])
        bad=json.loads(json.dumps(m)); bad["defects"][-1]["status"]="tested"; s.assertNotEqual(chk.check(bad),[])

class WorkObjectIdentity(unittest.TestCase):       # SUPPLEMENT04 T11/T09
    def setUp(s): s.d=tempfile.mkdtemp()
    def tearDown(s): shutil.rmtree(s.d)
    def sc(s,wo,ctx="CTX-A",pins=("same-evidence",)): return {"context":ctx,"work_object":wo,"evidence_pins":list(pins)}
    def test_d009_distinct_work_objects_sharing_context_and_evidence_both_admitted_replay_suppressed(s):
        a=Admission(s.d,10,entitled_contexts={"CTX-A"})
        s.assertEqual([a.admit(EV,True,s.sc("WO-A")),a.admit(EV,True,s.sc("WO-B")),a.admit(EV,True,s.sc("WO-A")),a.admit(EV,True,s.sc("WO-B"))],
                      ["ADMITTED","ADMITTED","DUPLICATE_NOOP","DUPLICATE_NOOP"])
        s.assertEqual(a.d["spent"],2)
    def test_work_object_is_required_separately_from_context(s):
        a=Admission(s.d,10,entitled_contexts={"CTX-A"})
        s.assertEqual(a.admit(EV,True,{"context":"CTX-A","evidence_pins":["p"]}),"REJECT_NO_SCOPE")
        s.assertEqual(a.admit(EV,True,{"work_object":"WO-A","evidence_pins":["p"]}),"REJECT_NO_SCOPE")
    def test_trusted_registry_unknown_and_rehomed_work_objects_are_rejected(s):
        a=Admission(s.d,10,entitled_contexts={"CTX-A","CTX-B"},work_object_contexts={"WO-A":"CTX-A","WO-B":"CTX-B"})
        s.assertEqual(a.admit(EV,True,s.sc("WO-A")),"ADMITTED")
        s.assertEqual(a.admit(EV,True,s.sc("WO-X")),"REJECT_WORK_OBJECT_UNKNOWN")
        s.assertEqual(a.admit(EV,True,s.sc("WO-B","CTX-A")),"REJECT_WORK_OBJECT_CONTEXT_MISMATCH")      # WO-B claimed under a Context it does not belong to
    def test_two_work_objects_racing_in_real_processes_give_exactly_two_effects(s):
        ctx=mp.get_context("fork"); n=12; bar=ctx.Barrier(n); q=ctx.Queue()
        def run(i):
            a=Admission(s.d,100,entitled_contexts={"CTX-A"}); bar.wait(); q.put(a.admit(EV,True,s.sc("WO-%d"%(i%2))))
        ps=[ctx.Process(target=run,args=(i,)) for i in range(n)]
        [p.start() for p in ps]; [p.join(60) for p in ps]; res=[q.get(timeout=5) for _ in range(n)]
        s.assertEqual(res.count("ADMITTED"),2,res); s.assertEqual(res.count("DUPLICATE_NOOP"),n-2); s.assertEqual(Admission(s.d,100,{"CTX-A"}).d["spent"],2)
    def test_contract_packets_with_same_context_and_sources_two_parent_work_objects(s):
        def pk(i,parent):
            p={"id":i,"from":"x","verb":"verify","goal":"EXECUTOR: d009 a","context":"CTX-A","oba_test":{},"sources":[{"path":"a","sha256":"1"*64}],"scope":{"release_class":"RC-00"},
               "expected_return":"r","priority":"NOW","created":"t"}
            if parent: p["parent_work_object_id"]=parent
            return ("f"+i,p)
        r=mesh_events.scan_contract([pk("1","WO-A"),pk("2","WO-B"),pk("3","WO-A")],[],lambda x:"1"*64,s.d+"/st",s.d+"/o",50,True,0,entitled_contexts={"CTX-A"},fixture_mode=True)
        s.assertEqual([x["decision"] for x in r if x.get("trigger")=="hot_work_object"],["ADMITTED","ADMITTED","DUPLICATE_NOOP"])   # replay of WO-A suppressed
        r2=mesh_events.scan_contract([pk("1",None),pk("2",None)],[],lambda x:"1"*64,s.d+"/st2",s.d+"/o",50,True,0,entitled_contexts={"CTX-A"},fixture_mode=True)
        s.assertEqual([x["decision"] for x in r2 if x.get("trigger")=="hot_work_object"],["ADMITTED","ADMITTED"])    # no parent id: packet ids keep them distinct
        r3=mesh_events.scan_contract([pk("1","WO-A")],[],lambda x:"1"*64,s.d+"/st3",s.d+"/o",50,True,0,entitled_contexts={"CTX-A"},work_object_contexts={"WO-Z":"CTX-A"},fixture_mode=True)
        s.assertEqual({x["decision"] for x in r3},{"REJECT_WORK_OBJECT_UNKNOWN"})
if __name__=="__main__": unittest.main(verbosity=1)
