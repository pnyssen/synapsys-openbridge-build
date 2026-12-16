"""Prove the tests can fail: apply one defect at a time to a COPY of the engine and require the suite to catch it."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MUTANTS = [
    ("fencing removed", 'if j["epoch"] != epoch or j["state"] != "EFFECT_STARTED":\n                Store.append(c, "ZOMBIE', 'if False:\n                Store.append(c, "ZOMBIE'),
    ("independence check removed", 'if b["acceptor_id"] in producers or b["acceptor_id"] in self.builder_ids:', 'if False:'),
    ("raw return digest check removed", 'if b["return_raw_sha256"] != sha256_hex(job["return_bytes"]):', 'if False:'),
    ("single-flight removed", 'if inflight < r.max_concurrency:', 'if True:'),
    ("budget cap removed", 'b["reserved_nano"] + b["charged_nano"] + hold > b["cap_nano"]', 'False'),
    ("release target check removed", 'if b["target"] != target:', 'if False:'),
    ("blind retry on unknown status", 'elif st == "NOT_STARTED":', 'elif st in ("NOT_STARTED", "UNKNOWN"):'),
    ("criteria pre-registration removed", 'or crit["registered_at"] >= job["effect_started_at"]', ''),
    ("real flag ignores interventions", 'unattended = complete and n_int == 0', 'unattended = complete'),
]


def main():
    survived = []
    for name, old, new in MUTANTS:
        d = tempfile.mkdtemp(prefix="mut_")
        dst = os.path.join(d, "pkg")
        shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "results"))
        shutil.copytree(os.path.join(HERE, "..", "synapsys-navigator-transport-fabric"), os.path.join(d, "synapsys-navigator-transport-fabric"),
                        ignore=shutil.ignore_patterns("__pycache__", "tests"))
        hit = 0
        for f in ("nce_engine.py", "nce_release.py"):
            p = os.path.join(dst, f)
            src = open(p).read()
            if old in src:
                open(p, "w").write(src.replace(old, new, 1)); hit += 1
        assert hit == 1, f"mutation site not found: {name}"
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"], cwd=dst, capture_output=True, text=True)
        killed = r.returncode != 0
        print(f"{'KILLED  ' if killed else 'SURVIVED'} {name}")
        if not killed:
            survived.append(name)
    print(f"{len(MUTANTS) - len(survived)}/{len(MUTANTS)} mutants killed")
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
