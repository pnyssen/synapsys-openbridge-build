import os, subprocess, sys, shutil, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(ROOT, "seat_intake.py")).read()
M = [
 ("no multi-block check", 'if len(BLOCKS.findall(text)) > 1:', 'if False:'),
 ("extra stop ignores ledger need", 'and not ledger and not (d or {}).get("hold_basis"):', 'and False:'),
 ("NOT_RUN token ignored", 'or NOT_RUN_TOKEN.search(text)) and', ') and'),
 ("PARTIAL disposition ignored", '(INCOMPLETE|UNVERIFIED|PARTIAL)', '(INCOMPLETE|UNVERIFIED)'),
 ("no error-entry rule", 'codes.add(f"STEP_{sid}_NO_ERROR_ENTRY")', 'pass'),
 ("no retry rule", 'codes.add(f"STEP_{sid}_TRANSIENT_NOT_RETRIED")', 'pass'),
 ("no alternate rule", 'codes.add(f"STEP_{sid}_ALTERNATE_NOT_TRIED")', 'pass'),
 ("dep on done accepted", 'codes.add(f"STEP_{sid}_DEP_NOT_FAILED")', 'pass'),
 ("missing steps not flagged", 'codes.add(f"STEP_{sid}_MISSING")', 'pass'),
 ("no RETURN_END rule", 'codes.add("NO_RETURN_END")', 'pass'),
 ("done count not checked", 'codes.add("RETURN_END_DONE_MISMATCH")', 'pass'),
 ("complete-claim with missing ok", 'codes.add("RETURN_END_CLAIMS_COMPLETE_WITH_MISSING_STEPS")', 'pass'),
 ("PARTIAL step not backed", '("NOT_RUN", "FAILED", "PARTIAL")', '("NOT_RUN", "FAILED")'),
 ("decision not required", 'codes.add("NO_DECISION_LINE")', 'pass'),
 ("gate hash unchecked", 'if hashlib.sha256(raw).hexdigest() != GATE_SHA256:', 'if False:'),
]
killed = 0
for name, a, b in M:
    assert src.count(a) >= 1, name
    d = tempfile.mkdtemp(); os.makedirs(d + "/tests")
    open(d + "/seat_intake.py", "w").write(src.replace(a, b, 1))
    for f in ("execution_gate.py", "EXECUTION_GATE_VECTORS_20261219_v1.json"): shutil.copy(os.path.join(ROOT, f), d)
    shutil.copy(os.path.join(ROOT, "tests/test_seat_intake.py"), d + "/tests")
    r = subprocess.run([sys.executable, "-I", d + "/tests/test_seat_intake.py"], capture_output=True, text=True)
    k = r.returncode != 0; killed += k; print(("KILLED  " if k else "SURVIVED"), name)
print(f"{killed}/{len(M)} killed"); sys.exit(0 if killed == len(M) else 1)
