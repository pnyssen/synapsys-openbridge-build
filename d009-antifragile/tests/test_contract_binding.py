import os, sys, json, tempfile, shutil, unittest, hashlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mesh_events as M
H=lambda s: hashlib.sha256(s.encode()).hexdigest()
def pkt(i, **kw):
    p={"id":i,"from":"chatgpt","verb":"verify","goal":"EXECUTOR: d009 assure","context":"CTX-X","oba_test":{},"sources":[{"path":"a/b.md","sha256":H("b")}],
       "scope":{"allowed":[],"excluded":[],"release_class":"RC-00"},"expected_return":"RETURNS/x.md","priority":"WATCH","created":"2026-12-19T00:00Z"}
    p.update(kw); return p
ok=lambda path: H("b")
ENT={"CTX-X"}|{"C%d"%i for i in range(10)}|{"CTX-"+v for v in ("Verify","challenge","implements_candidate","verify")}
class T(unittest.TestCase):
    def setUp(s): s.d=tempfile.mkdtemp()
    def tearDown(s): shutil.rmtree(s.d)
    def run_(s, packets, returns=(), lookup=ok, **kw):
        return M.scan_contract(packets, list(returns), lookup, s.d+"/st", s.d+"/o", kw.pop("budget",50), kw.pop("auth",True), 1_000_000, entitled_contexts=kw.pop("ent",ENT), fixture_mode=kw.pop("fixture_mode",True), **kw)
    def test_malformed_reported_not_executed(s):
        for bad in (dict(priority="HIGH"), dict(sources=[]), dict(sources=[{"path":"x","sha256":"zz"}]), dict(scope={}), dict(verb="Bogus")):
            r=s.run_([("p.json",pkt("1",**bad))], verbs={"verify"}); s.assertEqual(r[0]["decision"],"REPORT_MALFORMED_TO_WORKER",bad)
        p=pkt("1"); del p["expected_return"]; s.assertEqual(s.run_([("p",p)])[0]["decision"],"REPORT_MALFORMED_TO_WORKER")
    def test_hot_and_missing_evidence_and_defect_triggers(s):
        r=s.run_([("p",pkt("7",priority="NOW"))], returns=[{"packet_id":"7","status":"FAIL"},{"packet_id":"7","status":"HOLD"}], lookup=lambda p:None)
        # SUPPLEMENT04 correction (T14): one decision per packet at the highest tier present, all triggers recorded
        s.assertEqual(len(r),1); s.assertEqual(r[0]["trigger"],"material_defect"); s.assertEqual(r[0]["tier"],"material"); s.assertEqual(r[0]["units"],3)
        s.assertEqual(set(r[0]["triggers"]),{"hot_work_object","missing_evidence","material_defect","repeated_failure"})
        s.assertEqual(r[0]["decision"],"ADMITTED")
    def test_default_verb_list_is_governed_27(s):
        from mesh_events import GOVERNED_27, VERBS_DEFAULT
        s.assertEqual(len(GOVERNED_27),27)
        for v in ("Verify","challenge","implements_candidate"): s.assertEqual(s.run_([("p",pkt("1",verb=v,priority="NOW",context="CTX-"+v))])[0]["decision"],"ADMITTED",v)
        for v in ("Assure","bogus",""): s.assertEqual(s.run_([("p",pkt("1",verb=v))])[0]["decision"],"REPORT_MALFORMED_TO_WORKER",v)
    def test_single_failure_is_defect_not_repeated(s):
        r=s.run_([("p",pkt("5"))], returns=[{"packet_id":"5","status":"FAIL"}]); s.assertEqual([x["trigger"] for x in r],["material_defect"])
    def test_missing_core_fields_do_not_crash_batch(s):
        a=pkt("6"); del a["verb"]; del a["sources"]
        r=s.run_([("a",a),("b",pkt("7",priority="NOW"))], verbs={"verify"}); s.assertEqual(r[0]["decision"],"REPORT_MALFORMED_TO_WORKER"); s.assertEqual(r[1]["decision"],"ADMITTED")
    def test_hash_mismatch_is_missing_evidence_not_trusted(s):
        r=s.run_([("p",pkt("8"))], lookup=lambda p:H("tampered")); s.assertEqual([x["trigger"] for x in r],["missing_evidence"])
    def test_assurance_delay_only_without_d009_return(s):
        r=s.run_([("p",pkt("9"))], created_epochs={"9":0}); s.assertEqual([x["trigger"] for x in r],["assurance_delay"])
        r=s.run_([("p",pkt("10"))], returns=[{"packet_id":"10","status":"PASS","verifier":"D009"}], created_epochs={"10":0}); s.assertEqual(r[0]["decision"],"NO_TRIGGER")
    def test_run_cap_five_and_addressing_and_idempotence(s):
        pk=[("p%d"%i,pkt(str(i),priority="NOW",sources=[{"path":"a","sha256":H("b")}],context="C%d"%i)) for i in range(7)]
        pk.append(("other",pkt("99",goal="EXECUTOR: claude_code x",priority="NOW")))
        r=s.run_(pk); d=[x["decision"] for x in r]
        s.assertEqual(d.count("ADMITTED"),5); s.assertEqual(d.count("DEFERRED_RUN_CAP"),2); s.assertEqual(d.count("DISCOVERED_UNADDRESSED_ADVISORY"),1)   # T01: surfaced as advisory, never admitted
        r2=s.run_(pk[:5]); s.assertTrue(all(x["decision"]=="DUPLICATE_NOOP" for x in r2))
    def test_unauthenticated_and_budget(s):
        s.assertTrue(all(x["decision"]=="REJECT_UNAUTHENTICATED" for x in s.run_([("p",pkt("1",priority="NOW"))],auth=False)))
        r=s.run_([("p",pkt("2",priority="NOW"))],lookup=lambda p:None,budget=1); s.assertEqual([x["decision"] for x in r],["HELD_BUDGET"])   # hot + missing evidence is one material decision, 3 units
        r=s.run_([("p",pkt("3",priority="NOW"))],lookup=lambda p:None,budget=3); s.assertEqual([x["decision"] for x in r],["ADMITTED"])
    def test_writes_only_outbox(s):
        s.run_([("p",pkt("3",priority="NOW"))]); s.assertEqual(sorted(os.listdir(s.d)),["o","st"])
if __name__=="__main__": unittest.main(verbosity=1)
