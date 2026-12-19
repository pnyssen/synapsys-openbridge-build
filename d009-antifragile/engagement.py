"""Proactive D009 engagement admission. Event -> idempotent, scoped, budget-bounded admission.
Reuses the Mesh Queue: this module only *decides and records*; it does not execute or write queue state.

Corrections after independent D009 review (T09/T15, T11; rerun SUPPLEMENT04: Work Object identity):
 - admission is atomic across processes and across stale in-memory contenders: state is re-read from disk
   and written back while holding an exclusive POSIX file lock (fcntl.flock), via fsync'd temp file + rename;
 - Context scope is checked BEFORE any state change against a trusted entitlement set supplied by the
   caller from a record that is not the packet (fail closed when none is supplied).
Not solved here (stated, not hidden): `authenticated` is still a caller-supplied boolean; budget units are
not tied to real provider spend; POSIX only."""
import fcntl, hashlib, json, os
TRIGGERS = {"hot_work_object","candidate_change","acceptance_boundary","missing_evidence",
            "material_defect","corrected_return","repeated_failure","assurance_delay"}

def _load(p):
    with open(p) as f: return json.load(f)

class Admission:
    def __init__(self, state_dir, budget_units, per_event_cost=1, entitled_contexts=None, work_object_contexts=None):
        os.makedirs(state_dir, exist_ok=True)
        self.dir = state_dir; self.p = os.path.join(state_dir, "admissions.json")
        self.lockp = os.path.join(state_dir, "admissions.lock")
        self.budget = budget_units; self.cost = per_event_cost
        self.entitled = None if entitled_contexts is None else frozenset(entitled_contexts)
        # Optional trusted registry {work_object_id: context}. When supplied, a Work Object must exist in it and belong
        # to the Context the packet claims; the packet cannot invent or re-home a Work Object.
        self.registry = None if work_object_contexts is None else dict(work_object_contexts)

    @property
    def d(self):                      # always fresh from disk; never a cached prestate
        return _load(self.p) if os.path.exists(self.p) else {"spent": 0, "ids": {}}

    def _commit(self, d):
        tmp = self.p + ".tmp.%d" % os.getpid()
        with open(tmp, "w") as f:
            json.dump(d, f); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.p)
        fd = os.open(self.dir, os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)

    def admit(self, event, authenticated, scope):
        if not authenticated: return "REJECT_UNAUTHENTICATED"
        if event.get("trigger") not in TRIGGERS: return "REJECT_UNKNOWN_TRIGGER"
        if not scope or not scope.get("context") or not scope.get("work_object") or not scope.get("evidence_pins"): return "REJECT_NO_SCOPE"
        if self.entitled is None: return "REJECT_NO_RIGHTS_RECORD"          # fail closed
        if scope["context"] not in self.entitled: return "REJECT_CONTEXT_NOT_ENTITLED"
        if self.registry is not None:
            if scope["work_object"] not in self.registry: return "REJECT_WORK_OBJECT_UNKNOWN"
            if self.registry[scope["work_object"]] != scope["context"]: return "REJECT_WORK_OBJECT_CONTEXT_MISMATCH"
        # Idempotency identity = Work Object + Context + trigger + evidence. Evidence alone never identifies the event:
        # two distinct Work Objects sharing the same evidence are two admissions; the same Work Object replayed is one.
        key = hashlib.sha256(json.dumps([event["trigger"], scope["context"], scope["work_object"], sorted(scope["evidence_pins"])]).encode()).hexdigest()
        lock = os.open(self.lockp, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            d = self.d                                                       # re-read inside the lock
            if key in d["ids"]: return "DUPLICATE_NOOP"
            if d["spent"] + self.cost > self.budget: return "HELD_BUDGET"
            d["spent"] += self.cost; d["ids"][key] = event["trigger"]
            self._commit(d)
            return "ADMITTED"
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN); os.close(lock)
