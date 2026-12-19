"""Permanent regression of the original incident, using the REAL four pinned files via live GitHub,
with the WM route failing exactly as observed (HTTP 403). Not a simulation of the files."""
import os, sys, time, json, shutil, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from evidence_transport import *
from evidence_transport import _r,_w
from engagement import Admission

R="pnyssen/synapsys-openbridge-build"
PINS=[Pin("d009_standalone_acceptance_20261217.tgz","fec172cf385b9bf15c4ba84ec6415323b3985b096e6eae41a6c7f86f501f9e96",36355,R,"87a9273b","d009-handoff-20261219/d009_standalone_acceptance_20261217.tgz"),
 Pin("d009_package_20261216_v2.tgz","46629d98f10e20da2a4913ff884f1cab5e3f86045e28948a6df2cd22c524687d",1295660,R,"4ecb4494","d009-handoff/d009_package_20261216_v2.tgz"),
 Pin("synapsys_v20_cumulative_20261217.zip","ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411",1774040,R,"87a9273b","d009-handoff-20261219/synapsys_v20_cumulative_20261217.zip"),
 Pin("brief_addendum_E_20261217.md","d7e5df0c46a963312f2f03ac2c03e8243bbae763c0a56a2d3368ce7a38abb3df",1774,R,"87a9273b","d009-handoff-20261219/brief_addendum_E_20261217.md")]
LIVE = os.environ.get("LIVE","1")=="1"

def wm_403(pin): raise RouteError("HTTP 403 sharepoint search","connector")
calls={"wm":0,"gh":0}
def counted(n,f):
    def g(pin): calls[n]+=1; return f(pin)
    return g
def mk(state, rt, gh):
    return Transport([Route("wm_exact_bytes",counted("wm",wm_403),weight=0),
                      Route("github_pinned",counted("gh",gh),weight=1)], state, rt)

def fake_gh(pin):  # offline determinism for non-live mode: serve from already-verified local copy
    return open(os.path.join(os.environ["FETCHED"],os.path.basename(pin.path)),"rb").read()

class T(unittest.TestCase):
    def setUp(s):
        s.d=tempfile.mkdtemp(); s.st=s.d+"/state"; s.rt=s.d+"/runtime"; calls.update(wm=0,gh=0)
        s.gh = github_pinned if LIVE else fake_gh
    def tearDown(s): shutil.rmtree(s.d)

    def test_incident_all_four_materialised_after_403(s):
        t=mk(s.st,s.rt,s.gh)
        for p in PINS:
            r=t.acquire(p,wo="WO-V20-D009",ctx="CTX-SYNAPSYS")
            s.assertEqual(r["status"],"OK",r); s.assertEqual(r["via"],"github_pinned")
            b=_r(r["path"]); s.assertEqual((len(b),sha(b)),(p.size,p.sha256))
        s.assertGreaterEqual(calls["wm"],1)            # preferred route really failed
        recs=[json.loads(l) for l in _r(s.st+"/learning.jsonl").decode().splitlines()]
        s.assertTrue(all(r["failure_mechanism"]=="connector" for r in recs))

    def test_wrong_bytes_rejected_not_materialised(s):
        bad=Pin(PINS[3].name,"0"*64,PINS[3].size,*[getattr(PINS[3],k) for k in ("repo","ref","path")])
        r=mk(s.st,s.rt,s.gh).acquire(bad)
        s.assertEqual(r["status"],"ALL_ROUTES_FAILED"); s.assertFalse(os.path.exists(s.rt+"/"+bad.name))

    def test_idempotent_no_duplicate_effect(s):
        t=mk(s.st,s.rt,s.gh); t.acquire(PINS[3]); g=calls["gh"]
        r=t.acquire(PINS[3]); s.assertTrue(r["via"].startswith("dedup")); s.assertEqual(calls["gh"],g)

    def test_corrupt_runtime_copy_recovered(s):
        t=mk(s.st,s.rt,s.gh); r=t.acquire(PINS[3]); _w(r["path"],_r(r["path"])+b"x")
        r2=t.acquire(PINS[3]); s.assertEqual(sha(_r(r2["path"])),PINS[3].sha256)

    def test_all_routes_fail_is_not_hold_and_names_next(s):
        t=Transport([Route("wm",wm_403)],s.st,s.rt); r=t.acquire(PINS[3])
        s.assertEqual(r["status"],"ALL_ROUTES_FAILED"); s.assertIn("last-resort",r["next"])

    def test_antifragile_second_traversal_improves(s):
        """Traversal 1 pays the 403; learning demotes the route; traversal 2 (fresh runtime, same state)
        tries 1 route not 2. Measured on attempts, not claimed."""
        t=mk(s.st,s.rt,s.gh); r1=t.acquire(PINS[3]); shutil.rmtree(s.rt); os.remove(s.st+"/store/"+PINS[3].sha256)
        t2=mk(s.st,s.rt,s.gh); r2=t2.acquire(PINS[3])
        s.assertEqual(len(r1["attempts"]),2); s.assertEqual(len(r2["attempts"]),1)
        s.assertEqual(t2.order()[0].name,"github_pinned")

    def test_route_unavailable_skipped(s):
        t=Transport([Route("wm",wm_403,available=lambda:False),Route("gh",s.gh,weight=1)],s.st,s.rt)
        r=t.acquire(PINS[3]); s.assertEqual(r["attempts"],[("gh","ok")])

class A(unittest.TestCase):
    def test_admission(s):
        d=tempfile.mkdtemp(); a=Admission(d,budget_units=2,entitled_contexts={"WO1"})
        sc={"context":"WO1","work_object":"WO-1","evidence_pins":["a"]}; ev={"trigger":"missing_evidence"}
        s.assertEqual(a.admit(ev,False,sc),"REJECT_UNAUTHENTICATED")
        s.assertEqual(a.admit({"trigger":"x"},True,sc),"REJECT_UNKNOWN_TRIGGER")
        s.assertEqual(a.admit(ev,True,{}),"REJECT_NO_SCOPE")
        s.assertEqual(a.admit(ev,True,sc),"ADMITTED")
        s.assertEqual(Admission(d,2,entitled_contexts={"WO1"}).admit(ev,True,sc),"DUPLICATE_NOOP")   # durable across restart
        s.assertEqual(a.admit({"trigger":"material_defect"},True,sc),"ADMITTED")
        s.assertEqual(a.admit({"trigger":"repeated_failure"},True,sc),"HELD_BUDGET")
if __name__=="__main__": unittest.main(verbosity=2)
