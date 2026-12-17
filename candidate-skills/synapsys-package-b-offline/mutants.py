import subprocess, shutil, sys, os
M = [('dispatch_map.py', "v not in ('PASS', 'ACCEPT', 'ACCEPTED')", "v in ('NOPE',)"),
     ('dispatch_map.py', "len(candidates) > 1", "len(candidates) > 2"),
     ('dispatch_map.py', "len(candidates) > 1:\n        return 'IDENTITY", "len(candidates) > 1 and 0:\n        return 'IDENTITY"),
     ('perf_evidence.py', "r.get('confirmed_by')", "True"),
     ('perf_evidence.py', "tm['accepted'] >= 3", "tm['accepted'] >= 1"),
     ('perf_evidence.py', "gaps.append('rework_effort')", "pass"),
     ('perf_evidence.py', "> _t(r['due_at'])", "< _t(r['due_at'])")]
killed = 0
for f, a, b in M:
    src = open(f).read(); assert a in src, a
    open(f, 'w').write(src.replace(a, b, 1))
    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-x', 'tests'], capture_output=True)
    open(f, 'w').write(src)
    killed += r.returncode != 0
print('killed %d/%d' % (killed, len(M)))
