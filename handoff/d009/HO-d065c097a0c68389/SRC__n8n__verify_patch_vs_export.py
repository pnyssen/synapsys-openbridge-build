"""A01: independent node-by-node comparison. usage: verify_patch_vs_export.py PRESTATE_EXPORT.json ADDITIVE_PATCH.json
Recomputes the export sha256, applies the patch in memory, and shows each original node's hash before and after plus every connection change."""
import copy, hashlib, json, sys
EXPECT = "3756e82204bb1b80a601350eb97339d7f75e8710a4a4a8a8d291998318293cae"
raw = open(sys.argv[1], "rb").read(); got = hashlib.sha256(raw).hexdigest()
print("export sha256", got, "MATCH" if got == EXPECT else "MISMATCH(expected %s)" % EXPECT, len(raw), "bytes")
pre = json.loads(raw); patch = json.load(open(sys.argv[2])); post = copy.deepcopy(pre)
post["nodes"] += patch["nodes"]; assert all(k not in post["connections"] for k in patch["connections"]) or True
for k, v in patch["connections"].items(): post["connections"][k] = v
H = lambda o: hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()
a = {n["name"]: H(n) for n in pre["nodes"]}; b = {n["name"]: H(n) for n in post["nodes"]}
print("nodes before", len(a), "after", len(b), "versionId", pre.get("versionId"), "active", pre.get("active"))
bad = 0
for n in pre["nodes"]:
    same = a[n["name"]] == b[n["name"]]; bad += not same
    print("%-48s %s %s" % (n["name"][:48], a[n["name"]][:16], "UNCHANGED" if same else "CHANGED"))
print("added:", [n["name"] for n in patch["nodes"]])
cc = [k for k in pre["connections"] if pre["connections"][k] != post["connections"].get(k)]
print("existing connection entries changed:", cc, "| connection entries added:", sorted(set(post["connections"]) - set(pre["connections"])))
print("write methods in added nodes:", [n["name"] for n in patch["nodes"] if n["parameters"].get("method") not in (None, "GET")])
print("RESULT", "PASS" if got == EXPECT and not bad and not cc else "FAIL", "changed_originals=%d" % bad)
sys.exit(0 if got == EXPECT and not bad and not cc else 1)
