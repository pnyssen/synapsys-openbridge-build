"""Runs mutants on COPIES (never the sources). Exit 1 if any mutant survives."""
import shutil, subprocess, sys, tempfile, os
src = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUTS = [("wm_retrieval/paths.py",'while p.startswith(ROOT_PREFIX)','if p.startswith(ROOT_PREFIX)'),
("wm_retrieval/paths.py",'name.endswith(REFUSED_EXT) or "." not in name','name.endswith(REFUSED_EXT)'),
("wm_retrieval/resolver.py",'if got.get("sha256") and got["sha256"] != real_sha','if False'),
("wm_retrieval/resolver.py",'if exp_sha and real_sha != exp_sha.lower()','if False'),
("wm_retrieval/resolver.py",'if exp_bytes is not None and real_n != exp_bytes','if False'),
("wm_retrieval/resolver.py",'if verdict == "ABSENT"','if verdict == "NEVER"'),
("wm_retrieval/resolver.py",'self.refresh_ids(); exercised','exercised'),
("wm_retrieval/resolver.py",'attempts < self.max_attempts','True'),
("wm_retrieval/resolver.py",'clean = ok and attempts == 1 and not trail','clean = ok'),
("wm_retrieval/resolver.py",'if (route, p) not in tried_reread:','if False:'),
("wm_retrieval/resolver.py",'if cls == F.TRANSIENT and (route, p) not in transient_used:','if False:'),
("wm_retrieval/closure.py",'e["ts"] > fx["built_ts"]','True'),
("wm_retrieval/closure.py",'e["evidence_grade"] == "OBSERVED"]\n        proof','True]\n        proof'),
("wm_retrieval/closure.py",'if not (regression_test and test_passed)','if False'),
("wm_retrieval/closure.py",'and not recur',''),
("wm_retrieval/measures.py",'if n < need','if False'),
("wm_retrieval/measures.py",'if m in seen: recurring += 1','pass'),
("wm_retrieval/failures.py",'return UNCLASSIFIED\n','return NOTFOUND\n'),
("wm_retrieval/events.py",'raise ValueError("bad actual_result")','pass'),
("wm_retrieval/closedloop_binding.py",'if any(t[2] == "parent_check" and t[3] == "ABSENT" for t in trail)','if False'),
("wm_retrieval/closedloop_binding.py",'if last in (F.HASH, F.BYTES)','if False'),
("wm_retrieval/closedloop_binding.py",'if res.ok: return res.data','if True: return res.data'),
]
killed = 0; surv = []
for i, (f, a, b) in enumerate(MUTS):
    d = tempfile.mkdtemp(); d2 = os.path.join(d, "w"); shutil.copytree(src, d2, ignore=shutil.ignore_patterns("__pycache__"))
    t = open(os.path.join(d2, f)).read()
    if a not in t: print("NOMATCH", i, a); surv.append(i); continue
    open(os.path.join(d2, f), "w").write(t.replace(a, b, 1))
    try: r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests"], cwd=d2, capture_output=True, text=True, timeout=30); k = r.returncode != 0
    except subprocess.TimeoutExpired: k = True
    killed += k
    if not k: surv.append(i); print("SURVIVED", i, f, a)
    shutil.rmtree(d)
print(f"killed {killed} of {len(MUTS)}"); sys.exit(1 if surv else 0)
