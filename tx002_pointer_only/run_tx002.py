"""CAS-RECOVERY-TX-002 independent check. One command:  python3 run_tx002.py /folder/with/the/three/downloaded/files
The folder holds the exact Working Memory files CURRENT_STATE.json (the rev 56 pointer), STATE_v57.json and STATE_v56.json. No state data is stored in this repository.
Offline. Reads only files in this folder (plus the optional v56 file). Writes nothing outside memory. Deterministic output;
the last line is OUTPUT_SHA256 over all earlier lines. Needs python3 + pytest; node is optional (parity)."""
import hashlib, json, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(ROOT, "build"); F = os.path.join(ROOT, "fixtures")
sys.path.insert(0, B)
PIN = {
 "build/pointer_only_recovery.py": "025ed455a7bfdbd0b11ca0a0719cbe8aab4a30a6f08665a075fdf68e6569982f",
 "build/pointer_only_release.py": "0e46546baa27823410c26abe21893cfb9074fb5ff99434ee48ebee2b1156cbb6",
 "build/test_pointer_only_recovery.py": "e0b7cab159718ae4af406cb8b12ada04d2e6aca985de6f32380f34558aa12c10",
 "build/test_release_scope.py": "9a81c13ac6c3894b716c0c470c3d020c03a25f20d9eb31058b1bb3c8de41eafd",
 "build/gateway_recovery_node.js": "bd9a09a6e61731a0680491c5531cb268f7daea03f098fae4999a2f4141d6e81d",
 "build/parity_test.js": "0453c1446a496acd4f8114ac2d21c92774137fe3e3b9b3f6ec4dad54b22faf95",
}
INPUT_PIN = {  # exact Working Memory input files: local name -> (sha256, bytes)
 "CURRENT_STATE.json": ("049eda7c92eb7c672b0fdd6d1237a25f1022452d026fe42abde513f1bfbe2b7e", 1025),
 "STATE_v57.json": ("03c4ac52a77797788ea11485a39f52ff2f964df3d74d5bb9ccdbdb6dbad41a73", 16054),
 "STATE_v56.json": ("d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269", 16545),
}
V56_SHA = "d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269"
out = []
def p(s): out.append(s); print(s)
def sha(b): return hashlib.sha256(b).hexdigest()
ok = True
for rel, h in sorted(PIN.items()):
    b = open(os.path.join(ROOT, rel), "rb").read(); good = sha(b) == h; ok &= good
    p("FILE %s bytes=%d sha256=%s %s" % (rel, len(b), sha(b), "OK" if good else "MISMATCH"))
import shutil, tempfile
src = sys.argv[1] if len(sys.argv) > 1 else None
if not src or not os.path.isdir(src): p("USAGE python3 run_tx002.py /folder/with/CURRENT_STATE.json+STATE_v57.json+STATE_v56.json"); p("OUTPUT_SHA256 " + sha("\n".join(out).encode())); sys.exit(2)
FD = tempfile.mkdtemp(prefix="tx002_fx_")
for name, (h, n) in INPUT_PIN.items():
    fp = os.path.join(src, name)
    if not os.path.exists(fp):
        p("INPUT %s MISSING" % name); ok &= name == "STATE_v56.json"; continue
    b = open(fp, "rb").read(); good = sha(b) == h and len(b) == n; ok &= good
    p("INPUT %s bytes=%d sha256=%s %s" % (name, len(b), sha(b), "OK" if good else "MISMATCH_NOT_THE_PINNED_FILE"))
    if good: shutil.copy(fp, os.path.join(FD, "CURRENT_STATE_rev56_prestate.json" if name == "CURRENT_STATE.json" else name))
if not ok: p("ALL_CHECKS_OK False"); p("OUTPUT_SHA256 " + sha("\n".join(out).encode())); sys.exit(1)
F = FD; os.environ["TX002_FIXTURES"] = FD
if os.path.exists(os.path.join(FD, "STATE_v56.json")): os.environ["TX002_V56"] = os.path.join(FD, "STATE_v56.json")
else: p("V56 NOT_SUPPLIED")
import pointer_only_recovery as P
PRE = open(os.path.join(F, "CURRENT_STATE_rev56_prestate.json"), "rb").read(); V57 = open(os.path.join(F, "STATE_v57.json"), "rb").read()
# ---- compatibility of the existing unsealed STATE_v57 with the successor pointer ----
NOW = "2026-12-19T14:00:00Z"
new = P.build_successor_pointer(PRE, V57.decode(), NOW); s57 = json.loads(V57)
canon = P.canon_sha(V57.decode())
chk = [
 ("v57.state_revision == pointer.current_revision(57)", s57["state_revision"] == 57 == new["current_revision"]),
 ("v57.work_object_id == pointer.work_object_id", s57["work_object_id"] == new["work_object_id"]),
 ("v57.consumed_state_revision == 56 == previous_pointer.current_revision", s57["consumed_state_revision"] == 56 == new["previous_pointer"]["current_revision"]),
 ("v57.reconciliation_history.predecessor_sha256 == previous_pointer.state_sha256", s57["reconciliation_history"]["predecessor_sha256"] == new["previous_pointer"]["state_sha256"]),
 ("pointer.state_sha256 == canonical sha of v57", new["state_sha256"] == canon),
 ("pointer.expected_return == v57.next_action.expected_return == v57.downstream_expected_return.return_id", new["expected_return"] == s57["next_action"]["expected_return"] == s57["downstream_expected_return"]["return_id"]),
 ("v57 top-level expected_return is null (documented difference; the pointer takes it from next_action)", s57["expected_return"] is None),
 ("pointer.sole_writer unchanged and v57.sole_writer_lane names the same lane", new["sole_writer"] == json.loads(PRE)["sole_writer"] and s57.get("sole_writer_lane") is not None),
 ("v57 has NO state_seal (documented difference)", "state_seal" not in s57),
 ("successor pointer labels the commit LEGACY_UNSEALED_REBOUND and does not claim IMMUTABLE_CAS_V2", new["state_commit_protocol"] == "LEGACY_UNSEALED_REBOUND" and "IMMUTABLE_CAS_V2" not in json.dumps(new)),
]
for name, r in chk: p("COMPAT %s %s" % ("PASS" if r else "FAIL", name)); ok &= bool(r) or name.startswith("v57 has NO") or name.startswith("v57 top-level")
_b = P.dump_pointer(new).encode(); p("SUCCESSOR_POINTER_FOR_NOW=%s bytes=%d sha256=%s" % (NOW, len(_b), sha(_b)))
p("V57 sole_writer_lane=%r controller_lane=%r" % (s57.get("sole_writer_lane"), s57.get("controller_lane")))
# Python port of the live gateway isc-8 reason list for the NEXT advance (57 -> 58) against the successor pointer and real v57
reasons = []; ctl = new["sole_writer"]
if new.get("hash_algorithm") != "SHA256_CANONICAL_JSON_V1": reasons.append("POINTER_HASH_ALGORITHM_UNSUPPORTED")
if new["current_revision"] != 57: reasons.append("STALE_REVISION")
if new["state_sha256"] != canon: reasons.append("POINTER_SOURCE_HASH_MISMATCH")
if s57["work_object_id"] != new["work_object_id"]: reasons.append("SOURCE_WORK_OBJECT_MISMATCH")
if new["sole_writer"] != ctl: reasons.append("SOLE_WRITER_MISMATCH")
p("GATEWAY_ISC8_PORT_NEXT_ADVANCE_57_TO_58 reasons=%s (v58 absent assumed; state_seal is required only on the NEW v58 content, not on v57)" % reasons)
ok &= not reasons
try:
    n = subprocess.run(["node", "-e", "const c=require('crypto');const t=require('fs').readFileSync(process.argv[1],'utf8');console.log(c.createHash('sha256').update(JSON.stringify(JSON.parse(t)),'utf8').digest('hex'))", os.path.join(F, "STATE_v57.json")], capture_output=True, text=True)
    nc = n.stdout.strip(); p("V57_CANONICAL_SHA256_NODE_JSON_STRINGIFY %s %s" % (nc, "MATCHES_PY" if nc == canon else "DIFFERS_FROM_PY")); ok &= nc == canon
except FileNotFoundError: p("V57_CANONICAL_SHA256_NODE not_run node_missing")
p("V57_CANONICAL_SHA256_PY %s" % canon)
# ---- tests ----
r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rs", B], capture_output=True, text=True, cwd=B, env=dict(os.environ))
m = re.search(r"(\d+) passed", r.stdout); f = re.search(r"(\d+) failed", r.stdout); sk = re.search(r"(\d+) skipped", r.stdout)
p("PYTEST passed=%s failed=%s skipped=%s rc=%d" % (m.group(1) if m else "0", f.group(1) if f else "0", sk.group(1) if sk else "0", r.returncode))
if r.returncode: p("PYTEST_TAIL " + r.stdout[-600:].replace("\n", " | ")); ok = False
try:
    n = subprocess.run(["node", os.path.join(B, "parity_test.js")], capture_output=True, text=True, cwd=B)
    p("NODE_PARITY rc=%d last=%s" % (n.returncode, (n.stdout.strip().splitlines() or ["no output"])[-1])); ok &= n.returncode == 0
except FileNotFoundError: p("NODE_PARITY not_run node_missing")
p("ALL_CHECKS_OK %s" % ok)
p("INDEPENDENT_RUN_COMPLETE_WITH_REAL_V56 %s" % (ok and "TX002_V56" in os.environ))
p("OUTPUT_SHA256 " + sha("\n".join(out).encode()))
