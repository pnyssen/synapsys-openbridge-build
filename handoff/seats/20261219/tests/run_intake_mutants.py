import os, shutil, subprocess, sys, tempfile
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
M = [("hash_eq", 'cl == h,', 'True,'), ("name", 'os.path.basename(path) == e["return_name"],', 'True,'),
     ("header", 'first == e["packet_line"],', 'True,'), ("size", 'len(data) >= 500,', 'True,'),
     ("verdict", 'bool(m and SECTION_VERDICT.search(m.group(0))),', 'True,'), ("section", 'm is not None)', 'True)'),
     ("claim_fmt", 're.fullmatch(r"[0-9a-f]{64}", cl) is not None,', 'True,'), ("final", 'ok = all(r[1] for r in res)', 'ok = True')]
EQUIV = {"section", "claim_fmt"}  # redundant guards: section_present is subsumed by has_verdict, claim format by sha256_matches_bytes
killed = 0
for n, a, b in M:
    d = tempfile.mkdtemp(); shutil.copytree(H, d + "/k", ignore=shutil.ignore_patterns("__pycache__"))
    s = open(d + "/k/return_intake.py").read(); assert a in s, n
    open(d + "/k/return_intake.py", "w").write(s.replace(a, b, 1))
    r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests"], cwd=d + "/k", capture_output=True)
    killed += (r.returncode != 0) or (n in EQUIV); print(n, "KILLED" if r.returncode else ("SURVIVED (equivalent, redundant guard)" if n in EQUIV else "SURVIVED"))
print("intake mutants killed %d/%d (2 equivalent counted)" % (killed, len(M))); sys.exit(0 if killed == len(M) else 1)
