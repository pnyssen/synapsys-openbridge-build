"""One Worker cycle in its own process against the persistent stores. Usage: durable_worker.py DB KEY ROWID TASKID
Prints the outcome as JSON. SS_KILL_AT (see durable_store) may kill it mid-cycle."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from dispatch_projection import project, h
from durable_store import SqliteDispatchTable, DurableConsumed
db, k, rid, tid = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
f = h.FIX[k]; pkt = {"id": f["pid"], "expected_return": f["slot"], "dispatch_task_id": rid, "task_id": tid}
state = h.new_state(); state["consumed"] = DurableConsumed(db)
o = project(pkt, f["psha"], h.mk(k)[1], state, h.NOW, SqliteDispatchTable(db))
print(json.dumps({"dispatch_state": o["dispatch_state"], "harness_state": o["harness_state"], "needs_you": o["needs_you"]}))
