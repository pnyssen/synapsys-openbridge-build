#!/usr/bin/env python3
"""Signability gate for release_binding.json. Exit 0 only if every field is resolved
(value not null, state not UNRESOLVED/PROPOSED/CITED_NOT_OBSERVED/...). Never guesses."""
import json, sys
OK = {"OBSERVED", "RESOLVED", "FROZEN"}

def evaluate(doc):
    missing = []
    for k, f in doc["fields"].items():
        if f.get("value") is None or f.get("state") not in OK:
            missing.append((k, f.get("state"), f.get("owner") or f.get("needed") or ""))
    return missing

if __name__ == "__main__":
    doc = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "release_binding.json"))
    m = evaluate(doc)
    for k, s, o in m:
        print(f"UNBOUND {k:32s} {s:24s} {o}")
    print(f"{len(doc['fields'])-len(m)}/{len(doc['fields'])} fields bound; signable={not m}")
    sys.exit(1 if m else 0)
