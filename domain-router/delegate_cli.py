"""Command-line invocation of the Agentic Steward runtime (one request in, one audit record out). Exit codes: 0 recorded decision or
recommendation, 3 audit custody failure (no decision, nothing appended), 2 usage/input error. Prints JSON on stdout.

python3 delegate_cli.py --root DIR --grant GRANT.json --ratification RAT.json --revocations REV.jsonl --anchors ANCHOR_DIR request.json
Revocation file MUST exist (empty = none). In production --grant/--ratification/--revocations/--anchors are Working Memory exact-path mirrors."""
import argparse, json, sys
import delegate_runtime as R

def main(argv=None):
    a = argparse.ArgumentParser()
    for k in ("root", "grant", "ratification", "revocations", "anchors"): a.add_argument("--" + k, required=True)
    a.add_argument("request")
    ns = a.parse_args(argv)
    try:
        req = json.load(open(ns.request))
    except Exception as e:
        print(json.dumps({"error": "request unreadable: " + str(e)[:80]})); return 2
    rt = R.Runtime(ns.root, R.FileBytes(ns.grant), R.FileBytes(ns.ratification), R.FileRevocations(ns.revocations), R.DirAnchors(ns.anchors))
    rec = rt.invoke(req)
    print(json.dumps(rec, sort_keys=True)); return 3 if rec.get("unrecorded") else 0

if __name__ == "__main__":
    sys.exit(main())
