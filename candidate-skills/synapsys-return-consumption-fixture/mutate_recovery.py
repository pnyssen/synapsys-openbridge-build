"""Mutants of dispatch_projection.py and durable_store.py; each must be killed by the baseline, regression or durable tests.
M1 is the original failure (consumed without dispatch update). Run: python3 -I mutate_recovery.py"""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = open(os.path.join(HERE, "dispatch_projection.py")).read()
MUT = [
 ("M1 consumed without dispatch update (original defect)", 'state["consumed"].discard(key)', 'pass'),
 ("M2 exception swallowed but left consumed", 'if not was_consumed and out["dispatch_state"] not in COMMITTED:', 'if not was_consumed and out["dispatch_state"] not in COMMITTED + ("WRITE_FAILED_RETRY",):'),
 ("M3 CAS-lost left consumed", 'COMMITTED = ("LINKED", "ALREADY_LINKED_NOOP")', 'COMMITTED = ("LINKED", "ALREADY_LINKED_NOOP", "CAS_LOST_NO_WRITE")'),
 ("M4 no readback verification", 'if not back or back.get("x_return_ref") != ref or back.get("x_dispatch_status") != "review":', 'if False:'),
 ("M5 overwrite a conflicting return", '    if row.get("x_return_ref"):\n        out["dispatch_state"] = "CONFLICTING_RETURN"', '    if False:\n        out["dispatch_state"] = "CONFLICTING_RETURN"'),
 ("M6 CAS drops return_ref guard (overwrite)", '{"x_return_ref": False, "x_dispatch_status": row["x_dispatch_status"]}', '{"x_dispatch_status": row["x_dispatch_status"]}'),
 ("M7 needs_you repeated every retry", 'if key in seen: out["needs_you"] = False', 'if False: pass'),
 ("M8 closed-record hold left consumed", 'COMMITTED = ("LINKED", "ALREADY_LINKED_NOOP")', 'COMMITTED = ("LINKED", "ALREADY_LINKED_NOOP", "STATUS_NOT_OPEN_NO_WRITE")'),
 ("M9 no-op duplicate rewrites the record", 'return out  # duplicate delivery or lost Worker state', 'pass'),
 ("M10 status moves to complete (acceptance)", '"x_dispatch_status": "review", "x_returned_at"', '"x_dispatch_status": "complete", "x_returned_at"'),
]
DST = open(os.path.join(HERE, "durable_store.py")).read()
TESTS = ("test_return_to_dispatch_record.py", "test_recovery_regression.py", "test_durable_recovery.py")
MUT += [
 ("D1 consumption persisted at add() (original defect on persistent storage)", "def add(self, key): self.transient.add(key)", "def add(self, key): self.commit(key)", "durable_store.py"),
 ("D2 dispatch CAS ignores expected values (overwrite)", "for k, v in expect.items():\n            assert k in self.FIELDS", "for k, v in ():\n            assert k in self.FIELDS", "durable_store.py"),
 ("D3 consumption never committed (stranded replay cost)", 'state["consumed"].commit(key, out.get("ref"))', "pass", "dispatch_projection.py"),
 ("D4 no transaction: UPDATE autocommits before the log write", 'self.c.execute("BEGIN IMMEDIATE")', 'pass', "durable_store.py"),
]
def run(srcs):
    d = tempfile.mkdtemp(); shutil.copytree(os.path.join(HERE, "vendor"), os.path.join(d, "vendor"))
    for f in TESTS + ("durable_worker.py",): shutil.copy(os.path.join(HERE, f), d)
    for n, t in srcs.items(): open(os.path.join(d, n), "w").write(t)
    r = [subprocess.run([sys.executable, "-I", f], cwd=d, capture_output=True, text=True).returncode for f in TESTS]
    shutil.rmtree(d); return r
BASE = {"dispatch_projection.py": SRC, "durable_store.py": DST}
assert run(BASE) == [0, 0, 0], "baseline must pass"
killed = 0
for item in MUT:
    name, a, b = item[:3]; tgt = item[3] if len(item) > 3 else "dispatch_projection.py"
    assert BASE[tgt].count(a) == 1, name
    r = run(dict(BASE, **{tgt: BASE[tgt].replace(a, b)})); k = any(r); killed += k
    print(("KILLED  " if k else "SURVIVED"), name, r)
print("mutants killed %d/%d" % (killed, len(MUT))); sys.exit(0 if killed == len(MUT) else 1)
