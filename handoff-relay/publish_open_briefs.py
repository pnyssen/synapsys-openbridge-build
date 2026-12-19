"""Publish the open owner briefs (D002, D007, D009, PowerWells) as per-owner pinned handoff folders. usage: publish_open_briefs.py TREE_ROOT PW_DIR
PW_DIR = dir holding the PowerWells pin files (already verified against their SHA256SUMS by the caller). Large D009 files are pinned by reference
(repo, branch, commit, path, bytes, sha256 recomputed by the caller via git show) rather than duplicated."""
import json, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import handoff_relay as H
root, pw = sys.argv[1], sys.argv[2]
RP = "05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/"
rd = lambda p: open(p, "rb").read()
PW = lambda n: rd(os.path.join(pw, n))
brief = lambda o: open(os.path.join(here, "briefs_src", o + "_BRIEF.md")).read()
REPO = "pnyssen/synapsys-openbridge-build"
def gitsha(ref, path):
    b = subprocess.run(["git", "-C", root, "show", f"{ref}:{path}"], capture_output=True, check=True).stdout
    return len(b), H.sha(b)
pins = []
for label, ref, branch, commit, path, want in [
    ("A d009_standalone_acceptance", "origin/n4", "claude/project-thread-n4z9mk", "00734f9553e320202d942adc334032c61f06d681", "d009-handoff-20261219/d009_standalone_acceptance_20261217.tgz", "fec172cf385b9bf15c4ba84ec6415323b3985b096e6eae41a6c7f86f501f9e96"),
    ("B d009_package", "origin/z55", "claude/project-thread-55zkgr", "4ecb4494e94d440f06a12761cfebe1bce8abdf15", "d009-handoff/d009_package_20261216_v2.tgz", "46629d98f10e20da2a4913ff884f1cab5e3f86045e28948a6df2cd22c524687d"),
    ("C synapsys_v20_cumulative", "origin/n4", "claude/project-thread-n4z9mk", "00734f9553e320202d942adc334032c61f06d681", "d009-handoff-20261219/synapsys_v20_cumulative_20261217.zip", "ae2ad30f59dc94922ec809a4f00617c5f852a5f3f9d576ecb1c1b2c6146b8411")]:
    n, s = gitsha(commit, path); assert s == want, (label, s)   # commit-pinned re-hash must equal the filed hash
    pins.append({"label": label, "repo": REPO, "branch": branch, "commit": commit, "path": path, "bytes": n, "sha256": s, "rehashed_by_publisher": True})
pinned = (json.dumps({"note": "Large files pinned by commit; fetch with gh api repos/<repo>/contents/<path>?ref=<commit> and check sha256 before use.", "pins": pins}, indent=1) + "\n").encode()
SPEC = {
 "d002": (dict(((n, PW(n)) for n in ["owner_routed_asks_and_navigator_disposition_20261219.md", "powerwells_readiness_baseline_and_d007_release_list_20261219.md", "avalira_step_3_3_steward_inputs_record_20261218.md"])),
          RP + "RETURN_D002_D004_CORRECTIVE_RULINGS_20261219_v1.md", ()),
 "d007": ({n: PW(n) for n in ["PW399_V20_OUTCOME_RELEASE_CANDIDATE_v0.2.json", "powerwells_readiness_baseline_and_d007_release_list_20261219.md"]},
          RP + "RETURN_D007_V20_NATIVE_QUALIFICATION_CORRECTIVE_20261219_v1.md",
          (RP + "RETURN_D007_D009_TRUSTED_STATE_IDENTITY_KEYS_WORK_OBJECTS_20261219_v1.md", RP + "RETURN_ODOO_STEWARD_STATE_REVISION_AND_WORK_OBJECTS_20261219_v1.md")),
 "d009": ({"PW399_V20_OUTCOME_RELEASE_CANDIDATE_v0.2.json": PW("PW399_V20_OUTCOME_RELEASE_CANDIDATE_v0.2.json"), "PINNED_REFERENCES.json": pinned,
           "brief_addendum_E_20261217.md": subprocess.run(["git", "-C", root, "show", "00734f9553e320202d942adc334032c61f06d681:d009-handoff-20261219/brief_addendum_E_20261217.md"], capture_output=True, check=True).stdout},
          "MESH_QUEUE/RETURNS/RETURN_D009_STANDALONE_V20_FFE_RETEST_20261219_V1.md",
          ("MESH_QUEUE/RETURNS/RETURN_D009_STANDALONE_V20_FFE_ACCEPTANCE_20261217_v1.md",
           "05_AI_RETURNS_HASHED/WO-NAVIGATOR-AUTONOMOUS-GOAL-PORTFOLIO-CONTROL-001/RETURNS/RETURN_D009_INTEGRATED_RELEASE_ASSURANCE_20261214_v2_SUPPLEMENT05.md")),
 "powerwells": ({"powerwells_readiness_baseline_and_d007_release_list_20261219.md": PW("powerwells_readiness_baseline_and_d007_release_list_20261219.md")},
          "05_AI_RETURNS_HASHED/RETURN_POWERWELLS_OWNER_INPUTS_PW399_20261219_v1.md", ()),   # name PROPOSED: the owner may declare another
}
gh = H.DirSink("github", root); ob = H.DirSink("outbox", "/tmp/relay_outbox"); out = {}
for o, (files, er, alt) in SPEC.items():
    r = H.publish(o, files, brief(o), er, [gh], H.RouteStats(), ob, alternates=alt, note="open owner brief 2026-12-19; candidate, non-authorising")
    L = H.resolve_latest(o, [gh]); out[o] = {k: r[k] for k in ("status", "handoff_id", "manifest_sha256", "binding_line")}; out[o]["latest_seq"] = L.get("seq")
print(json.dumps(out, indent=1))
