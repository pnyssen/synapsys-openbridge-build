"""Live return consumption and false-completion detection (SUPPLEMENT04 consolidated delta, item 5). READ-ONLY: it parses returns that were
already filed, verifies bytes and sha256 against the Worker's own return_watch / return_consumption record, and flags returns whose
completion label overstates what they establish. It writes nothing (the Worker is the only state writer) and decides nothing.
Flags (each is a reading of the return's own text, not a verdict on the underlying work):
  COMPLETION_LABEL_OVERSTATES   status says COMPLETE but the final verdict is not PASS
  VERDICT_WITHOUT_REVIEW        status NOT_REVIEWED yet a verdict line exists (a refusal recorded as an assurance verdict)
  NO_CLOSING_VERDICT            the return ends without a usable closing verdict (reviewer text '(none)' or empty)
  EXPECTED_HASH_PLACEHOLDER     a source-hash check expected an all-zero hash: the check can never match, so the control did not run
  PASS_WITHOUT_EXECUTION_STATEMENT   verdict PASS but the return never states anything was executed (static review)
  VERDICT_FIRST_LAST_DIFFER     first and last verdict lines differ"""
import hashlib, re

def parse_return(b):
    t = b.decode("utf-8", "replace"); lines = t.splitlines()
    def hdr(k):
        for l in lines[:30]:
            if l.lower().startswith(k + ":"): return l.split(":", 1)[1].strip()
    verdicts = [l.split(":", 1)[1].strip().split()[0] for l in lines if re.match(r"^verdict:\s*\S+", l, re.I)]
    after = t.split("## Reviewer text", 1)[1].strip() if "## Reviewer text" in t else None
    return {"status": hdr("status"), "verdict_first": verdicts[0] if verdicts else None, "verdict_last": verdicts[-1] if verdicts else None,
            "closing_verdict_line": bool(lines and re.match(r"^verdict:\s*\S+", lines[-1].strip(), re.I)),
            "reviewer_text_empty": after is not None and after.strip() in ("", "(none)"),
            "zero_expected_hash": bool(re.search(r"expected 0{64}\b", t)), "mentions_execution": bool(re.search(r"\bexecuted?\b[^\n]*\b[1-9]\d*\b|\bran \d+", t, re.I)),
            "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}

def false_completion(p):
    f = []
    if p["status"] and "COMPLETE" in p["status"] and p["verdict_last"] != "PASS": f.append("COMPLETION_LABEL_OVERSTATES")
    if p["status"] and "NOT_REVIEWED" in p["status"] and p["verdict_last"]: f.append("VERDICT_WITHOUT_REVIEW")
    if p["reviewer_text_empty"] or not p["closing_verdict_line"]: f.append("NO_CLOSING_VERDICT")
    if p["zero_expected_hash"]: f.append("EXPECTED_HASH_PLACEHOLDER")
    if p["verdict_last"] == "PASS" and not p["mentions_execution"]: f.append("PASS_WITHOUT_EXECUTION_STATEMENT")
    if p["verdict_first"] != p["verdict_last"]: f.append("VERDICT_FIRST_LAST_DIFFER")
    return f

def consume(watch, fetched_bytes):
    """watch = one Worker return_consumption entry {expected_return, bytes, sha256, ...}. fetched_bytes None = not retrievable (never 'absent')."""
    if fetched_bytes is None: return {"id": watch["id"], "status": "UNVERIFIED_NOT_RETRIEVED", "flags": []}
    p = parse_return(fetched_bytes)
    if (p["bytes"], p["sha256"]) != (watch["bytes"], watch["sha256"]): return {"id": watch["id"], "status": "MISMATCH", "flags": [], "observed": [p["bytes"], p["sha256"]]}
    return {"id": watch["id"], "status": "RETURN_PRESENT_VERIFIED", "verdict_first": p["verdict_first"], "verdict_last": p["verdict_last"], "report_status": p["status"], "flags": false_completion(p)}

BLOCKING = {"COMPLETION_LABEL_OVERSTATES", "VERDICT_WITHOUT_REVIEW", "NO_CLOSING_VERDICT", "EXPECTED_HASH_PLACEHOLDER",
            "PASS_WITHOUT_EXECUTION_STATEMENT", "VERDICT_FIRST_LAST_DIFFER"}

def completion_gate(c):
    """T22: a marker alone never completes anything. Maps a consume() result to a gate decision the Worker's native reader can adopt through a
    D007 CR. COMPLETE_CANDIDATE_NOT_ACCEPTANCE is the strongest answer: acceptance, release and Realisation stay with their owners."""
    if c.get("status") != "RETURN_PRESENT_VERIFIED": return {"gate": "HOLD_NOT_VERIFIED", "flags": c.get("flags", [])}
    f = [x for x in c.get("flags", []) if x in BLOCKING]
    if f or c.get("verdict_last") != "PASS": return {"gate": "HOLD_FALSE_COMPLETION", "flags": f or ["VERDICT_NOT_PASS"]}
    return {"gate": "COMPLETE_CANDIDATE_NOT_ACCEPTANCE", "flags": []}
