import json, hashlib, os, re, zlib
SRC = open("/home/claude/exec/D009_SEQ6_EXEC.py.txt").read()
OUT = "/home/claude/exec/parts/"; os.makedirs(OUT, exist_ok=True)
# recover FILES and EXPECT from the verified single-file version
m = re.search(r"FILES = (\{.*?\n\})\n", SRC, re.S); FILES = json.loads(m.group(1))
m2 = re.search(r"\nEXPECT = (\{.*?\n\})\n", SRC, re.S); EXPECT = json.loads(m2.group(1))
tailsrc = SRC[SRC.index("\nEXPECT = "):]          # EXPECT + runner, identical to single file
sha = lambda t: hashlib.sha256(t.encode()).hexdigest()
BUDGET = 7400
def ser(piece): return json.dumps(piece)
# 1) split files into pieces
pieces = []   # [name, idx, more, sha, lines]
for n in sorted(FILES):
    lines = FILES[n]; cur = []; idx = 0; i = 0
    def flush(more):
        global idx, cur
        t = "\n".join(cur) + ("\n" if more else "")
        pieces.append([n, idx, int(more), sha(t), cur, [zlib.crc32(x.encode()) for x in cur]]); idx += 1; cur = []
    for ln in lines:
        cur.append(ln)
        if len(ser([n, idx, True, "x" * 64, cur, [0]*len(cur)])) > BUDGET and len(cur) > 1:
            last = cur.pop(); flush(True); cur = [last]
    flush(False)
# 2) pack pieces into parts
parts = []; cur = []; size = 0
for p in pieces:
    s = len(ser(p)) + 4
    if cur and size + s > BUDGET: parts.append(cur); cur = []; size = 0
    cur.append(p); size += s
parts.append(cur)
WRITER = '''import hashlib, json, os, zlib
D = "d009x"; os.makedirs(D, exist_ok=True)
PIECES = %s
bad = 0
for n, i, more, h, L, C in PIECES:
    t = "\\n".join(L) + ("\\n" if more else "")
    ok = hashlib.sha256(t.encode()).hexdigest() == h
    if ok: open(os.path.join(D, n.replace("/", "__") + ".p%%d" %% i), "w", newline="\\n").write(t)
    else:
        bad += 1; print("  differing line numbers in this piece:", [j for j, (x, c) in enumerate(zip(L, C)) if zlib.crc32(x.encode()) != c][:10] or "none (count or ending differs)")
    print("PART %s", n, i, "OK" if ok else "BAD")
print("PART %s", "OK" if not bad else "BAD %%d piece(s): rerun this part" %% bad)
'''
def dumps_pieces(ps):
    return "[\n" + ",\n".join(" " + json.dumps(p) for p in ps) + "\n]"
files_out = {}
for k, ps in enumerate(parts, 1):
    code = WRITER % (dumps_pieces(ps), "%02d" % k, "%02d" % k)
    # careful: the two %s after PIECES are the part label; fix format below
    files_out["D009_SEQ6_PART_%02d.py.txt" % k] = "# D009 SEQ6 PART %02d of %02d. Paste whole text into your Python tool and run. Writes pieces into ./d009x and checks each sha256.\n" % (k, len(parts)) + code
# 0) probe
probe_text = "\n".join("probe line %03d: " % i + ("0123456789abcdef" * 3) for i in range(90)) + "\n"
probe = '''# D009 SEQ6 PART 00 PROBE. Tests whether your Python tool accepts a multi-KB paste, keeps files between runs, and has node. Paste whole text and run.
import hashlib, os, shutil, subprocess, sys
print("PROBE python", sys.version.split()[0])
# the next 90 lines are part of this pasted program text. They are normalised (CRLF to LF, trailing spaces and surrounding blank lines removed) before hashing.
TXT = """
%s"""
N = "\\n".join(l.rstrip() for l in TXT.replace("\\r\\n", "\\n").strip().split("\\n")) + "\\n"
H = hashlib.sha256(N.encode()).hexdigest()
print("PROBE normalised_bytes", len(N.encode()), "(expected 5850) sha256", H, "OK" if H == "%s" else "MISMATCH")
if H != "%s":
    bad = [i for i, l in enumerate(N.split("\\n")[:90]) if l != "probe line %%03d: " %% i + "0123456789abcdef" * 3]
    print("PROBE differing line numbers:", bad[:10], "of", len(N.split("\\n")) - 1, "lines")
os.makedirs("d009x", exist_ok=True); open("d009x/probe.txt", "w").write("persist-ok")
print("PROBE disk_write", "OK" if open("d009x/probe.txt").read() == "persist-ok" else "FAIL", "cwd_writable")
print("PROBE node", shutil.which("node") or "NONE")
try: print("PROBE subprocess", subprocess.run([sys.executable or "python3", "-c", "print(42)"], capture_output=True, text=True, timeout=30).stdout.strip())
except Exception as e: print("PROBE subprocess FAIL", type(e).__name__)
print("PART 00 DONE (every PROBE line should say OK or a value; if MISMATCH, report the printed line numbers)")
''' % (probe_text, sha(probe_text), sha(probe_text))
files_out["D009_SEQ6_PART_00_PROBE.py.txt"] = probe
# final
asm = '''# D009 SEQ6 FINAL PART: assembles the pieces written by PART 01..%02d from ./d009x, then runs the whole regression. Run in the SAME working directory as the parts.
import hashlib, json, os, shutil, subprocess, sys, tempfile, unittest
EXPORT = None
NPIECES = %s
FILES = {}
for n, c in NPIECES.items():
    t = "".join(open(os.path.join("d009x", n.replace("/", "__") + ".p%%d" %% i)).read() for i in range(c))
    FILES[n] = t.split("\\n")
''' % (len(parts), json.dumps({n: sum(1 for p in pieces if p[0] == n) for n in sorted(FILES)}, indent=0).replace("\n", ""))
final = asm + tailsrc
files_out["D009_SEQ6_PART_FINAL.py.txt"] = final
for n, t in files_out.items(): open(OUT + n, "w", newline="\n").write(t)
for n in sorted(files_out): print(n, len(files_out[n].encode()), sha(files_out[n]))
