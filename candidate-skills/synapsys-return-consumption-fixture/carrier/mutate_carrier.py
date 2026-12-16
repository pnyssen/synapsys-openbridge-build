"""Mutants of carrier_wiring.cjs; each must be killed by test_carrier_wiring.cjs. Run: python3 -I mutate_carrier.py"""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = open(os.path.join(HERE, "carrier_wiring.cjs")).read()
MUT = [
 ("C1 consume before dispatch link (original shape)", "const d = linkDispatch(db, k, rid, tid, linkKill);", "await L.consumeReturn(store, pred, consumer, cfg); const d = linkDispatch(db, k, rid, tid, linkKill);"),
 ("C2 admit next even when the dispatch link failed", "if (!LINKED.has(d.dispatch_state) && d.harness_state !== 'SKIPPED_CONSUMED') return", "if (false) return"),
 ("C3 link process death treated as linked", "if (d.died) return { released: false, at: 'link', state: 'LINK_PROCESS_DIED' };", "if (d.died) { d.dispatch_state = 'LINKED'; delete d.died; }"),
 ("C4 replay of an already-linked record treated as not linked", "const LINKED = new Set(['LINKED', 'ALREADY_LINKED_NOOP']);", "const LINKED = new Set(['LINKED']);"),
]
def run(src):
    d = tempfile.mkdtemp(); shutil.copytree(os.path.join(HERE, ".."), os.path.join(d, "fx"), ignore=shutil.ignore_patterns("__pycache__", ".git"))
    open(os.path.join(d, "fx", "carrier", "carrier_wiring.cjs"), "w").write(src)
    r = subprocess.run(["node", "test_carrier_wiring.cjs"], cwd=os.path.join(d, "fx", "carrier"), capture_output=True, text=True).returncode
    shutil.rmtree(d); return r
assert run(SRC) == 0, "baseline must pass"
k = 0
for name, a, b in MUT:
    assert SRC.count(a) == 1, name
    r = run(SRC.replace(a, b)); k += r != 0; print("KILLED  " if r else "SURVIVED", name)
print("carrier mutants killed %d/%d" % (k, len(MUT))); sys.exit(0 if k == len(MUT) else 1)
