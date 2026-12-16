import re, subprocess, sys, pathlib
src = pathlib.Path("admission.py").read_text()
M = [
 ("no-window-check", 'if w.start is None:', 'if False:'),
 ("expiry-off", 'now >= w.start + w.days * 86400', 'False'),
 ("self-assign-ok", 'allocator not in ALLOCATORS', 'False'),
 ("scope-ignored", 'cls not in ORDER or cls not in w.scope', 'cls not in ORDER'),
 ("cap-ignored", 'est_usd > led.headroom() + 1e-9', 'False'),
 ("held-not-counted", 'self.window.cap_usd - self.spent() - self.held()', 'self.window.cap_usd - self.spent()'),
 ("conc-ignored", 'len(led.reserved) >= led.concurrency', 'False'),
 ("dup-wo-ok", 'any(x[0] == wo for x in led.reserved.values())', 'False'),
 ("dup-run-ok", 'run_id in led.reserved or run_id in led.settled', 'False'),
 ("no-lock", 'with led._lock:\n        w = led.window', 'if True:\n        w = led.window'),
 ("release-spends", 'return led.reserved.pop(run_id, None) is not None', 'x = led.reserved.pop(run_id, None); led.settled[run_id] = x[2] if x else 0; return x is not None'),
 ("order-reversed", 'for c in ORDER:\n        if c in scope', 'for c in reversed(ORDER):\n        if c in scope'),
]
killed = 0
for name, a, b in M:
    assert a in src, name
    pathlib.Path("admission.py").write_text(src.replace(a, b, 1))
    r = subprocess.run([sys.executable, "-m", "unittest", "test_admission"], capture_output=True)
    ok = r.returncode != 0; killed += ok
    print(("KILLED  " if ok else "SURVIVED"), name)
pathlib.Path("admission.py").write_text(src)
print(f"{killed}/{len(M)} killed")
