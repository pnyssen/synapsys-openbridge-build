"""Wiring + failure injection for routes, mesh event admission, and learning-register bridge. Offline, deterministic."""
import os, sys, json, base64, hashlib, shutil, tempfile, unittest, importlib.util, stat
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.dirname(H))
from evidence_transport import Transport, Route, Pin, RouteError, sha, _r, _w
import routes, mesh_events, learning_bridge
FX=H+"/fixtures"; RET=_r(FX+"/filed_return.md")
WM="05_AI_RETURNS_HASHED/20261219_RET_GEN_claude-code-d009-antifragile-evidence-transport_v0.1.md"
PIN=Pin("ret.md",sha(RET),len(RET),wm_path=WM)
assert PIN.sha256=="4e5900e940bd8a6d9d6b3646dd092cf48be1571231804945b07225a4e872b60c" and PIN.size==3423

def sp_resp(b, **over):  # same shape as live sp_read_bytes response observed 2026-12-19
    d={"path":WM,"item_id":"01INC5JSWAPMUPATRPOFDK4TAUFH462FOY","version_id":None,"bytes":len(b),"sha256":sha(b),
       "content_base64":base64.b64encode(b).decode()}; d.update(over); return d

class R(unittest.TestCase):
    def setUp(s): s.d=tempfile.mkdtemp(); s.st=s.d+"/st"; s.rt=s.d+"/rt"; s.drop=s.d+"/drop"; os.makedirs(s.drop)
    def tearDown(s): shutil.rmtree(s.d)
    def drop_resp(s, resp): _w(s.drop+"/"+os.path.basename(WM)+".sp.json", json.dumps(resp).encode())

    def test_wm_exact_bytes_route_succeeds(s):
        s.drop_resp(sp_resp(RET)); t=Transport([routes.sp_exact_bytes(routes.sp_response_dir(s.drop))],s.st,s.rt)
        r=t.acquire(PIN); s.assertEqual(r["status"],"OK"); s.assertEqual(sha(_r(r["path"])),PIN.sha256)
    def test_wm_tampered_bytes_rejected_then_fallback(s):
        bad=bytearray(RET); bad[10]^=1; s.drop_resp(sp_resp(bytes(bad)))   # self-consistent lie about bytes, wrong sha for pin
        good=Route("carrier_good",lambda p:RET,weight=1)
        t=Transport([routes.sp_exact_bytes(routes.sp_response_dir(s.drop)),good],s.st,s.rt); r=t.acquire(PIN)
        s.assertEqual(r["via"],"carrier_good"); s.assertTrue(r["attempts"][0][1].startswith("integrity"))
    def test_wm_bad_base64_and_missing_drop_and_403(s):
        s.drop_resp(sp_resp(RET,content_base64="!!notb64")); f=routes.sp_exact_bytes(routes.sp_response_dir(s.drop)).fetch
        with s.assertRaises(RouteError): f(PIN)
        os.remove(s.drop+"/"+os.listdir(s.drop)[0])
        with s.assertRaises(RouteError): f(PIN)
        def e403(p): raise Exception("HTTP 403")
        with s.assertRaises(RouteError) as c: routes.sp_exact_bytes(e403).fetch(PIN)
        s.assertEqual(c.exception.kind,"connector")
    def test_wm_response_inconsistencies_rejected_even_if_bytes_would_verify(s):
        for resp in (sp_resp(RET,bytes=len(RET)+1), sp_resp(RET,content_base64=base64.b64encode(RET).decode()[:20]+"!"+base64.b64encode(RET).decode()[20:])):
            s.drop_resp(resp)
            with s.assertRaises(RouteError) as c: routes.sp_exact_bytes(routes.sp_response_dir(s.drop)).fetch(PIN)
            s.assertEqual(c.exception.kind,"integrity")
    def test_carrier_without_credential_is_skipped_not_anonymous(s):
        os.environ.pop("D009_CARRIER_TOKEN",None)
        c=routes.carrier(["false"],"D009_CARRIER_TOKEN"); t=Transport([c],s.st,s.rt)
        s.assertEqual(t.discover(),[]); r=t.acquire(PIN); s.assertEqual(r["status"],"ALL_ROUTES_FAILED"); s.assertEqual(r["attempts"],[])
    def test_carrier_with_credential_delivers_and_wrong_bytes_rejected(s):
        sh=s.d+"/car.sh"; _w(sh,('#!/bin/sh\n[ -n "$D009_CARRIER_TOKEN" ] || exit 7\ncat "%s"\n'%(FX+"/filed_return.md")).encode()); os.chmod(sh,0o755)
        os.environ["D009_CARRIER_TOKEN"]="x"
        try:
            r=Transport([routes.carrier([sh],"D009_CARRIER_TOKEN")],s.st,s.rt).acquire(PIN); s.assertEqual(r["via"],"authenticated_carrier")
            sh2=s.d+"/bad.sh"; _w(sh2,b"#!/bin/sh\necho wrong\n"); os.chmod(sh2,0o755)
            r2=Transport([routes.carrier([sh2],"D009_CARRIER_TOKEN")],s.d+"/st2",s.d+"/rt2").acquire(PIN); s.assertEqual(r2["status"],"ALL_ROUTES_FAILED")
        finally: os.environ.pop("D009_CARRIER_TOKEN",None)
    def test_ledger_weights_follow_route_ledger_rule(s):
        t=Transport([Route("a",lambda p:RET)],s.st,s.rt); t._record("a",True); t._record("a",False); t._record("a",False)
        s.assertEqual(t.stats["a"]["w"],0.25); t._record("a",True); s.assertEqual(t.stats["a"]["w"],0.4)
        s.assertTrue(t.ledger_delta()["proposal_only"])
    def test_crash_mid_materialise_leaves_no_partial_runtime_file(s):
        t=Transport([Route("a",lambda p:RET)],s.st,s.rt)
        import evidence_transport as et; orig=os.replace
        def boom(*a): raise OSError("simulated crash before rename")
        et.os.replace=boom
        try: r=t.acquire(PIN)
        finally: et.os.replace=orig
        s.assertEqual(r["status"],"ALL_ROUTES_FAILED"); s.assertFalse(os.path.exists(s.rt+"/ret.md"))
        r2=t.acquire(PIN); s.assertEqual(r2["status"],"OK")      # recovery without duplicate effect

class E(unittest.TestCase):
    def setUp(s): s.d=tempfile.mkdtemp(); s.p=s.d+"/pk"; os.makedirs(s.p)
    def tearDown(s): shutil.rmtree(s.d)
    def put(s,n,o): _w(s.p+"/"+n,(json.dumps(o) if not isinstance(o,bytes) else o))if False else _w(s.p+"/"+n,o if isinstance(o,bytes) else json.dumps(o).encode())
    def test_event_source(s):
        base={"goal":"EXECUTOR: d009 assure V20","work_object":"WO1","evidence_pins":["p1"]}
        s.put("a.json",dict(base,hot=True,failures=3))
        s.put("b.json",dict(base,goal="EXECUTOR: claude_code build",hot=True))      # not addressed
        s.put("c.json",b"{not json")                                                  # malformed isolated
        s.put("d.json",dict(base,work_object="WO2",supersedes="x"))
        s.put("e.json",base)                                                          # no trigger
        out=s.d+"/outbox.jsonl"
        r=mesh_events.scan(s.p,s.d+"/stt",out,budget_units=3,authenticated=True,entitled_contexts={"WO1","WO2","W"})
        dec={(x["packet"],x.get("trigger")):x["decision"] for x in r}
        s.assertEqual(dec[("a.json","hot_work_object")],"ADMITTED"); s.assertEqual(dec[("a.json","repeated_failure")],"ADMITTED")
        s.assertEqual(dec[("b.json",None)],"IGNORED_NOT_ADDRESSED"); s.assertEqual(dec[("c.json",None)],"SKIP_MALFORMED")
        s.assertEqual(dec[("d.json","corrected_return")],"ADMITTED"); s.assertEqual(dec[("e.json",None)],"NO_TRIGGER")
        r2=mesh_events.scan(s.p,s.d+"/stt",out,3,True,entitled_contexts={"WO1","WO2","W"})                                 # re-scan: idempotent
        s.assertTrue(all(x["decision"]!="ADMITTED" for x in r2))
        s.assertEqual(len(_r(out).decode().splitlines()),len(r)+len(r2))
    def test_unauthenticated_scan_admits_nothing_and_budget_holds(s):
        s.put("a.json",{"goal":"EXECUTOR: d009 x","work_object":"W","evidence_pins":["p"],"hot":True,"failures":2,"material_defect":True})
        r=mesh_events.scan(s.p,s.d+"/s1",s.d+"/o",5,False,entitled_contexts={"W"}); s.assertTrue(all(x["decision"]=="REJECT_UNAUTHENTICATED" for x in r))
        r=mesh_events.scan(s.p,s.d+"/s2",s.d+"/o",2,True,entitled_contexts={"W"}); s.assertEqual([x["decision"] for x in r].count("HELD_BUDGET"),1)

class L(unittest.TestCase):
    def test_bridge_into_existing_register_passes_existing_checker(s):
        spec=importlib.util.spec_from_file_location("chk",FX+"/evolve/learning_register_check.py"); chk=importlib.util.module_from_spec(spec); spec.loader.exec_module(chk)
        reg=json.loads(_r(FX+"/evolve/learning_register_v0.1.json")); base=sha(_r(FX+"/evolve/learning_register_v0.1.json"))
        prior=sha(_r(FX+"/evolve/register_delta_v0.2_to_v0.3.json")); s.assertEqual(base[:8],"397f1eb7")
        d=tempfile.mkdtemp()
        try:
            t=Transport([Route("wm_exact_bytes",lambda p:(_ for _ in ()).throw(RouteError("HTTP 403","connector"))),Route("gh",lambda p:RET,weight=1)],d+"/st",d+"/rt")
            t.acquire(PIN,wo="WO-V20-D009",ctx="CTX-SYNAPSYS"); t2=Transport([Route("wm_exact_bytes",lambda p:(_ for _ in ()).throw(RouteError("HTTP 403","connector")))],d+"/st",d+"/rt3"); t2.acquire(Pin("x",sha(b"x"),1))
            rt=learning_bridge.run_retest(learning_bridge.key_of("evidence_route:wm_exact_bytes","connector"),
                [sys.executable,"-I",H+"/test_wiring.py","R.test_wm_bad_base64_and_missing_drop_and_403"],candidate_tree_id="t"*64,signing_key=b"k"*32)
            s.assertTrue(rt["executed"] and rt["result"]=="pass",rt)
            delta=learning_bridge.build_delta(_r(d+"/st/learning.jsonl").decode(),base,prior,16,"E-D009-TRANSPORT",
                {"path":WM,"sha256":PIN.sha256,"bytes":PIN.size},
                {"service_ref":"SC-09","secondary":["GV-EVI-005"],"method_pattern_refs":[],"owner_assignment":"PROPOSED","action_owner":"D009 transport owner; D007 release"},
                retests={rt["key"]:rt})
        finally: shutil.rmtree(d)
        s.assertEqual(len(delta["add_defects"]),1)      # same (control, mechanism) merged, no duplicate register entry
        s.assertEqual(chk.check(reg),[])                # baseline clean
        merged=learning_bridge.apply(reg,True,delta); errs=chk.check(merged); s.assertEqual(errs,[],errs)
        bad=json.loads(json.dumps(merged)); bad["defects"][-1]["status"]="accepted"
        s.assertNotEqual(chk.check(bad),[])             # checker still polices over-claiming
if __name__=="__main__": unittest.main(verbosity=2)
