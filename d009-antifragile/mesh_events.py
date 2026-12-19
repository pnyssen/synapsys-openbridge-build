"""Event source for D009 engagement. Scans a directory mirror of Mesh Queue packets (INBOX/RETURNS style
JSON), maps each to a trigger, runs idempotent admission, appends decisions to an outbox JSONL.
It never writes queue/capsule/TRACE state (Worker is the only state writer); the outbox is a *request*
the Worker may consume. Field names are a CONFIGURABLE ASSUMPTION until bound to MESH_QUEUE_CONTRACT_v2."""
import json, os, time
from engagement import Admission

PREFIX = "EXECUTOR: d009"          # addressing: anything else is data and ignored
DEFAULT_MAP = {"hot": "hot_work_object", "candidate_change": "candidate_change",
               "acceptance_distance_le_1": "acceptance_boundary", "missing_evidence": "missing_evidence",
               "material_defect": "material_defect", "corrected_return": "corrected_return",
               "failures_ge_2": "repeated_failure", "assurance_age_hours_gt": "assurance_delay"}

def classify(pkt, delay_hours=24):
    t = []
    if pkt.get("hot"): t.append("hot_work_object")
    if pkt.get("candidate_change"): t.append("candidate_change")
    if isinstance(pkt.get("acceptance_distance"), (int,float)) and pkt["acceptance_distance"] <= 1: t.append("acceptance_boundary")
    if pkt.get("missing_evidence"): t.append("missing_evidence")
    if pkt.get("material_defect"): t.append("material_defect")
    if pkt.get("supersedes"): t.append("corrected_return")
    if isinstance(pkt.get("failures"), int) and pkt["failures"] >= 2: t.append("repeated_failure")
    if isinstance(pkt.get("assurance_age_hours"), (int,float)) and pkt["assurance_age_hours"] > delay_hours: t.append("assurance_delay")
    return t

def scan(packet_dir, state_dir, outbox, budget_units, authenticated, prefix=PREFIX):
    adm = Admission(state_dir, budget_units); out = []
    for fn in sorted(os.listdir(packet_dir)):
        if not fn.endswith(".json"): continue
        try:
            with open(os.path.join(packet_dir, fn), "rb") as f: pkt = json.loads(f.read())
            if not isinstance(pkt, dict): raise ValueError("not an object")
        except Exception as e:                      # one bad packet never stops the batch
            out.append(dict(packet=fn, decision="SKIP_MALFORMED", detail=str(e)[:80])); continue
        if not str(pkt.get("goal","")).startswith(prefix):
            out.append(dict(packet=fn, decision="IGNORED_NOT_ADDRESSED")); continue
        trig = classify(pkt) or []
        if not trig: out.append(dict(packet=fn, decision="NO_TRIGGER")); continue
        for t in trig:
            d = adm.admit({"trigger": t}, authenticated, {"work_object": pkt.get("work_object"),
                          "evidence_pins": pkt.get("evidence_pins")})
            out.append(dict(packet=fn, trigger=t, decision=d))
    with open(outbox, "a") as f:
        for r in out: f.write(json.dumps(dict(r, ts=time.time()), sort_keys=True)+"\n")
    return out
