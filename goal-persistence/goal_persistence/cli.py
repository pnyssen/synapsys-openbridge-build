import argparse
import json
import sys

from .handoff import emit_candidate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="goal_persistence")
    ap.add_argument("state")
    ap.add_argument("--now", required=True, help="ISO UTC, e.g. 2026-12-19T06:00:00Z (explicit, never ambient)")
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args(argv)
    with open(a.state, "rb") as fh:
        st = json.loads(fh.read().decode())
    path, sha, created = emit_candidate(st, a.out_dir, a.now)
    print(json.dumps({"candidate_path": path, "sha256": sha, "created": created}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
