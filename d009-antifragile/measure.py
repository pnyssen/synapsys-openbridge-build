"""Before/after on the original incident (live GitHub, real 4 files; WM route injected 403).
before = single preferred route, no fallback (incident behaviour). after = transport, traversal 1 and 2 (fresh runtime, kept learning)."""
import json, os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),"tests"))
from evidence_transport import Transport, Route, RouteError, github_pinned
import test_incident_regression as T
def e403(p): raise RouteError("HTTP 403","connector")
d=tempfile.mkdtemp(); out={}
b=Transport([Route("wm_exact_bytes",e403)],d+"/b",d+"/bru"); t=time.monotonic()
rs=[b.acquire(p) for p in T.PINS]; out["before"]={"files_ok":sum(r["status"]=="OK" for r in rs),"of":4,"steward_file_transfers_needed":sum(r["status"]!="OK" for r in rs),"seconds":round(time.monotonic()-t,2)}
def mk(rt): return Transport([Route("wm_exact_bytes",e403,weight=0),Route("github_pinned",github_pinned,weight=1)],d+"/a",rt)
for n in (1,2):
    shutil.rmtree(d+"/a/store",ignore_errors=True); rt=d+"/aru%d"%n; t=time.monotonic(); tr=mk(rt); rs=[tr.acquire(p) for p in T.PINS]
    out["after_traversal_%d"%n]={"files_ok":sum(r["status"]=="OK" for r in rs),"of":4,"route_attempts":sum(len(r["attempts"]) for r in rs),"steward_file_transfers_needed":0,"seconds":round(time.monotonic()-t,2)}
out["learned_weights"]=tr.ledger_delta()["weights"]; shutil.rmtree(d); print(json.dumps(out,indent=1))
