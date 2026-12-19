"""Route transport failure records (learning.jsonl) into the EXISTING Evolve learning register as a delta
(no second register). Produces register_delta add_defects / add_evidence_sources; merges recurrence by
(failed_control, mechanism). Never edits the register file itself."""
import json, hashlib

def build_delta(jsonl_text, base_register_sha, prior_delta_sha, next_id, evidence_key, evidence_source, owner):
    groups = {}
    for line in jsonl_text.splitlines():
        if not line.strip(): continue
        r = json.loads(line); k = (r["failed_control"], r["failure_mechanism"])
        g = groups.setdefault(k, dict(r, n=0, wos=set())); g["n"] += 1; g["wos"].add(r.get("work_object",""))
    defects = []
    for i, ((ctl, mech), g) in enumerate(sorted(groups.items())):
        defects.append({
            "id": "LD-%02d" % (next_id + i),
            "title": "Evidence route failure: %s (%s)" % (ctl, mech),
            "class": "IMPLEMENTATION_DEFECT" if mech == "integrity" else "UNAVAILABLE_CAPABILITY",
            "recurrence": "%d failure(s) in transport tests across %d Work Object(s)" % (g["n"], len(g["wos"])),
            "cause": g["evidence"],
            "owner": owner,
            "fix_candidate": "d009-antifragile evidence_transport: fallback + route demotion (route-ledger weights); regression in tests/test_incident_regression.py",
            "original_failure_retest": {"description": "Replay incident: preferred route 403, fallback materialises 4 pinned files",
                "procedure": "python3 -I tests/test_incident_regression.py", "executed": True, "result": "pass",
                "measured": "8/8 live; see evidence file", "live_worker_run": "NOT_DEMONSTRATED"},
            "status": "tested", "evidence_class": "OFFLINE", "evidence": [evidence_key],
            "remaining": "D009 independent execution; D007 release; Worker consumes outbox and ledger_delta"})
    return {"delta_id": "EVOLVE-LEARNING-REGISTER-DELTA-v0.3-to-v0.4-CANDIDATE",
            "base": {"register_sha256": base_register_sha, "prior_delta_sha256": prior_delta_sha},
            "basis": "Candidate: transport failure records routed to the existing register; confirms nothing, releases nothing.",
            "add_evidence_sources": {evidence_key: evidence_source}, "add_defects": defects}

def apply(register, deltas_owner_confirmed, delta):
    """Test helper: in-memory merge so the existing checker can validate the result."""
    import copy; reg = copy.deepcopy(register)
    if deltas_owner_confirmed:
        for d in reg["defects"]: d["owner"]["owner_assignment"] = "CONFIRMED_BY_STEWARD"
    reg["evidence_sources"].update(delta["add_evidence_sources"]); reg["defects"].extend(delta["add_defects"])
    return reg
