"""Proactive D009 engagement admission. Event -> idempotent, scoped, budget-bounded admission.
Reuses the Mesh Queue: this module only *decides and records*; it does not execute or write queue state.

Corrections after independent D009 review (T09/T15, T11; rerun SUPPLEMENT04: Work Object identity):
 - admission is atomic across processes and across stale in-memory contenders: state is re-read from disk
   and written back while holding an exclusive POSIX file lock (fcntl.flock), via fsync'd temp file + rename;
 - Context scope is checked BEFORE any state change against a trusted entitlement set supplied by the
   caller from a record that is not the packet (fail closed when none is supplied).
Not solved here (stated, not hidden): `authenticated` is still a caller-supplied boolean; budget units are
not tied to real provider spend; POSIX only."""
import fcntl, hashlib, hmac, json, os, time
TRIGGERS = {"hot_work_object","candidate_change","acceptance_boundary","missing_evidence",
            "material_defect","corrected_return","repeated_failure","assurance_delay"}

# CANDIDATE proportional-assurance aperture (SUPPLEMENT04 correction, T14/T15). This is NOT a governed Method: D009 owns assurance
# method, D002 develops its application, D007 releases. It exists so that units are derived from the trusted trigger tier inside the
# module, never supplied by the caller or the packet, and so that routine and material conditions are not charged equally.
APERTURE = {"hot_work_object": ("routine", 1), "candidate_change": ("routine", 1), "corrected_return": ("routine", 1),
            "assurance_delay": ("routine", 1), "missing_evidence": ("material", 3), "material_defect": ("material", 3),
            "repeated_failure": ("material", 3), "acceptance_boundary": ("material", 3)}
_ORDER = ["material_defect", "repeated_failure", "acceptance_boundary", "missing_evidence", "hot_work_object",
          "candidate_change", "corrected_return", "assurance_delay"]

def aperture(trigger): return APERTURE.get(trigger, ("routine", 1))

def primary_trigger(triggers):
    """One admission per packet, at the highest-cost tier present (ties by fixed order). All triggers are recorded by the caller."""
    ts = [t for t in triggers if t in APERTURE]
    return sorted(ts, key=lambda t: (-APERTURE[t][1], _ORDER.index(t)))[0] if ts else None

def _load(p):
    with open(p) as f: return json.load(f)

class Admission:
    def __init__(self, state_dir, budget_units, per_event_cost=1, entitled_contexts=None, work_object_contexts=None, proportional=False, registry_required=False):
        os.makedirs(state_dir, exist_ok=True)
        self.dir = state_dir; self.p = os.path.join(state_dir, "admissions.json")
        self.lockp = os.path.join(state_dir, "admissions.lock")
        self.budget = budget_units; self.cost = per_event_cost; self.proportional = proportional
        # registry_required=True closes the optional-registry bypass: with no trusted registry supplied, admit() fails closed.
        self.registry_required = registry_required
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
        if os.environ.get("D009_FAULT") == "after_tmp": os._exit(137)    # fault injection (tests only): die between temp write and rename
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
        if self.registry is None and self.registry_required: return "REJECT_NO_WORK_OBJECT_REGISTRY"
        if self.registry is not None:
            if scope["work_object"] not in self.registry: return "REJECT_WORK_OBJECT_UNKNOWN"
            if self.registry[scope["work_object"]] != scope["context"]: return "REJECT_WORK_OBJECT_CONTEXT_MISMATCH"
        return self._core(event, scope)

    def _core(self, event, scope, cost=None):
        # Idempotency identity = Work Object + Context + trigger + evidence. Evidence alone never identifies the event:
        # two distinct Work Objects sharing the same evidence are two admissions; the same Work Object replayed is one.
        key = hashlib.sha256(json.dumps([event["trigger"], scope["context"], scope["work_object"], sorted(scope["evidence_pins"])]).encode()).hexdigest()
        c = aperture(event["trigger"])[1] if (cost is None and self.proportional) else (self.cost if cost is None else cost)
        lock = os.open(self.lockp, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            d = self.d                                                       # re-read inside the lock
            if key in d["ids"]: return "DUPLICATE_NOOP"
            actual = sum(v["amount"] for v in d.get("actual", {}).values())
            if d["spent"] + c > self.budget or actual + c > self.budget: return "HELD_BUDGET"
            d["spent"] += c; d["ids"][key] = event["trigger"]
            self._commit(d)
            return "ADMITTED"
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN); os.close(lock)

    # ---- operational path (SUPPLEMENT04 consolidated delta) -------------------------------------------------------------
    def record_actual(self, key, amount, source):
        """Record ACTUAL expenditure for an admitted key (append-only per key). Admission is then bound by actual spend,
        not only by the count of admissions. source must name the meter/record the amount was read from."""
        if not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount < 0 or not source: return "REJECT_BAD_ACTUAL"
        lock = os.open(self.lockp, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX); d = self.d
            if key not in d["ids"]: return "REJECT_UNKNOWN_KEY"
            a = d.setdefault("actual", {})
            if key in a: return "DUPLICATE_NOOP"
            a[key] = {"amount": amount, "source": source, "at": time.time()}; self._commit(d); return "RECORDED"
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN); os.close(lock)

    def admit_operational(self, event, auth_token, scope, trusted, now, key_env="D009_ENGAGEMENT_KEY", ttl=600):
        """Operational admission. Never ADMITTED_OPERATIONAL unless ALL hold, each from trusted state and not from the packet:
        authenticated (signed token), trusted state present/fresh, Work Object in the registry and eligible, packet Context
        equals the registry Context, the actor is the Context steward or a member, the packet's revision equals the revision
        pointer (and the registry revision, if the registry carries one), spend is KNOWN, actual spend allows it, and a
        protected release class carries a D007 release reference. Missing trusted state => rejection, never a downgrade."""
        why = trusted.problems(now) if trusted is not None else ["NO_TRUSTED_STATE"]
        key = os.environ.get(key_env)
        if not key: return "REJECT_NO_AUTH_KEY"
        a = verify_token(auth_token, key.encode(), now, ttl)
        if a is None: return "REJECT_UNAUTHENTICATED"
        if why: return "REJECT_NO_TRUSTED_STATE:" + why[0]
        D = trusted.d; sc = scope or {}
        if event.get("trigger") not in TRIGGERS: return "REJECT_UNKNOWN_TRIGGER"
        if not sc.get("context") or not sc.get("work_object") or not sc.get("evidence_pins"): return "REJECT_NO_SCOPE"
        if (a["work_object"], a["state_revision"], a["packet_id"]) != (sc["work_object"], sc.get("state_revision"), sc.get("packet_id")): return "REJECT_TOKEN_SCOPE_MISMATCH"
        wo = D["work_objects"].get(sc["work_object"])
        if wo is None: return "REJECT_WORK_OBJECT_UNKNOWN"
        if wo["status"] != "open" or not wo["eligible"]: return "REJECT_WORK_OBJECT_NOT_ELIGIBLE"
        if wo["context"] != sc["context"]: return "REJECT_WORK_OBJECT_CONTEXT_MISMATCH"
        cx = D["contexts"].get(sc["context"])
        actor = a["actor_user"]
        if cx is None or not isinstance(actor, int) or isinstance(actor, bool) or actor not in [u for u in ([cx["steward_user"]] + list(cx["members"])) if u is not None]: return "REJECT_ACTOR_NOT_ENTITLED"
        ptr = D["pointer"]
        if ptr["work_object"] == sc["work_object"]:
            if sc.get("state_revision") != ptr["revision"] or sc.get("state_sha256") != ptr["state_sha256"]: return "REJECT_STALE_REVISION"
        elif sc.get("state_revision") is None: return "REJECT_NO_REVISION"
        if wo["odoo_state_revision"] not in (0, None) and wo["odoo_state_revision"] != sc.get("state_revision"): return "REJECT_REVISION_CONFLICT"
        if D["spend"]["state"] != "KNOWN": return "HELD_SPEND_UNKNOWN"
        rc = sc.get("release_class", "RC-00")
        if rc != "RC-00" and not (sc.get("d007_release_ref") or {}).get("sha256"): return "HELD_NEEDS_D007_RELEASE"
        r = self._core(event, {"context": sc["context"], "work_object": sc["work_object"], "evidence_pins": sc["evidence_pins"]},
                       cost=aperture(event["trigger"])[1])                   # units come from the aperture, never from the caller or packet
        return "ADMITTED_OPERATIONAL" if r == "ADMITTED" else r

def sign_token(key, packet_id, actor_user, work_object, state_revision, issued_at):
    body = {"packet_id": packet_id, "actor_user": actor_user, "work_object": work_object, "state_revision": state_revision, "issued_at": issued_at}
    mac = hmac.new(key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()
    return dict(body, mac=mac)

def verify_token(tok, key, now, ttl):
    if not isinstance(tok, dict) or "mac" not in tok: return None
    body = {k: v for k, v in tok.items() if k != "mac"}
    want = hmac.new(key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(want, str(tok["mac"])): return None
    if not isinstance(body.get("issued_at"), (int, float)) or now - body["issued_at"] > ttl or body["issued_at"] > now + 5: return None
    return body
