#!/usr/bin/env python3 -I
"""Fresh-clone verification of the seat kit. Proves, from an anonymous clone and anonymous HTTPS fetches only:
 (1) every pinned commit resolves; (2) every URL in each message resolves and matches its stated bytes and sha256;
 (3) each packet header hash equals the real file hash at the pin; (4) the copy-paste command block of each message
 runs in an empty directory and prints the expected results; (5) the D009 paste parts reassemble and pass the tests.
usage: verify_kit.py [kitdir]   Exit 0 only if every check passes. Network required."""
import hashlib, json, os, re, subprocess, sys, tempfile, urllib.request

KIT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
E = json.load(open(os.path.join(KIT, "expected_returns.json")))["transfers"]
REPO = "https://github.com/pnyssen/synapsys-openbridge-build.git"
fails = []; n = 0
def ok(name, cond, detail=""):
    global n; n += 1
    print("%-4s %s %s" % ("ok" if cond else "FAIL", name, detail))
    if not cond: fails.append(name)
sha = lambda b: hashlib.sha256(b).hexdigest()

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kit-verify"})
    return urllib.request.urlopen(req, timeout=60).read()

work = tempfile.mkdtemp(prefix="kitverify_")
r = subprocess.run(["git", "clone", "--quiet", REPO, work + "/clone"], capture_output=True, text=True)
ok("fresh_clone", r.returncode == 0, r.stderr.strip()[:200])
def gshow(c, p): return subprocess.check_output(["git", "-C", work + "/clone", "show", "%s:%s" % (c, p)])

for t, e in E.items():
    msg = open(os.path.join(KIT, {"T1": "MSG_T1_D007_BUNDLE.txt", "T2": "MSG_T2_D007_TASK277_V3.txt", "T3": "MSG_T3_D009_KIT.txt"}[t]), encoding="utf-8").read()
    c = e["commit"]
    ok("%s pin resolves in clone" % t, subprocess.run(["git", "-C", work + "/clone", "cat-file", "-e", c + "^{commit}"]).returncode == 0, c[:12])
    ok("%s message first line is the packet header" % t, msg.split("\n", 1)[0] == e["packet_line"])
    m = re.search(r"packet: (\S+) sha256 ([0-9a-f]{64})", e["packet_line"])
    ok("%s packet hash equals real file at pin" % t, sha(gshow(c, m.group(1))) == m.group(2), m.group(1))
    pairs = re.findall(r"^- (\S+)\n  bytes (\d+)  sha256 ([0-9a-f]{64})\n  (https://\S+)$", msg, re.M)
    ok("%s lists files" % t, len(pairs) >= 5, "%d entries" % len(pairs))
    for path, size, h, url in pairs:
        try: b = fetch(url)
        except Exception as x: ok("%s URL %s" % (t, path), False, str(x)[:100]); continue
        ok("%s URL %s" % (t, path), len(b) == int(size) and sha(b) == h and sha(gshow(c, path)) == h, "%s bytes" % size)
    blk = re.search(r"opy-paste\)?:\n(.*?)\n\n", msg, re.S).group(1)
    d = tempfile.mkdtemp(prefix="run%s_" % t)
    p = subprocess.run(["bash", "-c", blk], cwd=d, capture_output=True, text=True, timeout=900)
    out = p.stdout + p.stderr
    ok("%s block: PIN_OK" % t, "PIN_OK" in out)
    ok("%s block: no FAILED line" % t, "FAILED" not in out and "No such file" not in out and "Traceback" not in out, out[-300:] if "FAILED" in out or "Traceback" in out else "")
    ok("%s block: exit 0" % t, p.returncode == 0, "rc=%d" % p.returncode)
    for want in re.findall(r"must print ([0-9a-f]{64})", blk): ok("%s block prints %s" % (t, want[:12]), want in out)
    for want in ("Ran 20 tests", "OK", "parity ok 5", "mutants killed 7/7", "node sim ok"):
        if t in ("T1", "T3") and want in re.sub(r".*# ", "", blk) or (t in ("T1", "T3") and want in ("OK", "parity ok 5", "mutants killed 7/7", "node sim ok")):
            ok("%s block output has %r" % (t, want), want in out)
    if t == "T3":
        ok("T3 promotion mutants 14/14", "promotion mutants killed 14/14" in out)
        ok("T3 verify_patch PASS", "RESULT PASS changed_originals=0" in out)
    if t == "T2": ok("T2 SYNTAX_OK", "SYNTAX_OK" in out)

# (5) paste parts
parts = sorted(f for f in os.listdir(KIT) if f.startswith("PASTE_T3_PART_"))
ex = subprocess.run([sys.executable, "-I", os.path.join(KIT, "extract.py"), work + "/kit"] + [os.path.join(KIT, f) for f in parts], capture_output=True, text=True)
ok("T3 paste parts extract and verify", ex.returncode == 0 and "RESULT PASS" in ex.stdout, ex.stdout.strip().splitlines()[-1])
msg3 = open(os.path.join(KIT, "MSG_T3_D009_KIT.txt")).read()
ok("T3 message embeds the same extractor", open(os.path.join(KIT, "extract.py")).read().rstrip("\n") in msg3)
for name, cmd in (("unittest", [sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests"]), ("run_mutants", [sys.executable, "-I", "tests/run_mutants.py"]),
                  ("run_promotion_mutants", [sys.executable, "-I", "tests/run_promotion_mutants.py"]), ("parity", ["node", "tests/parity.test.js"])):
    q = subprocess.run(cmd, cwd=work + "/kit/sc09-restore", capture_output=True, text=True)
    ok("T3 paste-reassembled %s" % name, q.returncode == 0, (q.stdout + q.stderr).strip().splitlines()[-1])
sheet = open(os.path.join(KIT, "TRANSFER_SHEET.md")).read()
for url, h in re.findall(r"Fetch (https://\S+) , confirm its sha256 is ([0-9a-f]{64})", sheet):
    try: b = fetch(url); ok("sheet block A URL %s" % url.rsplit("/", 1)[1], sha(b) == h and sha(open(os.path.join(KIT, url.rsplit("/", 1)[1]), "rb").read()) == h)
    except Exception as x: ok("sheet block A URL %s" % url.rsplit("/", 1)[1], False, str(x)[:100])
print("CHECKS %d FAILS %d RESULT %s" % (n, len(fails), "PASS" if not fails else "FAIL"))
sys.exit(1 if fails else 0)
