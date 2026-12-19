"""EXECUTION GATE (CANDIDATE, built and offline-tested; NOT installed, NOT accepted).
A return that claims a stop (NOT_RETRIEVED, UNAVAILABLE, HOLD, NOT_FILED, BOUNDARY) is REJECTED unless it carries
actual tool-attempt evidence. Pure function over the return text; stdlib only; deterministic.
Seam: call check_return(text) before a return is accepted by the intake (closed-loop engine intake or Worker consumption).
The ledger is a fenced block:  ```attempt-ledger  {json}  ```  with keys ledger (list), blocker (optional), hold_basis (optional).
ledger entry: {tool, path, attempt:int>=1, route:'primary'|'alternate', result:'OK'|'ERROR', error:str, ts:ISO-8601Z}
blocker: {ref:<0-based ledger index of an ERROR entry>, class:str, observed:str}
hold_basis (HOLD that is NOT a tool failure): {kind:'RELEASE_REQUIRED'|'AUTHORITY_REQUIRED', owner:str, effect:str}
alternate_none_reason (when no alternate route exists): str"""
import json, re
from datetime import datetime

STOP_CLAIMS = ("NOT_RETRIEVED", "UNAVAILABLE", "NOT_FILED", "HOLD", "BOUNDARY")
RETRIEVAL_STOPS = ("NOT_RETRIEVED", "UNAVAILABLE")
NO_BLOCKER_PHRASES = re.compile(r"no (observed |external |connector )?(connector )?(failure|blocker)|no connector failure|no blocker (was )?(observed|established)|not (a )?(connector|sharepoint) (failure|blocker)", re.I)
VAGUE_REASONS = re.compile(r"^\s*(incomplete( review)?|not (yet )?(done|finished|complete)|remaining (work|action)|pending|todo|unfinished)\W*$", re.I)
BLOCK = re.compile(r"```attempt-ledger\s*\n(.*?)\n```", re.S)

def _ts(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return None

IMPLICIT = re.compile(r"\b(cannot|can't|can not|could not|couldn't|unable to|failed to|not able to)\s+(retrieve|read|access|fetch|reach|file|write|open)\b|\b(reporting|report) (a )?boundary\b|\b(is|are|was|were) (currently )?(unavailable|inaccessible)\b", re.I)

def claims(text):
    """Stop claims made as status tokens: a token on its own, or after 'status:'/'disposition:'/'result:' or bold/heading."""
    found = set()
    for tok in STOP_CLAIMS:
        if re.search(r"(?<![A-Za-z_])" + tok + r"(?![A-Za-z_])", text):
            found.add(tok)
    if IMPLICIT.search(text):
        found.add("UNAVAILABLE")  # a stop stated in prose is gated like the token
    return sorted(found)

def parse_ledger(text):
    m = BLOCK.search(text)
    if not m:
        return None, "NO_LEDGER_BLOCK"
    try:
        d = json.loads(m.group(1))
    except Exception as e:
        return None, "LEDGER_NOT_JSON"
    if not isinstance(d, dict) or not isinstance(d.get("ledger"), list):
        return None, "LEDGER_SHAPE"
    return d, None

def _ledger_defects(ledger):
    codes, last = [], {}
    prev_ts = None
    for i, e in enumerate(ledger):
        if not isinstance(e, dict):
            codes.append(f"ENTRY_{i}_NOT_OBJECT"); continue
        for k in ("tool", "path", "attempt", "route", "result", "ts"):
            if k not in e or e[k] in (None, ""):
                codes.append(f"ENTRY_{i}_MISSING_{k.upper()}")
        if e.get("route") not in ("primary", "alternate"):
            codes.append(f"ENTRY_{i}_BAD_ROUTE")
        if e.get("result") not in ("OK", "ERROR"):
            codes.append(f"ENTRY_{i}_BAD_RESULT")
        elif e.get("result") == "ERROR" and not str(e.get("error", "")).strip():
            codes.append(f"ENTRY_{i}_ERROR_WITHOUT_TEXT")
        if not isinstance(e.get("attempt"), int) or isinstance(e.get("attempt"), bool) or e.get("attempt", 0) < 1:
            codes.append(f"ENTRY_{i}_BAD_ATTEMPT")
        else:
            key = (e.get("tool"), e.get("path"))
            if e["attempt"] != last.get(key, 0) + 1:
                codes.append(f"ENTRY_{i}_ATTEMPT_SEQUENCE")
            last[key] = e["attempt"]
        t = _ts(e.get("ts", ""))
        if t is None:
            codes.append(f"ENTRY_{i}_BAD_TS")
        else:
            if prev_ts and t < prev_ts:
                codes.append(f"ENTRY_{i}_TS_REGRESSION")
            prev_ts = t
    return codes

def check_return(text):
    cl = claims(text)
    v = {"accepted": True, "claims": cl, "codes": [], "attempts": 0, "errors": 0}
    if not cl:
        return v  # no stop claim: gate not triggered
    reject = v["codes"]
    d, err = parse_ledger(text)
    ledger = d["ledger"] if d else []
    if err:
        reject.append(err)
    reject += _ledger_defects(ledger)
    v["attempts"] = len(ledger)
    errs = [(i, e) for i, e in enumerate(ledger) if isinstance(e, dict) and e.get("result") == "ERROR"]
    v["errors"] = len(errs)
    hold_basis = (d or {}).get("hold_basis")
    non_tool_hold = (cl == ["HOLD"] and isinstance(hold_basis, dict) and hold_basis.get("kind") in ("RELEASE_REQUIRED", "AUTHORITY_REQUIRED")
                     and str(hold_basis.get("owner", "")).strip() and str(hold_basis.get("effect", "")).strip())
    if "HOLD" in cl and not non_tool_hold and not ledger:
        reject.append("HOLD_WITHOUT_ATTEMPTS")
    if any(c in RETRIEVAL_STOPS for c in cl) or ("BOUNDARY" in cl):
        if not ledger:
            reject.append("STOP_WITHOUT_ATTEMPTS")
        else:
            prim = [e for _, e in errs if e.get("route") == "primary"]
            alt = [e for e in ledger if isinstance(e, dict) and e.get("route") == "alternate"]
            if not prim:
                reject.append("NO_FAILED_PRIMARY_ATTEMPT")
            elif len(prim) < 2 and not (d or {}).get("blocker", {}).get("class") == "NON_TRANSIENT":
                reject.append("TRANSIENT_NOT_RETRIED")
            if not alt and not str((d or {}).get("alternate_none_reason", "")).strip():
                reject.append("ALTERNATE_ROUTE_NOT_TRIED")
            if ledger and any(isinstance(e, dict) and e.get("result") == "OK" for e in ledger) and not errs:
                reject.append("RETRIEVAL_STOP_CLAIMED_BUT_ALL_ATTEMPTS_OK")
    if "NOT_FILED" in cl:
        b = (d or {}).get("blocker")
        ok = False
        if not isinstance(b, dict):
            reject.append("NOT_FILED_WITHOUT_BLOCKER")
        else:
            ref = b.get("ref")
            if not isinstance(ref, int) or isinstance(ref, bool) or not (0 <= ref < len(ledger)) or not isinstance(ledger[ref], dict) or ledger[ref].get("result") != "ERROR":
                reject.append("BLOCKER_NOT_BACKED_BY_ERROR_ENTRY")
            elif VAGUE_REASONS.match(str(b.get("observed", ""))) or not str(b.get("observed", "")).strip():
                reject.append("BLOCKER_REASON_VAGUE")
            else:
                ok = True
        if not ok and NO_BLOCKER_PHRASES.search(text):
            reject.append("PREMATURE_STOP_NO_BLOCKER")
    elif cl and NO_BLOCKER_PHRASES.search(text) and not non_tool_hold and any(c in ("HOLD", "BOUNDARY") for c in cl) and not errs:
        reject.append("PREMATURE_STOP_NO_BLOCKER")
    v["codes"] = sorted(set(reject))
    v["accepted"] = not v["codes"]
    return v

if __name__ == "__main__":
    import sys
    r = check_return(open(sys.argv[1], encoding="utf-8").read())
    print(json.dumps(r, indent=1)); sys.exit(0 if r["accepted"] else 2)
