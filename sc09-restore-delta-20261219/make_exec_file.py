import json, hashlib, os
R = "/home/claude/synapsys-openbridge-build/sc09-restore/"
names = ["gate_route_classifier.py", "promotion_gate.py", "n8n/ADDITIVE_PATCH.json"] + ["fixtures/" + f for f in sorted(os.listdir(R + "fixtures"))] + \
 ["tests/" + f for f in ["test_promotion_gate.py", "test_a03_a09.py", "test_classifier.py", "parity.test.js", "nodes_sim.test.js", "run_mutants.py", "run_promotion_mutants.py"]]
files, sums = {}, {}
for n in names:
    b = open(R + n, "rb").read(); b.decode("ascii"); t = b.decode()
    files[n] = t.split("\n"); sums[n] = hashlib.sha256(b).hexdigest()
def dump(d, ind):
    out = ["{"]; ks = list(d)
    for i, k in enumerate(ks):
        v = d[k]
        if isinstance(v, list):
            out.append(" " + json.dumps(k) + ": [")
            out += ["  " + json.dumps(x) + ("," if j < len(v) - 1 else "") for j, x in enumerate(v)]
            out.append(" ]" + ("," if i < len(ks) - 1 else ""))
        else:
            out.append(" " + json.dumps(k) + ": " + json.dumps(v) + ("," if i < len(ks) - 1 else ""))
    out.append("}"); return "\n".join(out)
head = '''# D009 SEQ6 EXEC FILE. Self-contained: paste this whole text into your Python tool and run it. No archive, no connector, no files needed.
# It rebuilds the tested sources from the embedded text, checks each against its filed sha256 (A01), then runs the regression and
# prints one result line per check and a final OUTPUT_SHA256 over all lines above it. Compare the lines and that hash with the start file.
# Optional: set EXPORT = "/path/to/PRESTATE_EXPORT_RKm9SGtRU0elNB2B_0a9a1741.json" (sha256 3756e822...cae) for the A02 export comparison.
# Offline checks only; nothing here touches n8n, the Worker or Odoo. Needs python3; node is used for the JS checks if present.
import hashlib, json, os, shutil, subprocess, sys, tempfile, unittest
EXPORT = None
FILES = '''
tail = r'''
EXPECT = %s
out = []
def L(s):
    out.append(s); print(s)
for n in sorted(FILES):
    t = "\n".join(FILES[n]); got = hashlib.sha256(t.encode()).hexdigest()
    L("A01 %%s %%s" %% (n, "OK" if got == EXPECT[n] else "MISMATCH"))
root = os.path.join(tempfile.mkdtemp(), "sc09-restore")
for n in FILES:
    p = os.path.join(root, n); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", newline="\n").write("\n".join(FILES[n]))
patch = json.load(open(os.path.join(root, "n8n", "ADDITIVE_PATCH.json")))
code = [x for x in patch["nodes"] if x["name"] == "Classify INBOX Route State"][0]["parameters"]["jsCode"]
core = code[:code.index('// Code node "Classify INBOX Route State"') - 1]
open(os.path.join(root, "n8n", "classify_core.js"), "w", newline="\n").write(core)
L("A01 classify_core.js extracted from the patched Classify node %%s" %% ("OK" if hashlib.sha256(core.encode()).hexdigest() == "86757fceceb55d8a754eaf109143524a7b6f46fab4a422a33904b5b99feba739" else "MISMATCH"))
nn = patch["nodes"]; names = [x["name"] for x in nn]
L("A02 patch adds %%d nodes %%s" %% (len(nn), "OK" if len(nn) == 6 else "FAIL"))
L("A02 http nodes GET only, no body %%s" %% ("OK" if all(x["parameters"]["method"] == "GET" and x["parameters"]["sendBody"] is False for x in nn if x["type"].endswith("httpRequest")) else "FAIL"))
L("A02 credential only lt9ruoIiqiwvA2Hf %%s" %% ("OK" if {c["id"] for x in nn for c in x.get("credentials", {}).values()} == {"lt9ruoIiqiwvA2Hf"} else "FAIL"))
L("A02 all nodes onError continueRegularOutput %%s" %% ("OK" if all(x.get("onError") == "continueRegularOutput" for x in nn) else "FAIL"))
L("A02 connections are one chain from Verify Live Navigator Cycle, nothing after Classify %%s" %% ("OK" if sorted(patch["connections"]) == sorted(["Verify Live Navigator Cycle"] + [x for x in names if x != "Classify INBOX Route State"]) else "FAIL"))
if EXPORT and os.path.exists(EXPORT):
    raw = open(EXPORT, "rb").read(); ex = json.loads(raw)
    L("A02 export sha256 %%s" %% ("OK" if hashlib.sha256(raw).hexdigest() == "3756e82204bb1b80a601350eb97339d7f75e8710a4a4a8a8d291998318293cae" else "MISMATCH"))
    L("A02 export nodes %%d, no added name collides, Verify has no outgoing edge %%s" %% (len(ex["nodes"]), "OK" if not set(names) & {x["name"] for x in ex["nodes"]} and "Verify Live Navigator Cycle" not in ex["connections"] and not set(patch["connections"]) - {"Verify Live Navigator Cycle"} & set(ex["connections"]) else "FAIL"))
else:
    L("A02 export comparison NOT_RUN (no EXPORT path set)")
sys.path.insert(0, root); sys.path.insert(0, os.path.join(root, "tests"))
suite = unittest.TestLoader().discover(os.path.join(root, "tests"), pattern="test_*.py", top_level_dir=os.path.join(root, "tests"))
def walk(s):
    for t in s:
        if isinstance(t, unittest.TestSuite): yield from walk(t)
        else: yield t
tests = sorted(walk(suite), key=lambda t: t.id())
bad = {}
for t in tests:
    r = unittest.TestResult(); t.run(r)
    L("UT %%s %%s" %% (t.id(), "PASS" if r.wasSuccessful() else "FAIL"))
L("UT total %%d" %% len(tests))
PY = sys.executable or "python3"; env = dict(os.environ); env.pop("PYTHONPATH", None)
def run(cmd, label, ok):
    try:
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=300, env=env)
        last = (p.stdout.strip().splitlines() or [""])[-1]
        L("%%s %%s rc=%%d %%s" %% (label, "PASS" if p.returncode == 0 and ok in last else "FAIL", p.returncode, last))
    except Exception as e:
        L("%%s NOT_RUN %%s" %% (label, type(e).__name__))
open(os.path.join(root, "patched.json"), "w").write(json.dumps({"nodes": patch["nodes"]}))
if shutil.which("node"):
    run(["node", "tests/parity.test.js"], "JS parity", "parity ok 5")
    run(["node", "tests/nodes_sim.test.js", "patched.json"], "JS node sim", "node sim ok")
    run([PY, "-I", "tests/run_mutants.py"], "MUT classifier", "mutants killed 10/10")
else:
    L("JS parity NOT_RUN no node"); L("JS node sim NOT_RUN no node"); L("MUT classifier NOT_RUN no node")
run([PY, "-I", "tests/run_promotion_mutants.py"], "MUT promotion", "promotion mutants killed 18/18")
L("NOT_INCLUDED sensor mutants (need the prestate export and build_patch), native n8n, native Worker, A10 to A12")
print("OUTPUT_SHA256", hashlib.sha256(("\n".join(out) + "\n").encode()).hexdigest())
'''
body = head + dump(files, 0) + "\n" + (tail % json.dumps(sums, indent=1, sort_keys=True))
open("/home/claude/exec/D009_SEQ6_EXEC.py.txt", "w", newline="\n").write(body)
print(len(body.encode()))
