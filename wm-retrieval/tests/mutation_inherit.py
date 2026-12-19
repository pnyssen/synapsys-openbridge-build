import os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = [("sha check off", 'if hashlib.sha256(b).hexdigest() != c.get("x_sha256"):', 'if False:'),
 ("marker count not exact", 'if n != 1:', 'if n < 1:'),
 ("text equality off", 'elif cl["clause_text"].strip() not in text:', 'elif False:'),
 ("pin check off", 'if hashlib.sha256((cl["clause_text"].strip() + "\\n").encode()).hexdigest() != cl["clause_sha256"]:', 'if False:'),
 ("copy scan off", 'if copies:', 'if False:'),
 ("supersession name off", 'if c.get("x_supersession_of") != s.get("id"):', 'if False:'),
 ("same-sha overwrite allowed", 'if c.get("x_sha256") == s.get("x_sha256"):', 'if False:'),
 ("link check off", 'if r["code"] not in linked:', 'if False:'),
 ("deprecated not exempt", 'if r.get("status") == "deprecated": continue', 'pass'),
 ("no-bytes fails open", 'if b is None: return ["NO_CARRIER_BYTES (retrieval receipt missing)"]', 'if b is None: b = b""')]
k = 0
for n, a, b in M:
    d = tempfile.mkdtemp(); w = os.path.join(d, "w"); shutil.copytree(ROOT, w, ignore=shutil.ignore_patterns("__pycache__"))
    p = os.path.join(w, "wm_retrieval", "inheritance_verify.py"); s = open(p).read(); assert a in s, n; open(p, "w").write(s.replace(a, b, 1))
    r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_inheritance_verify.py"], cwd=w, capture_output=True, text=True)
    ok = r.returncode != 0; k += ok; print("KILLED  " if ok else "SURVIVED", n); shutil.rmtree(d)
print(k, "/", len(M))
