"""Run executable acceptance (pytest A01-A10 + mutation + load 1/3/10) and write measured results JSON."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main():
    from nce_load import run_load
    py = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests", "--junitxml", "/tmp/nce_junit.xml"],
                        cwd=HERE, capture_output=True, text=True)
    mut = subprocess.run([sys.executable, "mutation_check.py"], cwd=HERE, capture_output=True, text=True)
    fabric = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "../synapsys-navigator-transport-fabric/tests"],
                            cwd=HERE, capture_output=True, text=True)
    load = [run_load(n, workers=w, slots_each=s) for n, w, s in ((1, 1, 1), (3, 3, 1), (10, 10, 1), (10, 10, 3), (50, 10, 3))]
    out = dict(pytest_summary=py.stdout.strip().splitlines()[-1], mutation_summary=mut.stdout.strip().splitlines()[-1],
               reused_fabric_suite=fabric.stdout.strip().splitlines()[-1], load=load,
               real_unattended_independently_accepted_cycles=0,
               note="0 is by construction: only origin=real_work_object + D009-registered acceptor key + zero interventions counts; "
                    "offline fixtures are mechanism evidence, not acceptance.")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "ACCEPTANCE_RESULTS.json"), "w") as f:
        json.dump(out, f, indent=2, sort_keys=True)
    print(json.dumps(out, indent=2, sort_keys=True))
    sys.exit(0 if py.returncode == 0 and mut.returncode == 0 and fabric.returncode == 0 else 1)


if __name__ == "__main__":
    main()
