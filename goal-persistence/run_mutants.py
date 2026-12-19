"""Mutation check. Runs on COPIES only (lesson: a mutation harness once clobbered sources).
A mutant is KILLED when the suite fails on the mutated copy. Usage: python3 -I run_mutants.py [report.json]"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
A = "goal_persistence/adapter.py"
C, S, H, G = ("goal_persistence/checker.py", "goal_persistence/sim.py", "goal_persistence/handoff.py",
              "goal_persistence/gate.py")
M = [
 (C, 'now_s - hb <= pol["heartbeat_ttl_s"]', 'now_s - hb <= 10**9', "stale heartbeat ignored"),
 (C, 'elif acc in producers:', 'elif False:', "acceptor may be producer"),
 (C, 'if e.get("kind") and e.get("path") and isinstance(e.get("sha256"), str) and len(e["sha256"]) == 64:',
     'if e.get("kind"):', "evidence needs no path/sha"),
 (C, 'if missing:\n        reasons', 'if False:\n        reasons', "required evidence not enforced"),
 (C, 'missing = [k for k in BOUNDARY_FIELDS if not b.get(k)]', 'missing = []', "boundary attribution not enforced"),
 (C, 'if not b.get("affected_actions"):', 'if False:', "boundary may hold nothing"),
 (C, 'if unknown:', 'if False:', "boundary may name nonexistent work"),
 (C, 'if a.get("executor") and ent and a["executor"] not in ent:', 'if False:', "context rights ignored"),
 (C, 'dup_ids.update(sorted(ids)[1:])', 'pass', "duplicate effect not detected"),
 (C, 'rel_ok = (not a.get("release_required")) or bool(a.get("release_ref"))', 'rel_ok = True', "D007 release ignored"),
 (C, '(suppressed if key in ledger else recovery).append(item)', 'recovery.append(item)', "ledger not consulted"),
 (C, 'tr.get("enabled") is True and tr.get("verified") is True', 'True', "trigger unverified ok"),
 (C, 'now_s - due > pol["schedule_grace_s"]', 'False', "overdue schedule ignored"),
 (C, 'if not verified:', 'if False:', "unverified dependency accepted"),
 (C, 'if due is not None and now_s > due:', 'if False:', "missing return not detected"),
 (C, 'if attempts >= pol["max_route_attempts"]:', 'if False:', "route attempts unbounded"),
 (C, 'if exp and landed.get("sha256") != exp:', 'if False:', "return sha not checked"),
 (C, 'if status == "active" and not g.get("authority_ref"):', 'if False:', "admission without authority"),
 (C, 'if not has_any_open:', 'if False:', "orphan Goal undetected"),
 (C, 'if "AUTHORITY_BOUNDARY" in sat and eligible_unscheduled and len(sat) == 1:', 'if False:', "boundary may freeze idle work"),
 (C, 'if not fund_ok:', 'if False:', "funding limit ignored"),
 (C, 'all(t == "acceptance" for t, _ in reasons)', 'True', "missing evidence treated as awaiting"),
 (C, 'prereq_ok = all(', 'prereq_ok = True or all(', "prerequisites ignored"),
 (C, 'funding_exhausted = bool(funding) and', 'funding_exhausted = False and', "global funding ignored"),
 (C, 'if aid in held:', 'if False:', "boundary does not hold affected work"),
 (S, 'c["sha256"] == ckpt_sha(a["id"], c["step"])', 'True', "checkpoint validity unchecked"),
 (S, 'if not any(e["key"] == key for e in st.setdefault("effect_log", [])):', 'if True:', "effects not idempotent"),
 (S, 'pool.extend(freed)', 'pass', "no redeploy on closure"),
 (S, 'st.setdefault("returns_consumed", []).append(land["sha256"])', 'pass', "consumption not recorded"),
 (S, 'if a["status"] != "scheduled" or a["id"] in blocked:', 'if a["status"] != "scheduled":', "blocked actions run"),
 (S, 'if not ctx.get("isolate_crashes"):', 'if False:', "crash swallowed / not isolated"),
 (S, 'if any(a["id"] in b.get("affected_actions", []) for b in st.get("boundaries", [])', 'if False and any(a["id"] in b.get("affected_actions", []) for b in st.get("boundaries", [])', "run ignores boundary"),
 (S, 'if a.get("executor") not in ent:', 'if False:', "run ignores entitlement"),
 (S, 'if a.get("release_required") and not a.get("release_ref"):', 'if False:', "run ignores release"),
 (S, 'comp.pop("accepted_by", None)', 'pass', "reopen keeps acceptance"),
 (H, 'if got != expected_sha256:', 'if False:', "intake skips sha check"),
 (H, 'if parse_ts(now) > parse_ts(c["valid_until"]):', 'if False:', "intake ignores expiry"),
 (H, 'if held_state is not None and sha256_obj(held_state) != c["input_state_sha256"]:', 'if False:', "intake ignores input change"),
 (H, 'if c["authority"] != "NON_AUTHORISING_CANDIDATE":', 'if False:', "intake accepts authority claim"),
 (H, 'if got in consumed_candidates:', 'if False:', "intake allows replay"),
 (G, 'if isinstance(nat, dict) and nat.get("status") == "PASS" and all(nat.get(f) for f in NATIVE_FIELDS):',
     'if r.get("offline_fixture") == "PASS":', "offline satisfies gate"),
 (G, 'bool(d007_release_ref) and bool(d009_return_ref)', 'True', "gate ignores D007/D009"),
 (A, '"complete": "closure_unverified"', '"complete": "active"', "adapter trusts register 'complete'"),
 (A, '"sha256": h["manifest_sha256"]}', '"sha256": "0" * 64}', "adapter invents dispatch receipt"),
 (A, 'and returned[h["expected_return"]] == p["sha256"]:', ':', "adapter ignores consumed sha"),
 (A, 'auth = r.get("x_authority_state") or None', 'auth = "X"', "adapter invents authority"),
 (A, '"enabled": t.get("enabled"), "verified": t.get("verified")}', '"enabled": True, "verified": True}', "adapter assumes trigger verified"),
 (A, 'if t.get("work_object") in code_to_goal:', 'if True:', "adapter maps triggers to unknown goals"),
]


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else None
    rows, survivors = [], []
    for f, old, new, name in M:
        d = tempfile.mkdtemp(prefix="gp-mut-")
        dst = os.path.join(d, "pkg")
        shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "results"))
        path = os.path.join(dst, f)
        src = open(path).read()
        if src.count(old) != 1:
            rows.append({"mutant": name, "file": f, "result": "INVALID (pattern count %d)" % src.count(old)})
            survivors.append(name)
            continue
        open(path, "w").write(src.replace(old, new))
        r = subprocess.run([sys.executable, "-I", os.path.join(dst, "run_tests.py")], capture_output=True, text=True,
                           timeout=300)
        killed = r.returncode != 0
        rows.append({"mutant": name, "file": f, "result": "KILLED" if killed else "SURVIVED"})
        if not killed:
            survivors.append(name)
        shutil.rmtree(d, ignore_errors=True)
    rep = {"total": len(M), "killed": sum(1 for r in rows if r["result"] == "KILLED"), "survivors": survivors,
           "rows": rows}
    print(json.dumps({k: rep[k] for k in ("total", "killed", "survivors")}))
    if out:
        with open(out, "w") as fh:
            json.dump(rep, fh, indent=1, sort_keys=True)
    return 0 if not survivors else 1


if __name__ == "__main__":
    sys.exit(main())
