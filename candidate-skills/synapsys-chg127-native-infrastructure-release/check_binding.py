#!/usr/bin/env python3
"""Signability gate for release_binding.json. Exit 0 only if every field is resolved
(value not null, state not UNRESOLVED/PROPOSED/CITED_NOT_OBSERVED/...). Never guesses."""
import json, sys
OK = {"OBSERVED", "RESOLVED", "FROZEN"}

def evaluate(doc, stage=None):
    missing = []
    keys = doc["stages"][stage] if stage else list(doc["fields"])
    for k in keys:
        f = doc["fields"][k]
        if f.get("value") is None or f.get("state") not in OK:
            missing.append((k, f.get("state"), f.get("owner") or f.get("needed") or ""))
    return missing

if __name__ == "__main__":
    stage = sys.argv[2] if len(sys.argv) > 2 else None  # A, B or C; B/C also require earlier stages
    doc = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "release_binding.json"))
    if stage:
        order = "ABC"; m = [x for st in order[: order.index(stage) + 1] for x in evaluate(doc, st)]
    else:
        m = evaluate(doc)
    for k, s, o in m:
        print(f"UNBOUND {k:32s} {s:24s} {o}")
    n = len(m); print(f"stage={stage or 'ALL'} unbound={n}; signable={not m}")
    sys.exit(1 if m else 0)
