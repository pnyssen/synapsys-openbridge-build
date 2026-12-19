"""Event source for D009 engagement. Scans a directory mirror of Mesh Queue packets (INBOX/RETURNS style
JSON), maps each to a trigger, runs idempotent admission, appends decisions to an outbox JSONL.
It never writes queue/capsule/TRACE state (Worker is the only state writer); the outbox is a *request*
the Worker may consume. Field names are a CONFIGURABLE ASSUMPTION until bound to MESH_QUEUE_CONTRACT_v2."""
import json, os, time
from engagement import Admission, aperture, primary_trigger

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

def scan(packet_dir, state_dir, outbox, budget_units, authenticated, prefix=PREFIX, entitled_contexts=None, work_object_contexts=None):
    adm = Admission(state_dir, budget_units, entitled_contexts=entitled_contexts, work_object_contexts=work_object_contexts); out = []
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
            d = adm.admit({"trigger": t}, authenticated, {"context": pkt.get("context") or pkt.get("work_object"), "work_object": pkt.get("work_object"),
                          "evidence_pins": pkt.get("evidence_pins")})
            out.append(dict(packet=fn, trigger=t, decision=d))
    with open(outbox, "a") as f:
        for r in out: f.write(json.dumps(dict(r, ts=time.time()), sort_keys=True)+"\n")
    return out


# ---- Contract-bound scanner (MESH_QUEUE_CONTRACT_v2 packet shape; sha256 of contract not pinned here) ----
import re
# Governed 27 verbs, transcribed 2026-12-19 from FOUNDATION_INDEX_v5 row N1 (candidate; its CSV governs if they differ;
# the contract-named source MESH_QUEUE/LENS/HANDOVER_QUEUE.json was not read). CSV forms plus true-verb forms (V1).
GOVERNED_27 = frozenset("""sense map derives_from capture validates supersedes composes instantiates parent_of
verify evidences challenged_by filter route balance requires consumes execute engage commit seize
transform compound successor_of package member_of implements_candidate""".split())
TRUE_FORMS = frozenset("derive parent challenge succeed join".split())
VERBS_DEFAULT = GOVERNED_27 | TRUE_FORMS
# Release classes ACTIVE for assurance engagement, from MESH_QUEUE/CURRENT.md: RC-00..RC-06 and RC-08 APPROVED;
# RC-07 is APPROVED-PENDING-ENFORCEMENT, not ACTIVE, so it is excluded. Anything else is an unknown class: HOLD (contract).
RELEASE_CLASSES_ACTIVE = frozenset(["RC-00","RC-01","RC-02","RC-03","RC-04","RC-05","RC-06","RC-08"])
REQUIRED = ("id","from","verb","goal","context","oba_test","sources","scope","expected_return","priority","created")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def validate_packet(p, verbs=VERBS_DEFAULT):
    """Returns list of defects. Contract: malformed packet -> Worker files HOLD; this lane only reports."""
    e = [f"missing {k}" for k in REQUIRED if k not in p]
    if e: return e
    if verbs is not None and str(p["verb"]).lower() not in {v.lower() for v in verbs}: e.append("verb not in governed 27")
    if p["priority"] not in ("NOW","WATCH"): e.append("priority not NOW|WATCH")
    if not isinstance(p["sources"], list) or not p["sources"] or any(
            not isinstance(s, dict) or not s.get("path") or not HEX64.match(str(s.get("sha256",""))) for s in p["sources"]):
        e.append("sources need path and sha256")
    if not isinstance(p["scope"], dict) or not p["scope"].get("release_class"): e.append("scope.release_class missing")
    elif p["scope"]["release_class"] not in RELEASE_CLASSES_ACTIVE: e.append("unknown or inactive release class")
    return e

def signals(p, returns, sha_lookup, now_epoch, delay_hours=24, created_epoch=None):
    """Observed signals -> triggers. returns = list of dicts {packet_id, status} read from RETURNS mirror.
    sha_lookup(path) -> sha256 or None (None = file not retrievable). Optional non-contract field 'supersedes'."""
    t = []
    if p["priority"] == "NOW": t.append("hot_work_object")
    if any(sha_lookup(s["path"]) != s["sha256"] for s in p["sources"]): t.append("missing_evidence")
    mine = [r for r in returns if r.get("packet_id") == p["id"]]
    bad = [r for r in mine if r.get("status") in ("FAIL","HOLD","PARTIAL")]
    if bad: t.append("material_defect")
    if len(bad) >= 2: t.append("repeated_failure")
    if p.get("supersedes"): t.append("corrected_return")
    if isinstance(p.get("acceptance_distance"), (int, float)) and not isinstance(p.get("acceptance_distance"), bool) \
            and p["acceptance_distance"] <= 1: t.append("acceptance_boundary")           # anticipatory: before the acceptance boundary, not after
    seen = [r.get("candidate_tree_id") for r in mine if r.get("candidate_tree_id")]
    if p.get("candidate_change") or (p.get("candidate_tree_id") and seen and seen[-1] != p["candidate_tree_id"]): t.append("candidate_change")
    if created_epoch is not None and not any(r.get("verifier") == "D009" for r in mine) \
            and (now_epoch - created_epoch) / 3600.0 > delay_hours: t.append("assurance_delay")
    return t

def discover_unaddressed(fn, p, returns, sha_lookup, now_epoch, verbs=VERBS_DEFAULT, created_epoch=None):
    """Proactive DISCOVERY (T01). A packet not addressed to this lane is still data and is never admitted, charged or acted on. If it
    is contract-valid and carries assurance triggers, an ADVISORY record names it so the Navigator/Worker can address it. Authority: none."""
    if not isinstance(p, dict) or validate_packet(p, verbs): return None
    trig = signals(p, returns, sha_lookup, now_epoch, created_epoch=created_epoch)
    if not trig: return None
    return dict(packet=fn, decision="DISCOVERED_UNADDRESSED_ADVISORY", triggers=trig, admitted=False, units=0,
                action="NAVIGATOR_OR_WORKER_MAY_ADDRESS_WITH_PREFIX", authority="none")

def work_object_id(p):
    """Work Object identity for idempotency. The handover envelope key is parent_work_object_id (CURRENT.md HANDOVER INDEX);
    if a packet carries none, fall back to the packet id (so distinct packets never collapse; an exact replay still does).
    With a trusted work_object_contexts registry the claimed id must exist there and belong to the packet's Context."""
    return p.get("work_object_id") or p.get("parent_work_object_id") or p["id"]

def scan_contract(packets, returns, sha_lookup, state_dir, outbox, budget_units, authenticated, now_epoch,
                  per_run_max=5, verbs=VERBS_DEFAULT, prefix=PREFIX, created_epochs=None, entitled_contexts=None, work_object_contexts=None, fixture_mode=False,
                  advisory_max=20, test_map=None):
    """packets: list of (filename, dict). fixture_mode=False (production default) FAILS CLOSED when no trusted Work Object registry is
    supplied (REJECT_NO_WORK_OBJECT_REGISTRY): the optional-registry bypass is closed. fixture_mode=True is for tests only, and says so. Contract rule 9: max 5 packets per run. Outputs requests only.
    Only packets that actually carry a trigger consume a run slot (an idle WATCH packet cannot displace a Hot one);
    candidates are ordered NOW before WATCH, then packet id. Governed UIQ/WA ordering is NOT bound here."""
    adm = Admission(state_dir, budget_units, entitled_contexts=entitled_contexts, work_object_contexts=work_object_contexts,
                    proportional=True, registry_required=not fixture_mode); out = []; ready = []; adv = 0
    for fn, p in packets:
        if not isinstance(p, dict) or not str(p.get("goal","")).startswith(prefix):
            a = discover_unaddressed(fn, p, returns, sha_lookup, now_epoch, verbs, (created_epochs or {}).get(p.get("id") if isinstance(p, dict) else None)) if adv < advisory_max else None
            if a: adv += 1; out.append(a)
            else: out.append(dict(packet=fn, decision="IGNORED_NOT_ADDRESSED"))
            continue
        defects = validate_packet(p, verbs)
        if defects: out.append(dict(packet=fn, decision="REPORT_MALFORMED_TO_WORKER", defects=defects)); continue
        trig = signals(p, returns, sha_lookup, now_epoch, created_epoch=(created_epochs or {}).get(p["id"]))
        if not trig: out.append(dict(packet=fn, decision="NO_TRIGGER")); continue
        ready.append((0 if p["priority"] == "NOW" else 1, str(p["id"]), fn, p, trig))
    ready.sort(key=lambda r: r[:3])
    for n, (_, _, fn, p, trig) in enumerate(ready):
        if n >= per_run_max: out.append(dict(packet=fn, decision="DEFERRED_RUN_CAP")); continue
        t = primary_trigger(trig)                                   # one decision per packet at the highest tier present
        rec = dict(packet=fn, trigger=t, triggers=sorted(trig), tier=aperture(t)[0], units=aperture(t)[1], decision=adm.admit({"trigger": t}, authenticated,
                {"context": p["context"], "work_object": work_object_id(p), "evidence_pins": [s["sha256"] for s in p["sources"]]}))
        if "candidate_change" in trig and test_map is not None:
            from affected_tests import affected
            rec["affected_tests"], rec["affected_reason"] = affected(p.get("changed_paths"), test_map)
        out.append(rec)
    with open(outbox, "a") as f:
        for r in out: f.write(json.dumps(dict(r, ts=time.time()), sort_keys=True)+"\n")
    return out

def scan_operational(packets, returns, sha_lookup, state_dir, outbox, budget_units, tokens, trusted, now_epoch,
                     per_run_max=5, verbs=VERBS_DEFAULT, prefix=PREFIX, created_epochs=None, ttl=600, advisory_max=20, test_map=None):
    """OPERATIONAL scan (SUPPLEMENT04 consolidated delta). Same addressing, validation, triggers and run cap as scan_contract, but
    admission goes through Admission.admit_operational: signed token (tokens[packet_id], issued by the credential holder), a fresh
    trusted-state read, registry Work Object, Context entitlement of the actor, revision pointer, known spend, D007 release
    reference for protected classes. No trusted state => no operational admission. UIQ is an ORDINAL tie-break only (stale or
    absent UIQ is reported and ignored). Writes only the outbox; the Worker consumes it."""
    adm = Admission(state_dir, budget_units, proportional=True); out = []; ready = []; adv = 0
    ui = trusted.uiq_status() if trusted is not None else "UIQ_ABSENT"
    for fn, p in packets:
        if not isinstance(p, dict) or not str(p.get("goal", "")).startswith(prefix):
            a = discover_unaddressed(fn, p, returns, sha_lookup, now_epoch, verbs, (created_epochs or {}).get(p.get("id") if isinstance(p, dict) else None)) if adv < advisory_max else None
            if a: adv += 1; out.append(a)
            else: out.append(dict(packet=fn, decision="IGNORED_NOT_ADDRESSED"))
            continue
        defects = validate_packet(p, verbs)
        if defects: out.append(dict(packet=fn, decision="REPORT_MALFORMED_TO_WORKER", defects=defects)); continue
        trig = signals(p, returns, sha_lookup, now_epoch, created_epoch=(created_epochs or {}).get(p["id"]))
        if not trig: out.append(dict(packet=fn, decision="NO_TRIGGER")); continue
        rank = trusted.uiq_rank(p.get("uiq_ref")) if trusted is not None else None
        ready.append((0 if p["priority"] == "NOW" else 1, 10**6 if rank is None else rank, str(p["id"]), fn, p, trig))
    ready.sort(key=lambda r: r[:3])
    for n, (_, _, _, fn, p, trig) in enumerate(ready):
        if n >= per_run_max: out.append(dict(packet=fn, decision="DEFERRED_RUN_CAP")); continue
        sc = {"context": p["context"], "work_object": work_object_id(p), "evidence_pins": [s["sha256"] for s in p["sources"]],
              "state_revision": p.get("state_revision"), "state_sha256": p.get("state_sha256"), "packet_id": p["id"],
              "release_class": p["scope"]["release_class"], "d007_release_ref": p["scope"].get("d007_release_ref")}
        t = primary_trigger(trig)
        rec = dict(packet=fn, trigger=t, triggers=sorted(trig), tier=aperture(t)[0], units=aperture(t)[1], uiq=ui,
                   decision=adm.admit_operational({"trigger": t}, tokens.get(p["id"]), sc, trusted, now_epoch, ttl=ttl))
        if "candidate_change" in trig and test_map is not None:
            from affected_tests import affected
            rec["affected_tests"], rec["affected_reason"] = affected(p.get("changed_paths"), test_map)
        out.append(rec)
    with open(outbox, "a") as f:
        for r in out: f.write(json.dumps(dict(r, ts=time.time()), sort_keys=True) + "\n")
    return out
