"""Projection of a STEP 1h consumption record onto an Odoo x_ss_dispatch_task record.

CANDIDATE, offline, non-authorising. Pure functions over an in-memory model of the record:
no Odoo, n8n, SharePoint or network access. Reuses the filed STEP 1h harness (vendor/, hash pinned)
for the read-and-bind decision and adds only the dispatch-record write decision.

Fields (real names, read live 2026-12-16 per operate pass): x_task_id, x_dispatch_status,
x_return_ref, x_returned_at. Status vocabulary reused from dispatch_task_mapping.py:
routed=claimable, in_progress=claimed, review=returned-awaiting-consume, complete=consumed.
A consumed return only ever moves a record to 'review' (never 'complete' = acceptance).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import step1h_reference_checker_and_acceptance_tests as h  # filed harness, unmodified

OPEN_STATES = ("routed", "in_progress")

class DispatchTable:
    """In-memory stand-in for x_ss_dispatch_task. Only update_if (compare-and-swap) may write."""
    def __init__(self, rows):
        self.rows = {r["id"]: dict(r) for r in rows}
        self.writes = []
    def get(self, rid): return self.rows.get(rid)
    def update_if(self, rid, expect, values):
        """CAS: write only if every key in expect equals the row value. Returns affected rows (0 or 1)."""
        row = self.rows.get(rid)
        if row is None or any(row.get(k) != v for k, v in expect.items()): return 0
        row.update(values); self.writes.append((rid, dict(values))); return 1

def return_ref_value(rec):
    return "%s sha256 %s" % (rec["expected_return"], rec["sha256"])

def _project_once(pkt, psha, store, state, now, table):
    """One packet: STEP 1h decision, then a guarded dispatch-record write. Returns an outcome dict."""
    rec = h.check_packet(pkt, psha, store, state, now)
    out = {"harness_state": rec["state"], "dispatch_state": None, "affected": 0, "needs_you": bool(rec.get("needs_you"))}
    if rec["state"] != "RETURN_PRESENT":
        out["dispatch_state"] = "NO_WRITE"; return out            # waiting, mismatch, rejected, deferred, consumed
    tid = pkt.get("dispatch_task_id")
    if not isinstance(tid, int) or isinstance(tid, bool):
        out["dispatch_state"] = "UNLINKED_NO_DISPATCH_TASK_ID"; out["needs_you"] = True; return out
    row = table.get(tid)
    if row is None:
        out["dispatch_state"] = "UNLINKED_NO_SUCH_RECORD"; out["needs_you"] = True; return out
    if row.get("x_task_id") != pkt.get("task_id"):                 # id 276 vs 275 class of error
        out["dispatch_state"] = "LINK_CONFLICT_TASK_ID"; out["needs_you"] = True; return out
    ref = return_ref_value(rec)
    if row.get("x_return_ref") == ref:
        out["dispatch_state"] = "ALREADY_LINKED_NOOP"; out["ref"] = ref; return out  # duplicate delivery or lost Worker state
    if row.get("x_return_ref"):
        out["dispatch_state"] = "CONFLICTING_RETURN"; out["needs_you"] = True; return out
    if row["x_dispatch_status"] not in OPEN_STATES:
        out["dispatch_state"] = "STATUS_NOT_OPEN_NO_WRITE"; out["needs_you"] = True; return out
    n = table.update_if(tid, {"x_return_ref": False, "x_dispatch_status": row["x_dispatch_status"]},
                        {"x_return_ref": ref, "x_dispatch_status": "review", "x_returned_at": rec.get("filed_at_utc")})
    out["affected"] = n
    if not n:
        out["dispatch_state"] = "CAS_LOST_NO_WRITE"; return out
    back = table.get(tid)                                          # readback: a write is not a link until observed
    if not back or back.get("x_return_ref") != ref or back.get("x_dispatch_status") != "review":
        out["dispatch_state"] = "WRITE_NOT_VERIFIED"; out["needs_you"] = True; return out
    out["dispatch_state"] = "LINKED"; out["ref"] = ref
    return out

# Consumption is committed only when the dispatch record is observed to hold the return reference.
COMMITTED = ("LINKED", "ALREADY_LINKED_NOOP")

def project(pkt, psha, store, state, now, table):
    """Recovery-safe projection (CANDIDATE). Corrects the defect where the harness marked a return consumed
    (state["consumed"]) before the dispatch record was updated, so a failed or lost write was never retried.
    Rule: a key is consumed only if the outcome is LINKED or ALREADY_LINKED_NOOP; every other outcome that
    reached the harness's RETURN_PRESENT step is un-consumed so the next cycle re-reads and retries. Exceptions
    from the table are contained (WRITE_FAILED_RETRY). needs_you for dispatch-side holds is raised once per key.
    Never overwrites: the CAS guard and the CONFLICTING_RETURN check are unchanged."""
    key = (str(pkt.get("id")), psha, pkt.get("expected_return"))
    try: was_consumed = key in state["consumed"]
    except TypeError: key, was_consumed = None, True               # unhashable slot: harness rejects it, nothing to un-consume
    try:
        out = _project_once(pkt, psha, store, state, now, table)
    except Exception as e:                                          # transient table failure
        out = {"harness_state": "RETURN_PRESENT", "dispatch_state": "WRITE_FAILED_RETRY", "affected": 0,
               "needs_you": False, "error": type(e).__name__}
    if not was_consumed and out["dispatch_state"] not in COMMITTED:
        state["consumed"].discard(key)                              # retry next cycle; harness state follows the record
    elif not was_consumed and key is not None and hasattr(state["consumed"], "commit"):
        state["consumed"].commit(key, out.get("ref"))               # durable consumption only after the record is observed linked
    if out["needs_you"] and out["harness_state"] == "RETURN_PRESENT":
        seen = state.setdefault("dispatch_needs_you", set())
        if key in seen: out["needs_you"] = False
        else: seen.add(key)
    return out
