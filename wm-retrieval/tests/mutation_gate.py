import os, re, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = [("alt tried check removed", 'if not alt and not str((d or {}).get("alternate_none_reason", "")).strip():', 'if False:'),
 ("retry check removed", 'elif len(prim) < 2 and', 'elif False and'),
 ("hold w/o attempts allowed", 'if "HOLD" in cl and not non_tool_hold and not ledger:', 'if False:'),
 ("not_filed blocker optional", 'reject.append("NOT_FILED_WITHOUT_BLOCKER")', 'pass'),
 ("blocker may cite OK entry", 'or ledger[ref].get("result") != "ERROR"', 'or False'),
 ("vague reason accepted", 'elif VAGUE_REASONS.match(str(b.get("observed", ""))) or', 'elif'),
 ("no-blocker phrase ignored", 'if not ok and NO_BLOCKER_PHRASES.search(text):', 'if False:'),
 ("attempt sequence unchecked", 'if e["attempt"] != last.get(key, 0) + 1:', 'if False:'),
 ("ts regression unchecked", 'if prev_ts and t < prev_ts:', 'if False:'),
 ("hold_basis owner not required", 'and str(hold_basis.get("owner", "")).strip() and', 'and True and'),
 ("stop w/o ledger allowed", 'reject.append("STOP_WITHOUT_ATTEMPTS")', 'pass'),
 ("implicit prose stops ungated", 'if IMPLICIT.search(text):', 'if False:'),
 ("hold_basis excuses retrieval stop", 'non_tool_hold = (cl == ["HOLD"] and', 'non_tool_hold = (True and')]
CMD = [sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_execution_gate.py"]
b = subprocess.run(CMD, cwd=ROOT, capture_output=True, text=True)
print("BASELINE", "PASS" if b.returncode == 0 else "FAIL (mutant results would be meaningless)"); assert b.returncode == 0, b.stderr[-300:]
killed = 0
for name, a, b in M:
    d = tempfile.mkdtemp(); shutil.copytree(ROOT, os.path.join(d, "w"), ignore=shutil.ignore_patterns("__pycache__"))
    p = os.path.join(d, "w", "wm_retrieval", "execution_gate.py"); s = open(p).read()
    assert a in s, name; open(p, "w").write(s.replace(a, b, 1))
    r = subprocess.run(CMD, cwd=os.path.join(d, "w"), capture_output=True, text=True)
    k = r.returncode != 0; killed += k; print(("KILLED  " if k else "SURVIVED"), name); shutil.rmtree(d)
print(killed, "/", len(M))
