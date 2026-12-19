"""Route transport failure records (learning.jsonl) into the EXISTING Evolve learning register as a delta
(no second register). Never edits the register file itself.

Correction after independent D009 review (T18; rerun SUPPLEMENT04: receipt identity): a defect is created as PENDING (executed=false, result=not_run,
status=candidate). Retest evidence is attached ONLY from a retest that actually executed for that same
(control, mechanism) key, via run_retest(); nothing is ever hard-coded as pass. A failed retest is recorded as
fail and the defect stays candidate. A retest result for a different key is never applied. A receipt is applied only if its binding equals the exact
failure events, Work Objects, corrected-artifact sha256 and executed case of the defect AND it ran after the last of those
events; a stale receipt from another incident (even with the same control and mechanism) leaves the defect pending."""
import hashlib, hmac, json, os, re, socket, subprocess, time
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def key_of(control, mechanism): return "%s|%s" % (control, mechanism)

def binding_of(events, work_objects, artifact_sha256, case):
    """The exact identity a retest receipt is valid for: the failure events, their Work Objects, the corrected artifact
    and the executed case. A receipt is never reusable for any other combination."""
    return {"events": sorted(events), "work_objects": sorted(work_objects), "artifact_sha256": artifact_sha256, "case": case}

def events_for(jsonl_text, control, mechanism):
    """Event ids and Work Objects of the failure group, from the same records build_delta reads."""
    ev, wo = [], set()
    for line in jsonl_text.splitlines():
        if not line.strip(): continue
        r = json.loads(line)
        if (r["failed_control"], r["failure_mechanism"]) == (control, mechanism):
            if r.get("event_id"): ev.append(r["event_id"])
            wo.add(r.get("work_object", ""))
    return ev, wo

def _mac(rt, key):
    body = {k: v for k, v in rt.items() if k not in ("mac", "output_tail")}
    return hmac.new(key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()

def attest(receipt, key):
    """Executor-side: seal a receipt with the executor key (custody: D007/credential owner, never the packet or the caller)."""
    return dict(receipt, mac=_mac(receipt, key))

def run_retest(key, argv, cwd=None, env=None, timeout=600, binding=None, candidate_tree_id=None, signing_key=None):
    """Execute the regression command now and return the raw result bound to `key`, `binding` and the exact candidate identity.
    With signing_key the receipt is sealed by the executor; a receipt without a valid seal is never applied by build_delta."""
    t0 = time.time()
    r = subprocess.run(argv, capture_output=True, cwd=cwd, env=env, timeout=timeout)
    t1 = time.time()
    out = r.stdout + b"\n--stderr--\n" + r.stderr
    rt = {"key": key, "binding": binding, "candidate_tree_id": candidate_tree_id, "executed_at": t0, "started_at": t0, "ended_at": t1,
          "executed": True, "result": "pass" if r.returncode == 0 else "fail",
          "command": " ".join(argv), "exit_code": r.returncode, "seconds": round(t1 - t0, 3),
          "executor": {"host": socket.gethostname(), "uid": os.getuid(), "pid": os.getpid()},
          "output_sha256": hashlib.sha256(out).hexdigest(), "output_tail": out.decode(errors="replace")[-400:]}
    return attest(rt, signing_key) if signing_key else rt

def verify_receipt(rt, key, key_name, candidate_tree_id, binding, last_event_ts, now):
    """Independent verification of a receipt. Returns a list of reasons it must NOT be applied (empty = acceptable).
    Caller-supplied assertions alone are insufficient: the seal, candidate identity, failure binding, chronology and
    result consistency must all verify."""
    p = []
    if not isinstance(rt, dict): return ["NOT_A_RECEIPT"]
    if not key: return ["NO_VERIFICATION_KEY"]
    if not rt.get("mac") or not hmac.compare_digest(str(rt["mac"]), _mac(rt, key)): p.append("SEAL_INVALID_OR_MISSING")
    if rt.get("executed") is not True: p.append("NOT_EXECUTED")
    if rt.get("key") != key_name: p.append("KEY_MISMATCH")
    if not candidate_tree_id or rt.get("candidate_tree_id") != candidate_tree_id: p.append("CANDIDATE_IDENTITY_MISMATCH")
    if rt.get("binding") != binding: p.append("FAILURE_BINDING_MISMATCH")
    s, e = rt.get("started_at"), rt.get("ended_at")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (s, e)): p.append("CHRONOLOGY_MISSING")
    else:
        if not (s <= e): p.append("CHRONOLOGY_ENDS_BEFORE_START")
        if s < last_event_ts: p.append("EXECUTED_BEFORE_LAST_FAILURE_EVENT")
        if e > now + 5: p.append("EXECUTED_IN_THE_FUTURE")
        if isinstance(rt.get("seconds"), (int, float)) and abs((e - s) - rt["seconds"]) > 1.0: p.append("ELAPSED_INCONSISTENT")
    ec = rt.get("exit_code")
    if not isinstance(ec, int) or isinstance(ec, bool): p.append("EXIT_CODE_MISSING")
    elif rt.get("result") != ("pass" if ec == 0 else "fail"): p.append("RESULT_INCONSISTENT_WITH_EXIT_CODE")
    if not HEX64.match(str(rt.get("output_sha256", ""))): p.append("OUTPUT_HASH_MISSING")
    if not rt.get("command") or not isinstance(rt.get("executor"), dict) or not rt["executor"].get("host"): p.append("EXECUTOR_IDENTITY_MISSING")
    return p

def build_delta(jsonl_text, base_register_sha, prior_delta_sha, next_id, evidence_key, evidence_source, owner, retests=None,
                artifact_sha256=None, case=None, receipt_key=None, candidate_tree_id=None, now=None):
    retests = retests or {}
    now = time.time() if now is None else now
    groups = {}
    for line in jsonl_text.splitlines():
        if not line.strip(): continue
        r = json.loads(line); k = (r["failed_control"], r["failure_mechanism"])
        g = groups.setdefault(k, dict(r, n=0, wos=set(), events=[], last_ts=0.0)); g["n"] += 1; g["wos"].add(r.get("work_object",""))
        g["last_ts"] = max(g["last_ts"], float(r.get("ts") or 0))
        if r.get("event_id"): g["events"].append(r["event_id"])
    defects = []
    for i, ((ctl, mech), g) in enumerate(sorted(groups.items())):
        rt = retests.get(key_of(ctl, mech))
        want = binding_of(g["events"], g["wos"], artifact_sha256, case) if (g["events"] and artifact_sha256 and case) else None
        why = ["NO_RECEIPT"] if not rt else (["NO_BINDING_INPUTS"] if want is None else verify_receipt(rt, receipt_key, key_of(ctl, mech), candidate_tree_id, want, g["last_ts"], now))
        ran = not why
        passed = ran and rt["result"] == "pass"
        if ran:
            retest = {"description": "Event-bound regression for %s (%s); events %s" % (ctl, mech, ",".join(g["events"]) or "n/a"),
                "procedure": rt["command"], "executed": True, "result": rt["result"],
                "measured": ("exit %d in %ss; output sha256 %s" % (rt["exit_code"], rt["seconds"], rt["output_sha256"])) if passed else "",
                "live_worker_run": "NOT_DEMONSTRATED"}
        else:
            retest = {"description": "Event-bound regression for %s (%s); not yet executed or receipt rejected [%s]; events %s" % (ctl, mech, ",".join(why), ",".join(g["events"]) or "n/a"),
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
