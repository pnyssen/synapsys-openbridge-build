#!/usr/bin/env python3 -I
"""Offline readback tests for the Claude-side governance candidate.
These are TEXT tests. They are not native-activation or behavioural evidence."""
import json, re, subprocess, pathlib, sys, hashlib, tempfile, shutil
H = pathlib.Path(__file__).resolve().parent
norm = lambda s: re.sub(r"\s+", " ", s)
def load(): 
    return {"v43": (H/"PROJECT_INSTRUCTIONS_v4.3_RC01_CANDIDATE.txt").read_text(),
            "claude": (H/"CLAUDE.md.candidate").read_text()}
def paras(t): return [p for p in t.split("\n\n") if p.strip()]
def key(p): return p.split(".")[0].split(" ")[0]
results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail)); print(("PASS " if ok else "FAIL ")+name+(" - "+detail if detail else ""))

def run_all(files, label=""):
    base = (H/"baseline/PROJECT_INSTRUCTIONS_v4.2_RC01_as_loaded.txt").read_text()
    v43, cl = files["v43"], files["claude"]
    # 1 rights and untouched paragraphs identical (semantic diff for the unchanged-rights claim)
    bp = {key(p): p for p in paras(base)}; np_ = {key(p): p for p in paras(v43)}
    same = [k for k in ("ARCHITECTURE","KINEMATICS","RIGHTS","LOAD","CLAUDE") if bp.get(k) == np_.get(k)]
    check(label+"untouched paragraphs byte-identical incl. RIGHTS", len(same)==5, str(same))
    changed = sorted(k for k in bp if bp[k] != np_.get(k))
    check(label+"only expected paragraphs changed", set(changed) <= {"SynapSys","BOOT","GOAL/KDA","FLOW/SERVICES","PROOF/LEARNING","REPLY","STANDING:"}, str(changed))
    # 2 obligations
    obs = json.load(open(H/"obligations.json")); miss=[]
    for o in obs:
        if o["disposition"]=="RETAIN" or (o["disposition"]=="AUTHORISED-RETIRE" and o["check_file"]) or (o["disposition"] in ("UNRESOLVED","VERIFIED-DELEGATE") and o["check_file"]):
            if norm(o["check_phrase"]) not in norm(files[o["check_file"]]): miss.append(o["id"])
    check(label+"every checkable obligation phrase present", not miss, str(miss))
    # 3 decision tags
    tags = ["COMPLETE","CONTINUE_NOW","AWAIT_VERIFIED_TRIGGER","BOUNDARY_OWNER_ACTION","USER_DECISION_REQUIRED","USER_STOP"]
    check(label+"six decision tags and tap card rule kept", all(t in v43 for t in tags) and "tap decision card" in v43)
    # 4 CLAUDE candidate constraints
    check(label+"shared reference marker present", "SHARED_REFERENCE:" in cl)
    check(label+"no hash pins in operative entrypoint", not re.search(r"\b[0-9a-f]{64}\b", cl))
    check(label+"cloud-only (no local-machine paths or desktop dependencies)", not re.search(r"/Users/|~/|Desktop|iCloud|Applications/|C:\\\\", cl))
    gone = ["read in full at the start of every session","Re-fetch the canonical source fresh","briefly misstated","8/8, 9/9, 15/15","every time, before making the claim"]
    check(label+"retired phrases absent", not [g for g in gone if g in cl], str([g for g in gone if g in cl]))
    prot = ["merge its own PRs","force-push","secrets","access controls","x_rollback_plan","never merge","Never, no CR overrides"]
    check(label+"protected-effect refusals retained", all(p in cl for p in prot), str([p for p in prot if p not in cl]))
    check(label+"entrypoint size reduced vs 22628-byte baseline", len(cl) < 0.5*22628, f"{len(cl)} bytes")

files = load()
run_all(files)
# hook
hook = (H/"session-start.sh.candidate").read_text()
check("hook parses (bash -n)", subprocess.run(["bash","-n",str(H/"session-start.sh.candidate")]).returncode==0)
check("hook short and offline", len(hook.splitlines())<=15 and not re.search(r"curl|wget|git |/Users|~/", hook))
# edits reproducible
r = subprocess.run([sys.executable,"-I",str(H/"apply_edits.py")],capture_output=True,text=True)
check("edits reapply exactly once each", r.returncode==0, r.stdout.strip() or r.stderr.strip())
# mutation test: the suite must catch removal of a protection
mut = dict(files); mut["claude"] = files["claude"].replace("### Never, no CR overrides these","### Misc").replace("force-push","push")
before = len(results); import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf): run_all(mut, "MUT:")
caught = any((not ok) for n,ok,_ in results[before:])
results[before:] = []
check("mutation (protection removed) is detected", caught)
fails = [n for n,ok,_ in results if not ok]
print(f"\n{len(results)-len(fails)}/{len(results)} passed"); sys.exit(1 if fails else 0)
