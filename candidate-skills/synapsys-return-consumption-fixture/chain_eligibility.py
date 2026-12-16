"""Eligibility of the next link in a Goal chain, derived from dispatch-record state only. CANDIDATE, offline.
No controller, queue or scheduler: eligibility is a pure read of existing fields (x_dispatch_status, x_return_ref); the
existing claim CAS (routed -> in_progress) remains the only writer. ASSUMPTION (UNVERIFIED against the live SC-09 carrier):
the chain order is supplied by the carrier as an ordered list of x_task_id values (Opus Optimise -> Sonnet Build -> Haiku Operate)."""
def next_eligible(table, chain):
    """chain: ordered [(rid, x_task_id)]. Returns the rid of the first record that may be claimed, else None.
    A record is claimable only if routed AND every earlier record holds a return reference with status review/complete."""
    for i, (rid, tid) in enumerate(chain):
        row = table.get(rid)
        if row is None or row["x_task_id"] != tid: return None                 # wrong record: never guess
        done = bool(row["x_return_ref"]) and row["x_dispatch_status"] in ("review", "complete")
        if done: continue
        return rid if row["x_dispatch_status"] == "routed" else None            # first unreturned link decides
    return None
