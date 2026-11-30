"""Steward decision B (2026-11-30): Progress is a contextual projection, with Work and Benefit indicators where they are materially useful.
Source: ARCH_DECISIONS_A_C_SCREEN_CYCLE1_20261130_v1_r1.md section 5 items 2 and 3, and SCREEN_REVIEW_DECISIONS_20261130_v5.md decisions 15 and 16.

Pure: no Odoo import, no read, no write. The caller passes ONE Context's existing stored values and the Work Objects the user may already read
(record rules and Context access are applied by the caller's own read, never here). Nothing new is stored and no field is added.

Rules kept here, not by convention:
- a count is a count of RECORDS. It never says a Benefit is realised or accepted, or that an Asset is qualified beyond the stored 'qualifies' flag.
- a value the caller did not supply is "not read", never 0.
- a Work Object of another Context is never counted (no cross-Context leakage of numbers).
- P/B/V is not touched: it stays evidence-derived on the Evidence table.
- The Model projection (lean canvas) has no definition source, so it is returned as OPEN and drawn as such. Nothing is invented for it.
"""

WO_STATUS_ORDER = ("draft", "open", "at_gate", "held", "done")
WO_STATUS_WORD = {"draft": "Draft", "open": "Open", "at_gate": "At gate", "held": "Held", "done": "Done"}
LIVE = ("open", "at_gate")
BENEFIT_FIELDS = (("outcome_count", "Outcomes"), ("benefit_count", "Benefits"), ("asset_count", "Assets"), ("qualified_asset_count", "Assets flagged qualifies"))
NOT_READ = "not read"
RECORDS_NOTE = "Counts of records in this Context. A recorded Benefit is not a realised or accepted Benefit."
MODEL_OPEN = {"state": "OPEN", "reason": "No definition source for the Model (lean canvas) cells has been supplied; nothing is shown in their place."}


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def progress(context, work_objects=None):
    """context: {'id': int, 'outcome_count': int, ...} (existing stored fields). work_objects: list of {'context_id': int, 'status': str} or None
    when they were not read. Returns the projection, or a REFUSED result when there is no Context to project."""
    if not isinstance(context, dict) or not isinstance(context.get("id"), int):
        return {"result": "REFUSED", "reason": "NO_CONTEXT"}
    cid = context["id"]
    if work_objects is None:
        work = {"state": NOT_READ}
    else:
        counts = dict.fromkeys(WO_STATUS_ORDER, 0)
        unknown = 0
        for w in work_objects:
            if not isinstance(w, dict) or w.get("context_id") != cid:
                continue  # another Context's work, or a malformed row: never counted
            s = w.get("status")
            if s in counts:
                counts[s] += 1
            else:
                unknown += 1
        work = {"state": "READ", "by_status": counts, "live": sum(counts[s] for s in LIVE), "held": counts["held"],
                "total": sum(counts.values()) + unknown, "unknown_status": unknown}
    benefit = []
    for f, label in BENEFIT_FIELDS:
        v = _int(context.get(f))
        benefit.append({"field": f, "label": label, "count": v if v is not None else NOT_READ})
    return {"result": "OK", "context_id": cid, "work": work, "benefit": benefit, "benefit_note": RECORDS_NOTE, "model": dict(MODEL_OPEN)}


def _c(v):
    return v if v == NOT_READ else str(v)


def summary_line(p):
    """The one-line Summary-depth indicator."""
    w = p["work"]
    if w["state"] == NOT_READ:
        wt = "Work: not read"
    elif not w["total"]:
        wt = "Work: none recorded"
    else:
        wt = "Work: %d live, %d held, %d in all" % (w["live"], w["held"], w["total"])
    b = {x["field"]: x["count"] for x in p["benefit"]}
    return "%s. Benefits recorded: %s. Assets recorded: %s." % (wt, _c(b["benefit_count"]), _c(b["asset_count"]))


def render(p, depth, esc):
    """HTML for the Progress block at one depth. esc is the caller's escape function (screen_render passes html.escape)."""
    if not isinstance(p, dict) or p.get("result") != "OK":
        return ""
    h = '<div data-slot="progress"><p class="tl" data-line="progress">%s</p>' % esc(summary_line(p))
    if depth in ("enhance", "enrich"):
        rows = ""
        w = p["work"]
        if w["state"] != NOT_READ:
            for s in WO_STATUS_ORDER:
                rows += '<div class="kv"><span>Work Objects %s</span><span>%d</span></div>' % (esc(WO_STATUS_WORD[s]), w["by_status"][s])
            if w["unknown_status"]:
                rows += '<div class="kv"><span>Work Objects, status not recognised</span><span>%d</span></div>' % w["unknown_status"]
        for x in p["benefit"]:
            rows += '<div class="kv"><span>%s</span><span>%s</span></div>' % (esc(x["label"]), esc(_c(x["count"])))
        h += '<div class="cd cp">%s</div><p class="sb">%s</p>' % (rows, esc(p["benefit_note"]))
        h += '<p class="sb" data-slot-note="model">Model: %s. %s</p>' % (esc(p["model"]["state"]), esc(p["model"]["reason"]))
    if depth == "enrich":
        h += '<p class="sb" data-slot-note="progress-source">Read from: synapsys.context %s; synapsys.work.object status, this Context only.</p>' % esc(
            ", ".join(f for f, _ in BENEFIT_FIELDS))
    return h + "</div>"
