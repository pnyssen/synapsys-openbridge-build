"""Proactive D009 engagement admission. Event -> idempotent, scoped, budget-bounded admission.
Reuses the Mesh Queue: this module only *decides and records*; it does not execute or write queue state."""
import hashlib, json, os
def _load(p):
    with open(p) as f: return json.load(f)
def _dump(p,d):
    with open(p,"w") as f: json.dump(d,f)
TRIGGERS = {"hot_work_object","candidate_change","acceptance_boundary","missing_evidence",
            "material_defect","corrected_return","repeated_failure","assurance_delay"}

class Admission:
    def __init__(self, state_dir, budget_units, per_event_cost=1):
        self.p = os.path.join(state_dir,"admissions.json"); os.makedirs(state_dir, exist_ok=True)
        self.d = _load(self.p) if os.path.exists(self.p) else {"spent":0,"ids":{}}
        self.budget = budget_units; self.cost = per_event_cost
    def admit(self, event, authenticated, scope):
        if not authenticated: return "REJECT_UNAUTHENTICATED"
        if event.get("trigger") not in TRIGGERS: return "REJECT_UNKNOWN_TRIGGER"
        if not scope or not scope.get("work_object") or not scope.get("evidence_pins"): return "REJECT_NO_SCOPE"
        key = hashlib.sha256(json.dumps([event["trigger"],scope["work_object"],sorted(scope["evidence_pins"])]).encode()).hexdigest()
        if key in self.d["ids"]: return "DUPLICATE_NOOP"
        if self.d["spent"]+self.cost > self.budget: return "HELD_BUDGET"
        self.d["spent"] += self.cost; self.d["ids"][key] = event["trigger"]
        _dump(self.p,self.d); return "ADMITTED"
