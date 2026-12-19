"""SEAT INTAKE CHECKER (CANDIDATE, offline-tested; NOT installed, NOT released, NOT accepted).
Wraps the existing EXEC-GATE-V1 (execution_gate.py, sha256 pinned below; NOT modified) and adds the checks the gate
does not make: per-step backing, completeness (RETURN_END), stop-early detection with a resume point, one ledger block,
extra stop vocabulary (INCOMPLETE/UNVERIFIED/PARTIAL dispositions, bare NOT_RUN, lower-case 'not retrieved'/'not filed').
Pure stdlib, deterministic.  Usage: python3 -I seat_intake.py <return.txt> --steps 0,1,2a,3 [--decision]
Return format SRF-V1:
  STEP <id> | DONE|PARTIAL|NOT_RUN|FAILED | text [dep=<id>]      (a table row  | T1 | NOT_RUN | ...  also parses)
  one ```attempt-ledger {json}``` block; entries may add  "step":"<id>"  and  "class":"NON_TRANSIENT"
  last non-empty line: RETURN_END steps_done=<n> steps_total=<N> stopped_at=<none|id>
Verdict: accepted (final), or accepted=False with codes; resume_from names the first missing step."""
import hashlib, importlib.util, json, os, re, sys

GATE_SHA256 = "7eb340c3df88a6932ba78e2a482c6846675dabfdffee23129e5f015eccdd37a3"

def load_gate(path=None):
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "execution_gate.py")
    raw = open(path, "rb").read()
    if hashlib.sha256(raw).hexdigest() != GATE_SHA256:
        raise RuntimeError("GATE_HASH_MISMATCH")
    spec = importlib.util.spec_from_file_location("execution_gate_pinned", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

STEP_LINE = re.compile(r"^\s*\|?\s*(?:STEP\s+)?([A-Za-z]?\d+[a-z]?)\s*\|\s*(DONE|PARTIAL|NOT_RUN|FAILED)\b(.*)$", re.M)
DEP = re.compile(r"\bdep=([A-Za-z]?\d+[a-z]?)\b")
END = re.compile(r"^RETURN_END steps_done=(\d+) steps_total=(\d+) stopped_at=(\S+)\s*$")
DISPOSITION = re.compile(r"^\s*(?:\*\*)?(?:D009 )?(?:Disposition|Status|Result)(?:\*\*)?\s*:\s*(?:\*\*)?(INCOMPLETE|UNVERIFIED|PARTIAL)\b", re.M)
EXTRA_STOP = re.compile(r"\bnot (?:been )?(?:retrieved|filed)\b|\bcould not be (?:retrieved|filed|read)\b|\bno connector (?:blocker|failure)\b", re.I)
NOT_RUN_TOKEN = re.compile(r"(?<![A-Za-z_])NOT_RUN(?![A-Za-z_])")
BLOCKS = re.compile(r"```attempt-ledger\s*\n.*?\n```", re.S)

def parse_steps(text):
    out = {}
    for m in STEP_LINE.finditer(text):
        sid, st, rest = m.group(1), m.group(2), m.group(3)
        d = DEP.search(rest)
        out[sid] = {"status": st, "dep": d.group(1) if d else None}
    return out

def check_seat_return(text, expected_steps, gate=None, require_decision=False):
    g = gate or load_gate()
    v = g.check_return(text)
    codes = set(v["codes"])
    # one ledger block only (gate reads the first and ignores the rest)
    if len(BLOCKS.findall(text)) > 1:
        codes.add("MULTIPLE_LEDGER_BLOCKS")
    d, _ = g.parse_ledger(text)
    ledger = d["ledger"] if d else []
    steps = parse_steps(text)
    # extra stop vocabulary requires a ledger
    if (DISPOSITION.search(text) or EXTRA_STOP.search(text) or NOT_RUN_TOKEN.search(text)) and not ledger and not (d or {}).get("hold_basis"):
        codes.add("EXTRA_STOP_WITHOUT_LEDGER")
    # per-step backing
    alt_none = (d or {}).get("alternate_none_reason", "")
    def entries(sid):
        return [e for e in ledger if isinstance(e, dict) and str(e.get("step", "")) == sid]
    for sid, s in steps.items():
        if s["status"] in ("NOT_RUN", "FAILED", "PARTIAL"):
            if s["dep"]:
                dep = steps.get(s["dep"])
                if dep is None:
                    codes.add(f"STEP_{sid}_DEP_UNKNOWN")
                elif dep["status"] == "DONE":
                    codes.add(f"STEP_{sid}_DEP_NOT_FAILED")
                continue
            es = entries(sid)
            errs = [e for e in es if e.get("result") == "ERROR"]
            if not errs:
                codes.add(f"STEP_{sid}_NO_ERROR_ENTRY")
                continue
            prim = [e for e in errs if e.get("route") == "primary"]
            if not prim:
                codes.add(f"STEP_{sid}_NO_FAILED_PRIMARY")
            elif len(prim) < 2 and not any(e.get("class") == "NON_TRANSIENT" for e in errs):
                codes.add(f"STEP_{sid}_TRANSIENT_NOT_RETRIED")
            has_alt = any(e.get("route") == "alternate" for e in es)
            reason = alt_none.get(sid, "") if isinstance(alt_none, dict) else alt_none
            if not has_alt and not str(reason).strip():
                codes.add(f"STEP_{sid}_ALTERNATE_NOT_TRIED")
    # completeness
    resume = None
    for sid in expected_steps:
        if sid not in steps:
            codes.add(f"STEP_{sid}_MISSING")
            resume = resume or sid
    extra = [s for s in steps if s not in expected_steps]
    if extra:
        codes.add("UNEXPECTED_STEP_IDS")
    lines = [l for l in text.splitlines() if l.strip()]
    em = END.match(lines[-1]) if lines else None
    if not em:
        codes.add("NO_RETURN_END")
    else:
        done, total, stopped = int(em.group(1)), int(em.group(2)), em.group(3)
        if total != len(expected_steps):
            codes.add("RETURN_END_TOTAL_MISMATCH")
        if done != sum(1 for s in steps.values() if s["status"] == "DONE"):
            codes.add("RETURN_END_DONE_MISMATCH")
        if stopped != "none":
            if stopped not in steps or steps[stopped]["status"] == "DONE":
                codes.add("RETURN_END_STOPPED_AT_INVALID")
            elif any(sid not in steps for sid in expected_steps):
                pass  # already reported as STEP_x_MISSING
            else:
                pass
        if stopped == "none" and resume:
            codes.add("RETURN_END_CLAIMS_COMPLETE_WITH_MISSING_STEPS")
    if require_decision and not re.search(r"^\s*DECISION:\s*(CLEAR|HOLD)\b", text, re.M):
        codes.add("NO_DECISION_LINE")
    codes = sorted(codes)
    out = {"accepted": not codes, "codes": codes, "resume_from": resume,
           "steps_seen": len(steps), "gate_codes": v["codes"], "ledger_entries": len(ledger)}
    if not out["accepted"] and resume:
        out["disposition"] = "PARTIAL_KEEP"  # keep as partial evidence; do not consume as final; resume at resume_from
    elif not out["accepted"]:
        out["disposition"] = "REJECT"
    else:
        out["disposition"] = "ACCEPT_FINAL"
    return out

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--steps", required=True); ap.add_argument("--decision", action="store_true")
    a = ap.parse_args()
    r = check_seat_return(open(a.file, encoding="utf-8").read(), a.steps.split(","), require_decision=a.decision)
    print(json.dumps(r, indent=1)); sys.exit(0 if r["accepted"] else 2)
