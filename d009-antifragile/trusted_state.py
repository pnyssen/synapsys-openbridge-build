"""Trusted enterprise state for OPERATIONAL admission (SUPPLEMENT04 consolidated delta, weakness 1 and 4).
This module only READS raw captures of authoritative sources and refuses to call state trusted when it is missing, stale
or inconsistent. It never fabricates state: absent source => a named problem => no operational admission.
Authoritative sources (each capture file carries its own sha256 in the snapshot):
  work-object registry + Context steward/members : Odoo V20 synapsys.work.object, synapsys.context (read-only MCP)
  current revision pointer                        : WM .../STATE_CONTROL/CURRENT_STATE.json (sole writer: ChatGPT Hub / Navigator)
  capsule revision                                : MESH_QUEUE/HEALTH/QUEUE_GATE.json capsule_rev
  spend                                           : MESH_QUEUE/HEALTH/TOKEN_LEDGER.json (state UNKNOWN until a meter reading exists)
  UIQ ordinal ranks                               : MESH_QUEUE/LENS/UIQ_VIEW.json (projection, ordinal only, grants nothing)
Fixture use: tests build TrustedState.from_dict(...) and the result is labelled evidence_class FIXTURE; only a snapshot
produced by load_reads() from raw captures can be OPERATIONAL_READ, and even that proves what the source said at read time."""
import hashlib, json, os

MAX_AGE_SECONDS = 900

class TrustedState:
    def __init__(self, d, raw_sha=None, read_at=None, evidence_class="FIXTURE"):
        self.d = d; self.raw_sha = raw_sha or {}; self.read_at = read_at; self.evidence_class = evidence_class

    @classmethod
    def from_dict(cls, d, read_at=0.0): return cls(d, {}, read_at, "FIXTURE")

    @classmethod
    def load_reads(cls, folder, read_at):
        """Build from raw capture files (see evidence/trusted_reads). Missing files stay missing (None) and are reported."""
        def rd(n):
            p = os.path.join(folder, n)
            if not os.path.exists(p): return None, None
            b = open(p, "rb").read(); return json.loads(b), hashlib.sha256(b).hexdigest()
        wo, a = rd("odoo20_synapsys.work.object.json"); cx, b = rd("odoo20_synapsys.context.json")
        ptr, c = rd("sp_STATE_CONTROL_CURRENT_STATE.json"); gate, e = rd("sp_HEALTH_QUEUE_GATE_summary.json")
        led, f = rd("sp_HEALTH_TOKEN_LEDGER_summary.json"); uiq, g = rd("sp_LENS_UIQ_VIEW_summary.json")
        d = {"work_objects": None if wo is None else {r["code"]: {"context": r["context_id"][1], "status": r["status"], "eligible": r["eligible"],
                                                              "odoo_state_revision": r["state_revision"], "write_date": r["write_date"]} for r in wo["records"]},
             "contexts": None if cx is None else {r["code"]: {"steward_user": (r["steward_user_id"] or [None])[0], "members": [m for m in r["member_ids"]]} for r in cx["records"]},
             "pointer": None if ptr is None else {"work_object": ptr["work_object_id"], "revision": ptr["current_revision"], "state_sha256": ptr["state_sha256"]},
             "capsule_rev": None if gate is None else gate["capsule_rev"],
             "spend": None if led is None else {"state": "KNOWN" if led["state"] == "KNOWN" else "UNKNOWN", "remaining": None},
             "uiq": None if uiq is None else {"built_capsule": uiq["capsule_source"], "ranked_ids": uiq["ranked_ids"]}}
        raw = {n: h for n, h in (("work_object", a), ("context", b), ("pointer", c), ("gate", e), ("ledger", f), ("uiq", g)) if h}
        return cls(d, raw, read_at, "OPERATIONAL_READ")

    def problems(self, now, max_age=MAX_AGE_SECONDS):
        p = []
        if self.read_at is None or now - self.read_at > max_age or now < self.read_at: p.append("STALE_OR_UNDATED_READ")
        for k, name in (("work_objects", "NO_WORK_OBJECT_REGISTRY"), ("contexts", "NO_CONTEXT_ENTITLEMENT_RECORD"),
                        ("pointer", "NO_REVISION_POINTER"), ("capsule_rev", "NO_CAPSULE_REVISION"), ("spend", "NO_SPEND_RECORD")):
            if not self.d.get(k): p.append(name)
        return p

    # ordinal only; stale or absent UIQ is ignored, never an error and never a permission
    def uiq_rank(self, ref):
        u = self.d.get("uiq")
        if not u or u.get("built_capsule") != self.d.get("capsule_rev") or ref not in u["ranked_ids"]: return None
        return u["ranked_ids"].index(ref)

    def uiq_status(self):
        u = self.d.get("uiq")
        if not u: return "UIQ_ABSENT"
        return "UIQ_CURRENT" if u.get("built_capsule") == self.d.get("capsule_rev") else "UIQ_STALE(built %s, capsule %s)" % (u.get("built_capsule"), self.d.get("capsule_rev"))
