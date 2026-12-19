# D009 kit assembler. stdlib only. Usage: python3 -I kit_assemble.py <dir with KIT_PART_1.txt..N.txt> <expected_bundle_sha256>
import base64, hashlib, json, os, subprocess, sys, zlib
d, want = sys.argv[1], sys.argv[2]
data, bad, n = [], [], 0
while os.path.exists(os.path.join(d, "KIT_PART_%d.txt" % (n + 1))):
    n += 1
    lines = [l.strip() for l in open(os.path.join(d, "KIT_PART_%d.txt" % n), encoding="ascii", errors="replace")]
    body, psha = [], None
    for l in lines:
        if l.startswith("#PART "): psha = l.split()[-1]; continue
        if not l: continue
        try: tag, crc, chunk = l.split(" ")
        except ValueError: bad.append((n, l[:12], "format")); continue
        if "%08x" % (zlib.crc32(chunk.encode()) & 0xffffffff) != crc: bad.append((n, tag, "crc")); continue
        body.append((tag, chunk))
    if psha != hashlib.sha256("".join(c for _, c in body).encode()).hexdigest(): bad.append((n, "PART", "part sha256"))
    data += [c for _, c in body]
print("parts", n, "bad", bad)
if bad or not n: sys.exit("FIX the listed parts/lines (re-read with sp_read_bytes, copy exactly) and rerun")
raw = base64.b64decode("".join(data))
if hashlib.sha256(raw).hexdigest() != want: sys.exit("bundle sha256 mismatch")
files = json.loads(zlib.decompress(raw))
out = os.path.join(d, "kit_run"); os.makedirs(out, exist_ok=True)
for name, v in files["files"].items():
    b = base64.b64decode(v["b64"])
    if hashlib.sha256(b).hexdigest() != v["sha256"] or len(b) != v["bytes"]: sys.exit("file mismatch " + name)
    open(os.path.join(out, name), "wb").write(b); print("ok", name, len(b), v["sha256"])
sys.exit(subprocess.call([sys.executable, "-I", os.path.join(out, "nine_case_runner.py")]))
