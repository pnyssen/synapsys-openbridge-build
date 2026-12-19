"""Verifies retest_package/MANIFEST.json: every listed file exists with the exact bytes and SHA-256. Independent of the candidate modules."""
import hashlib, json, os, sys
root = sys.argv[1]; m = json.load(open(os.path.join(root, "retest_package", "MANIFEST.json"))); bad = 0
for f in m["files"]:
    p = os.path.join(root, f["path"])
    if not os.path.isfile(p): print("MISSING", f["path"]); bad += 1; continue
    b = open(p, "rb").read()
    if len(b) != f["bytes"] or hashlib.sha256(b).hexdigest() != f["sha256"]: print("MISMATCH", f["path"]); bad += 1
print("MANIFEST_FILES", len(m["files"]), "BAD", bad); sys.exit(1 if bad else 0)
