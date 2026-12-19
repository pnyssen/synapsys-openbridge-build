#!/usr/bin/env python3
"""Generic ASCII text-kit packer for seats that can only paste text.
usage: pack_kit.py OUTDIR NAME FILE [FILE...]   (text files only, UTF-8; non-ASCII is JSON-escaped)
Writes OUTDIR/<NAME>_PART_01..NN.py.txt and <NAME>_PART_FINAL.py.txt.
Each part is ASCII, checks every piece by sha256, reports differing line numbers by crc32, is rerun-safe,
and survives CRLF or trailing spaces. FINAL rebuilds the files into ./<NAME>_out/ and prints sha256 + bytes of each."""
import sys, os, json, hashlib, zlib
out, name, files = sys.argv[1], sys.argv[2], sys.argv[3:]
os.makedirs(out, exist_ok=True)
sha = lambda t: hashlib.sha256(t.encode()).hexdigest()
BUDGET = 7400
pieces = []; counts = {}; shas = {}
for f in files:
    raw = open(f, newline="").read(); assert "\r" not in raw, f + ": CR in source"
    key = os.path.basename(f); shas[key] = [hashlib.sha256(raw.encode()).hexdigest(), len(raw.encode())]
    lines = raw.split("\n"); cur = []; idx = 0
    def flush(more):
        global cur, idx
        t = "\n".join(cur) + ("\n" if more else "")
        pieces.append([key, idx, int(more), sha(t), cur, [zlib.crc32(x.encode()) for x in cur]]); idx += 1; cur = []
    for ln in lines:
        cur.append(ln)
        if len(json.dumps([key, idx, 1, "x"*64, cur, [0]*len(cur)])) > BUDGET and len(cur) > 1:
            last = cur.pop(); flush(1); cur = [last]
    flush(0); counts[key] = idx
parts = []; cur = []; size = 0
for p in pieces:
    s = len(json.dumps(p)) + 4
    if cur and size + s > BUDGET: parts.append(cur); cur = []; size = 0
    cur.append(p); size += s
parts.append(cur)
W = '''import hashlib, json, os, zlib
D = "%s_pieces"; os.makedirs(D, exist_ok=True)
PIECES = %s
bad = 0
for n, i, more, h, L, C in PIECES:
    t = "\\n".join(L) + ("\\n" if more else "")
    ok = hashlib.sha256(t.encode()).hexdigest() == h
    if ok: open(os.path.join(D, n + ".p%%d" %% i), "w", newline="\\n").write(t)
    else:
        bad += 1; print("  differing line numbers:", [j for j, (x, c) in enumerate(zip(L, C)) if zlib.crc32(x.encode()) != c][:10] or "none (count or ending differs)")
    print("PART %s", n, i, "OK" if ok else "BAD")
print("PART %s", "OK" if not bad else "BAD %%d piece(s): rerun this part" %% bad)
'''
for k, ps in enumerate(parts, 1):
    body = "[\n" + ",\n".join(" " + json.dumps(p) for p in ps) + "\n]"
    code = W % (name, body, "%02d" % k, "%02d" % k)
    open(os.path.join(out, "%s_PART_%02d.py.txt" % (name, k)), "w", newline="\n").write("# %s PART %02d of %02d. Paste whole text, run in the same directory as the other parts.\n" % (name, k, len(parts)) + code)
F = '''# %s FINAL: rebuild the files from ./%s_pieces and check each sha256.
import hashlib, os
COUNTS = %s
EXPECT = %s
D = "%s_pieces"; O = "%s_out"; os.makedirs(O, exist_ok=True); bad = 0
for n, c in COUNTS.items():
    t = "".join(open(os.path.join(D, n + ".p%%d" %% i)).read() for i in range(c))
    b = t.encode(); h = hashlib.sha256(b).hexdigest(); ok = (h == EXPECT[n][0] and len(b) == EXPECT[n][1])
    if ok: open(os.path.join(O, n), "wb").write(b)
    else: bad += 1
    print("FILE", n, len(b), h, "OK" if ok else "MISMATCH")
print("KIT %s", "ALL_FILES_OK" if not bad else "BAD %%d" %% bad)
''' % (name, name, json.dumps(counts), json.dumps(shas), name, name, name)
open(os.path.join(out, "%s_PART_FINAL.py.txt" % name), "w", newline="\n").write(F)
print(len(parts), "parts + FINAL", shas)
