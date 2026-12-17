"""Worker v5.9 detector set (CANDIDATE, offline, read-only, non-authorising).

Pure functions over plain data the Worker already reads. No network, no writes, no state. Findings are detections for the
owning Service to act on; none of them grants, releases or accepts anything.

Detectors
  classify_return / check_return  returns without closing verdict, not reviewed, false accept (T2T3 class)
  link_gaps                       dispatch rows 'routed' with no x_return_ref past max_days
  consume_before_link             a return marked consumed whose dispatch link was not observed first
  gate_record_check               gate-recorded verdict_last vs the closing verdict actually in the return
  watch_overflow                  return_watch cap exhausted (no retirement of consumed entries)
  pointer_state_check             control pointer revision/hash vs authoritative state vs capsule, approved-not-consumed
  run_all                         one call, one flat finding list with a stable code per defect
"""
from __future__ import annotations
import hashlib, re
from datetime import datetime

_V = re.compile(r"^verdict:\s*(PASS|HOLD|FAIL)\s*$", re.M)
_S = re.compile(r"^status:\s*(\S+)", re.M)
_REV = re.compile(r"\brev(?:ision)?\s*[:=]?\s*(\d+)\b", re.I)
_SHA = re.compile(r"\b[0-9a-f]{64}\b")


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def classify_return(text):
    vs = _V.findall(text)
    s = _S.search(text)
    lines = [l for l in text.strip().splitlines() if l.strip()]
    closing = bool(lines) and bool(_V.fullmatch(lines[-1].strip()))
    return {"status": s.group(1) if s else None, "verdict_first": vs[0] if vs else None,
            "verdict_last": vs[-1] if (vs and closing) else None, "has_closing": closing}


def check_return(c, expected_verdict=None, accepted=False, dispatch_returned=False):
    f = []
    if not c["has_closing"]:
        f.append("NO_CLOSING_VERDICT")
    if c["status"] != "D009_ASSURANCE_COMPLETE":
        f.append("NOT_REVIEWED")
    if c["verdict_last"] and c["verdict_first"] != c["verdict_last"]:
        f.append("VERDICT_MISMATCH")
    eff = c["verdict_last"] or c["verdict_first"]
    if expected_verdict and eff != expected_verdict:
        f.append("UNEXPECTED_VERDICT")
    if (accepted or dispatch_returned) and (c["verdict_last"] != "PASS" or c["status"] != "D009_ASSURANCE_COMPLETE"):
        f.append("FALSE_ACCEPT")
    return f


def link_gaps(rows, now, max_days=3):
    """(row id, age days or None). A row with no routed_at cannot be aged and is reported."""
    out = []
    for r in rows:
        if r.get("status") == "routed" and not r.get("return_ref"):
            age = (now - _ts(r["routed_at"])).days if r.get("routed_at") else None
            if age is None or age >= max_days:
                out.append((r["id"], age))
    return out


def consume_before_link(watch, rows):
    """watch: [{id, dispatch_id, consumed, consumed_at}]; rows: [{id, return_ref, return_ref_observed_at}].
    A consumed return is clean only when its dispatch row carries a return_ref observed at or before consumed_at.
    Codes: CONSUME_NO_DISPATCH (no row), CONSUME_BEFORE_LINK (no ref yet), CONSUME_LINK_AFTER (ref observed after consumption),
    CONSUME_LINK_UNTIMED (ref present but never observed with a time: cannot prove order)."""
    byid = {r["id"]: r for r in rows}
    out = []
    for w in watch:
        if not w.get("consumed"):
            continue
        r = byid.get(w.get("dispatch_id"))
        if r is None:
            out.append((w["id"], "CONSUME_NO_DISPATCH"))
        elif not r.get("return_ref"):
            out.append((w["id"], "CONSUME_BEFORE_LINK"))
        elif not r.get("return_ref_observed_at") or not w.get("consumed_at"):
            out.append((w["id"], "CONSUME_LINK_UNTIMED"))
        elif _ts(r["return_ref_observed_at"]) > _ts(w["consumed_at"]):
            out.append((w["id"], "CONSUME_LINK_AFTER"))
    return out


def gate_record_check(entry, text):
    """entry: a gate return_consumption record; text: the return it describes. A recorded verdict_last must equal the
    closing verdict actually present in the text. GATE_VERDICT_OVERSTATES = gate records a closing verdict the return does
    not have (the T2T3 case: first verdict stored as last). GATE_VERDICT_DIFFERS = both exist and disagree."""
    c = classify_return(text)
    rec = entry.get("verdict_last")
    if rec and c["verdict_last"] is None:
        return ["GATE_VERDICT_OVERSTATES"]
    if rec and c["verdict_last"] != rec:
        return ["GATE_VERDICT_DIFFERS"]
    return []


def watch_overflow(gate, cap=8, incoming=0):
    return ["WATCH_OVERFLOW"] if len(gate.get("return_watch", [])) + incoming > cap else []


def pointer_state_check(pointer_text, state, capsule, state_file_bytes=None, next_state_exists=False, approvals=()):
    """pointer_text: control pointer projection text. state: {'rev': int, 'sha256': str} from CURRENT_STATE.json.
    capsule: {'rev': int}. state_file_bytes: raw bytes of the state file for hash recomputation (optional).
    approvals: revisions whose required decision is recorded as approved in the system of record.
    Codes: POINTER_STALE, CAPSULE_STATE_MISMATCH, STATE_HASH_MISMATCH, POINTER_REV_MISSING, APPROVED_NOT_CONSUMED."""
    out = []
    m = _REV.search(pointer_text or "")
    if not m:
        out.append("POINTER_REV_MISSING")
    elif int(m.group(1)) != state["rev"]:
        out.append("POINTER_STALE")
    if capsule.get("rev") != state["rev"]:
        out.append("CAPSULE_STATE_MISMATCH")
    if state_file_bytes is not None and hashlib.sha256(state_file_bytes).hexdigest() != state.get("sha256"):
        out.append("STATE_HASH_MISMATCH")
    if state["rev"] in set(approvals) and not next_state_exists:
        out.append("APPROVED_NOT_CONSUMED")
    return out


def run_all(snapshot, now):
    """snapshot keys (all optional): returns[{id,text,expected_verdict,accepted,dispatch_returned}], rows, gate, watch,
    incoming, pointer{...kwargs of pointer_state_check}. Returns [(detector, subject, code)] sorted for stable replay."""
    out = []
    for r in snapshot.get("returns", ()):
        c = classify_return(r["text"])
        for code in check_return(c, r.get("expected_verdict"), r.get("accepted", False), r.get("dispatch_returned", False)):
            out.append(("return", r["id"], code))
    for rid, age in link_gaps(snapshot.get("rows", ()), now, snapshot.get("max_days", 3)):
        out.append(("link", rid, "LINK_GAP"))
    for wid, code in consume_before_link(snapshot.get("watch", ()), snapshot.get("rows", ())):
        out.append(("consume", wid, code))
    for e in snapshot.get("gate", {}).get("return_consumption", ()):
        t = snapshot.get("texts", {}).get(e["id"])
        if t is not None:
            for code in gate_record_check(e, t):
                out.append(("gate", e["id"], code))
    for code in watch_overflow(snapshot.get("gate", {}), snapshot.get("cap", 8), snapshot.get("incoming", 0)):
        out.append(("watch", "return_watch", code))
    if "pointer" in snapshot:
        for code in pointer_state_check(**snapshot["pointer"]):
            out.append(("pointer", "control_pointer", code))
    return sorted(out, key=lambda x: tuple(map(str, x)))
