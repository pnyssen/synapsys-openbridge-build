"""Mutation check for bridge.py: each mutant is applied to a COPY and the integration tests must fail."""
import os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUT = [
 ("accept unpublished hops as dependencies", 'if h.get("handoff_id"):', 'if True:'),
 ("skip satisfied_by filter in handoffs", 'if h.get("satisfied_by"):\n            continue\n        if h.get("handoff_id")', 'if h.get("handoff_id")'),
 ("present UNBOUND as landed", 'if r["status"] in ("RETURN_PRESENT_VERIFIED", "ALREADY_CONSUMED"):', 'if r["status"] != "PENDING":'),
 ("drop chain verification", 'if not ok or rec not in chain:', 'if rec not in chain:'),
 ("drop chain membership", 'if not ok or rec not in chain:', 'if not ok:'),
 ("allow RECOMMEND_ONLY mode", 'rec.get("mode") != "DECIDE" or', ''),
 ("allow any outcome", 'or rec.get("outcome") != "DECIDED_ALLOW"', ''),
 ("anonymous actor", '"AGENTIC_STEWARD:" + rec["grant_id"]', '""'),
 ("lose audit source_ref", '"audit:" + rec["record_sha256"]', '""'),
 ("held hops silently dropped", 'held.append({"stage": h["stage"], **r})', 'pass'),
 ("drop request-hash binding", 'if sd.sha(json.dumps(req, sort_keys=True, separators=(",", ":"))) != rec.get("request_sha256") or req.get("domain") != rec.get("domain"):', 'if False:'),
 ("drop domain binding", ' or req.get("domain") != rec.get("domain")', ''),
 ("drop target binding to Tx", 'tx.target != scope["target"] or ', ''),
 ("drop digest binding to Tx", ' or tx.new_ref != scope["sha256"]', ''),
 ("drop grant id binding", 'rec.get("grant_id") != grant.get("grant_id") or ', ''),
 ("drop grant sha binding", ' or rec.get("grant_sha256") != grant.get("_sha256")', ''),
 ("drop ratified sha binding", 'ratification.get("grant_sha256") != rec["grant_sha256"]', 'False'),
 ("drop ratifier identity", ' \\\n            or ratification.get("ratified_by") != "Phil"', ''),
 ("drop Steward message id", ' or not ratification.get("steward_message_id")', ''),
 ("accept missing target", 'not isinstance(t, str) or not t or ', ''),
 ("accept malformed digest", ' or not _HEX64.match(d)', ''),
]
def main():
    src = open(os.path.join(ROOT, "integration", "bridge.py")).read()
    killed = 0
    for name, a, b in MUT:
        if a not in src: print("MUTANT NOT APPLICABLE", name); sys.exit(2)
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(ROOT, os.path.join(d, "r"), ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
            p = os.path.join(d, "r", "integration", "bridge.py")
            open(p, "w").write(src.replace(a, b, 1))
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "integration"], cwd=os.path.join(d, "r"), capture_output=True, text=True)
        k = r.returncode != 0; killed += k
        print(("KILLED  " if k else "SURVIVED"), name)
    print(f"{killed}/{len(MUT)} killed"); sys.exit(0 if killed == len(MUT) else 1)
main()
