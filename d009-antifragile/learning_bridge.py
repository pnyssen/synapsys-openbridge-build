"""Route transport failure records (learning.jsonl) into the EXISTING Evolve learning register as a delta
(no second register). Never edits the register file itself.

Correction after independent D009 review (T18): a defect is created as PENDING (executed=false, result=not_run,
status=candidate). Retest evidence is attached ONLY from a retest that actually executed for that same
(control, mechanism) key, via run_retest(); nothing is ever hard-coded as pass. A failed retest is recorded as
fail and the defect stays candidate. A retest result for a different key is never applied."""
import hashlib, json, subprocess, time

def key_of(control, mechanism): return "%s|%s" % (control, mechanism)

def run_retest(key, argv, cwd=None, env=None, timeout=600):
    """Execute the regression command now and return the raw result bound to `key`."""
    t0 = time.time()
    r = subprocess.run(argv, capture_output=True, cwd=cwd, env=env, timeout=timeout)
    out = r.stdout + b"\n--stderr--\n" + r.stderr
    return {"key": key, "executed": True, "result": "pass" if r.returncode == 0 else "fail",
            "command": " ".join(argv), "exit_code": r.returncode, "seconds": round(time.time() - t0, 3),
            "output_sha256": hashlib.sha256(out).hexdigest(), "output_tail": out.decode(errors="replace")[-400:]}

def build_delta(jsonl_text, base_register_sha, prior_delta_sha, next_id, evidence_key, evidence_source, owner, retests=None):
    retests = retests or {}
    groups = {}
    for line in jsonl_text.splitlines():
        if not line.strip(): continue
        r = json.loads(line); k = (r["failed_control"], r["failure_mechanism"])
        g = groups.setdefault(k, dict(r, n=0, wos=set(), events=[])); g["n"] += 1; g["wos"].add(r.get("work_object",""))
        if r.get("event_id"): g["events"].append(r["event_id"])
    defects = []
    for i, ((ctl, mech), g) in enumerate(sorted(groups.items())):
        rt = retests.get(key_of(ctl, mech))
        ran = bool(rt and rt.get("executed") is True and rt.get("key") == key_of(ctl, mech))
        passed = ran and rt["result"] == "pass"
        if ran:
            retest = {"description": "Event-bound regression for %s (%s); events %s" % (ctl, mech, ",".join(g["events"]) or "n/a"),
                "procedure": rt["command"], "executed": True, "result": rt["result"],
                "measured": ("exit %d in %ss; output sha256 %s" % (rt["exit_code"], rt["seconds"], rt["output_sha256"])) if passed else "",
                "live_worker_run": "NOT_DEMONSTRATED"}
        else:
            retest = {"description": "Event-bound regression for %s (%s); not yet executed; events %s" % (ctl, mech, ",".join(g["events"]) or "n/a"),
                "procedure": g.get("regression_test") or "UNWRITTEN: no regression test named for this mechanism",
                "executed": False, "result": "not_run", "measured": "", "live_worker_run": "NOT_DEMONSTRATED"}
        defects.append({
            "id": "LD-%02d" % (next_id + i),
            "title": "Evidence route failure: %s (%s)" % (ctl, mech),
            "class": "IMPLEMENTATION_DEFECT" if mech == "integrity" else "UNAVAILABLE_CAPABILITY",
            "recurrence": "%d failure(s) in transport tests across %d Work Object(s)" % (g["n"], len(g["wos"])),
            "cause": g["evidence"], "owner": owner,
            "fix_candidate": "d009-antifragile evidence_transport: fallback + route demotion (route-ledger weights)",
            "original_failure_retest": retest,
            "status": "tested" if passed else "candidate", "evidence_class": "OFFLINE", "evidence": [evidence_key],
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
