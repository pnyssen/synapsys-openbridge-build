"""Mutate promotion_gate.py on a COPY; each mutant must be killed by tests/test_promotion_gate.py."""
import os, shutil, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H)
M = [('>= 1: return {"decision": "NO_PROMOTE", "reason": "MAX_ONE', '>= 2: return {"decision": "NO_PROMOTE", "reason": "MAX_ONE'),
 ('if len(data) != packet["bytes"]', 'if False'), ('if sha(data) != packet["sha256"]', 'if False'), ('if not m: return', 'if False: return'),
 ('or m.group(2).decode() != packet["manifest_sha256"]', ''), ('if st == "DONE": return', 'if False: return'), ('if st == "CORRUPT": return', 'if False: return'),
 ('if st == "NONE" and not ledger.claim(key)', 'if False'), ('named = [packet["expected_return"], *packet.get("alternates", [])]', 'named = list(present)'),
 ('if len(data) > MAX_BYTES', 'if False and len(data) > MAX_BYTES'), ('if key in self.applied: return False', 'pass'),
 ('os.replace(t, self._p(k, "done"))', 'open(self._p(k, "done"), "w").write("{")'), ('run["promoted"] = run.get("promoted", 0) + 1', 'pass'),
 ('if not ctx or ctx not in run.get("entitled_contexts", ())', 'if False'), ('if run["now"] > vu', 'if False'), ('if not run.get("now"): return', 'if False: return'), ('key = sha((ctx + "|" +', 'key = sha(("" + "|" +'),
 ('"duplicates_contained": [p for p in hits[1:]]', '"duplicates_contained": []')]
k = 0
for a, b in M:
    d = tempfile.mkdtemp(); shutil.copytree(R, d + "/r", ignore=shutil.ignore_patterns(".git", "__pycache__"))
    p = d + "/r/promotion_gate.py"; s = open(p).read(); assert a in s, a
    open(p, "w").write(s.replace(a, b, 1))
    r = subprocess.run([sys.executable, "-I", "-m", "unittest", "discover", "-s", d + "/r/tests", "-p", "test_promotion_gate.py"], capture_output=True, cwd=d + "/r")
    ok = r.returncode != 0; k += ok; print(("KILLED  " if ok else "SURVIVED"), a[:60]); shutil.rmtree(d)
print(f"promotion mutants killed {k}/{len(M)}"); sys.exit(0 if k == len(M) else 1)
