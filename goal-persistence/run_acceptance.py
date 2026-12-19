"""Run the ten acceptance tests in offline-fixture mode and write a results receipt.
native_observed is always NOT_RUN here; only the actual runtime can fill it (see docs/D009_TEST_BRIEF.md).
Usage: python3 -I run_acceptance.py <out.json> <now ISO>"""
import hashlib
import json
import os
import sys
import traceback

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
sys.path.insert(0, os.path.join(here, "tests"))
import acceptance_tests as A  # noqa: E402
from goal_persistence import VERSION  # noqa: E402
from goal_persistence.gate import operational_status  # noqa: E402


def tree_manifest():
    rows = []
    for dp, dn, fn in os.walk(here):
        dn[:] = sorted(d for d in dn if d not in ("__pycache__", "results"))
        for f in sorted(fn):
            if f.endswith(".pyc"):
                continue
            p = os.path.join(dp, f)
            rows.append((os.path.relpath(p, here), hashlib.sha256(open(p, "rb").read()).hexdigest()))
    return rows


def main():
    out, now = sys.argv[1], sys.argv[2]
    results = {}
    for tid, name, fn in A.ALL:
        try:
            ev = fn()
            results[tid] = {"name": name, "offline_fixture": "PASS", "evidence": ev,
                            "native_observed": {"status": "NOT_RUN"}}
        except Exception:
            results[tid] = {"name": name, "offline_fixture": "FAIL", "error": traceback.format_exc(limit=-3),
                            "native_observed": {"status": "NOT_RUN"}}
    man = tree_manifest()
    rec = {"schema": "goal_persistence_acceptance_receipt/v1", "checker_version": VERSION, "run_at": now,
           "uid": os.getuid(), "python": sys.version.split()[0],
           "source_manifest_sha256": hashlib.sha256("\n".join("%s %s" % (h, p) for p, h in man).encode()).hexdigest(),
           "source_files": len(man), "results": results,
           "operational": operational_status(results),
           "statement": "OFFLINE-FIXTURE ONLY. Not operational until all ten pass on the actual runtime with D007 release and independent D009 assurance."}
    with open(out, "w") as fh:
        json.dump(rec, fh, indent=1, sort_keys=True)
        fh.write("\n")
    n = sum(1 for r in results.values() if r["offline_fixture"] == "PASS")
    print("offline-fixture %d/10 PASS uid=%d operational=%s" % (n, os.getuid(), rec["operational"]["operational"]))
    return 0 if n == 10 else 1


if __name__ == "__main__":
    sys.exit(main())
