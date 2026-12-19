"""Compact operational event record + durable append-only log (one JSON object per line)."""
import json, os, uuid, datetime
FIELDS = ["event_id","ts","session_id","capability","attempted_outcome","actual_result",
 "tool","source","identity","runtime","env","attempts","first_attempt_success",
 "failure_mechanism","failure_class","recovery_action","autonomous","exercised_mechanism",
 "fix_id","elapsed_ms","operator_effort","remaining_gap","evidence_ref","cost_usd","evidence_grade"]
RESULTS = {"SUCCESS","RECOVERED","FAILED"}
GRADES = {"OBSERVED","RECORDED","RELAYED"}  # tool output seen / filed record / relayed claim

def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def make_event(**kw):
    e = {k: None for k in FIELDS}
    e.update(event_id=uuid.uuid4().hex[:12], ts=now(), capability="wm_retrieval",
             attempts=1, operator_effort=0, evidence_grade="OBSERVED")
    unknown = set(kw) - set(FIELDS)
    if unknown: raise ValueError(f"unknown event fields: {sorted(unknown)}")
    e.update(kw)
    validate(e)
    return e

def validate(e):
    missing = [k for k in ("attempted_outcome","actual_result","tool","source","identity","evidence_grade") if not e.get(k)]
    if missing: raise ValueError(f"event missing {missing}")
    if e["actual_result"] not in RESULTS: raise ValueError("bad actual_result")
    if e["evidence_grade"] not in GRADES: raise ValueError("bad evidence_grade")
    if e["actual_result"] != "SUCCESS" or e.get("failure_mechanism"):
        if not e.get("failure_mechanism"): raise ValueError("non-clean event needs failure_mechanism")
    if e["actual_result"] != "SUCCESS" and not e.get("recovery_action"):
        raise ValueError("recovered/failed event needs recovery_action")

def append(log_path, event):
    validate(event)
    line = json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n"
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(line); f.flush(); os.fsync(f.fileno())
    return event["event_id"]

def load(log_path):
    out = []
    if not os.path.exists(log_path): return out
    with open(log_path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line: continue
            try: e = json.loads(line); validate(e)
            except Exception as ex: raise ValueError(f"{log_path}:{n}: {ex}")
            out.append(e)
    return out
