"""Read-only evaluation of a saved live snapshot. usage: python3 -I live_snapshot.py <out.json> <now ISO>
No network, no writes except <out.json>. Sources are the saved fixtures (read earlier by an entitled lane)."""
import json
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
from goal_persistence.adapter import build_state  # noqa: E402
from goal_persistence.canon import sha256_obj  # noqa: E402
from goal_persistence.checker import check  # noqa: E402

out, now = sys.argv[1], sys.argv[2]
ld = lambda n: json.load(open(os.path.join(here, "fixtures", n)))
wo, qg = ld("live_work_objects_20261219.json"), ld("live_queue_gate_20261219.json")
src = {"work_objects": wo["work_objects"], "queue_gate": qg}
state, rep = build_state(src, now)
cand = check(state, now)
codes = {}
for g in cand["goals"]:
    for f in g["findings"]:
        codes[f["code"]] = codes.get(f["code"], 0) + 1
res = {"as_of": now, "scope": "snapshot of %d Work Objects (partial page, see fixture note)" % len(wo["work_objects"]),
       "adapter_report": rep, "summary": cand["summary"], "finding_codes": dict(sorted(codes.items())),
       "input_state_sha256": cand["input_state_sha256"],
       "statement": "Classification of a SNAPSHOT under the stated unknowns (no triggers, leases, handoffs or boundaries supplied). "
                    "Not a claim about live runtime behaviour."}
json.dump(res, open(out, "w"), indent=1, sort_keys=True)
print(json.dumps({"summary": cand["summary"], "finding_codes": res["finding_codes"]}))
