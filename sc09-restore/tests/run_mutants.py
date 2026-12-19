"""Mutate classify_core.js on a COPY; every mutant must be killed by parity.test.js."""
import os, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H)
M = [("/^\\s*EXECUTOR", "/\\s*EXECUTOR"), ("returnStatus===200?'RETURN_PRESENT_UNCONSUMED'", "returnStatus>=200?'RETURN_PRESENT_UNCONSUMED'"),
     ("WORKER_LANES.includes(lane))cls='WORKER_ACTIONABLE'", "WORKER_LANES.includes(lane)||lane===null)cls='WORKER_ACTIONABLE'"),
     ("else if(lane===null&&hint)cls='ROUTE_WAITING_UNMARKED'", "else if(lane===null&&hint)cls='ROUTE_WAITING'"),
     ("returnStatus===404?'RETURN_PENDING':'RETURN_UNVERIFIED'", "returnStatus===404?'RETURN_PENDING':'RETURN_PENDING'"),
     ("else cls='UNADDRESSED';", "else cls='WORKER_ACTIONABLE';"), ("if(flags.unreadable)cls='UNREADABLE';", "if(false)cls='UNREADABLE';"),
     ("&&!OWNER_LANES.includes(lane))cls='AMBIGUOUS'", "&&false)cls='AMBIGUOUS'"), ("flags.returnPathInvalid||flags.unreadable", "flags.unreadable"), ("['d002','d007','d009']", "['d002','d007']")]
killed = 0
for a, b in M:
    d = tempfile.mkdtemp(); shutil.copytree(R, d + "/r", ignore=shutil.ignore_patterns(".git"))
    p = d + "/r/n8n/classify_core.js"; s = open(p).read(); assert a in s, a
    open(p, "w").write(s.replace(a, b, 1))
    r = subprocess.run(["node", d + "/r/tests/parity.test.js"], capture_output=True); k = r.returncode != 0; killed += k; print(("KILLED  " if k else "SURVIVED"), a[:50])
    shutil.rmtree(d)
print(f"mutants killed {killed}/{len(M)}"); sys.exit(0 if killed == len(M) else 1)
