"""CAS-RECOVERY-TX-002 pointer-only recovery (rebound to existing STATE_v57). Offline reference implementation.
Exactly one conditional (IF-MATCH) write to CURRENT_STATE.json. No successor create, overwrite, PPV or other write.
Transport is injected; the tool never holds credentials."""
import json, hashlib

WO = "WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001"
SC = "05_AI_RETURNS_HASHED/%s/STATE_CONTROL/" % WO
POINTER_PATH = SC + "CURRENT_STATE.json"
V56_PATH, V57_PATH, V58_PATH = SC + "STATE_v56.json", SC + "STATE_v57.json", SC + "STATE_v58.json"
FROZEN = dict(
    transaction_id="CAS-RECOVERY-TX-002",
    controller_id="ChatGPT Hub / Navigator",
    expected_revision=56,
    pointer_prestate_raw_sha256="049eda7c92eb7c672b0fdd6d1237a25f1022452d026fe42abde513f1bfbe2b7e",
    pointer_prestate_bytes=1025,
    predecessor_state_sha256="d2de2edbaece0f780ea603a5acf6dc21b54c56cb5bb589c1f01118dc9c09b269",
    v57_raw_sha256="03c4ac52a77797788ea11485a39f52ff2f964df3d74d5bb9ccdbdb6dbad41a73",
    v57_bytes=16054,
    v57_canonical_sha256="6030365a2e6959f5b7d117b9f142d7ba359b0105da28cedbc6f302798d3acace",
    authority_reference="STEWARD_D001_CAS_RECOVERY_TX002_REV56_PRESTATE_AUTHORITY_V1",
)
# keys the successor pointer may add/change relative to the prestate; anything else is a defect
ALLOWED_CHANGED = {"current_revision", "state_path", "state_sha256", "expected_return", "updated_at",
                   "previous_pointer", "reconciliation_reference", "advanced_by", "hash_algorithm",
                   "state_commit_protocol", "state_seal_status", "last_transaction_id", "last_authority_reference", "recovery_binding"}

def raw_sha(b): return hashlib.sha256(b).hexdigest()
def canon_sha(text): return hashlib.sha256(json.dumps(json.loads(text), separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
def dump_pointer(o): return json.dumps(o, indent=2, ensure_ascii=False) + "\n"   # == JSON.stringify(o,null,2)+'\n'

def build_successor_pointer(pre_raw, v57_text, now, c=FROZEN):
    pre = json.loads(pre_raw.decode()); s = json.loads(v57_text)
    exp_ret = ((s.get("expected_return") or {}).get("return_id") if isinstance(s.get("expected_return"), dict) else None) \
              or (s.get("next_action") or {}).get("expected_return") or "UNRESOLVED"
    new = dict(pre)
    new.update(current_revision=57, state_path=V57_PATH, state_sha256=c["v57_canonical_sha256"], expected_return=exp_ret,
               updated_at=now,
               previous_pointer={"current_revision": 56, "state_sha256": c["predecessor_state_sha256"],
                                 "pointer_file_sha256": c["pointer_prestate_raw_sha256"]},
               reconciliation_reference=V57_PATH,
               advanced_by="ChatGPT Hub / Navigator via CAS-RECOVERY-TX-002 pointer-only recovery rebound to existing STATE_v57 raw 03c4ac52a77797788ea11485a39f52ff2f964df3d74d5bb9ccdbdb6dbad41a73")
    new.update(hash_algorithm="SHA256_CANONICAL_JSON_V1", state_commit_protocol="LEGACY_UNSEALED_REBOUND", state_seal_status="V57_EXISTING_UNSEALED_NOT_SEALED_BY_THIS_RECOVERY",
               last_transaction_id=c["transaction_id"], last_authority_reference=c["authority_reference"],
               recovery_binding="REBOUND_EXISTING_UNSEALED_STATE_v57__PREDECESSOR_BOUND_BY_reconciliation_history.predecessor_sha256")
    return new

def preflight(c, caller, pointer_raw, etag, v56_raw, v57_raw, v58_status, v57_versions):
    """c = FROZEN. Returns (PASS|CONFLICT|ALREADY_EXECUTED, reasons)."""
    r = []
    if caller != c["controller_id"]: r.append("CALLER_NOT_SOLE_WRITER")
    try: ptr = json.loads(pointer_raw.decode()); 
    except Exception: return "CONFLICT", ["POINTER_JSON_INVALID"]
    try: v57 = json.loads(v57_raw.decode())
    except Exception: v57 = None; r.append("V57_JSON_INVALID")
    v57_ok = raw_sha(v57_raw) == c["v57_raw_sha256"] and len(v57_raw) == c["v57_bytes"]
    # replay: pointer already at rebound target and v57 intact -> no write
    if ptr.get("current_revision") == 57 and ptr.get("state_sha256") == c["v57_canonical_sha256"] \
       and ptr.get("last_transaction_id") == c["transaction_id"] and v57_ok and ptr.get("state_path") == V57_PATH:
        return "ALREADY_EXECUTED", []
    if raw_sha(pointer_raw) != c["pointer_prestate_raw_sha256"]: r.append("POINTER_PRESTATE_SHA_MISMATCH")
    if len(pointer_raw) != c["pointer_prestate_bytes"]: r.append("POINTER_PRESTATE_BYTES_MISMATCH")
    if not etag: r.append("ETAG_MISSING")
    if ptr.get("work_object_id") != WO: r.append("POINTER_WORK_OBJECT_MISMATCH")
    if ptr.get("current_revision") != c["expected_revision"]: r.append("STALE_REVISION")
    if ptr.get("state_sha256") != c["predecessor_state_sha256"]: r.append("POINTER_STATE_SHA_MISMATCH")
    if ptr.get("state_path") != V56_PATH: r.append("POINTER_STATE_PATH_MISMATCH")
    if ptr.get("sole_writer") != c["controller_id"]: r.append("SOLE_WRITER_MISMATCH")
    if raw_sha(v56_raw) != c["predecessor_state_sha256"]: r.append("STATE_V56_RAW_SHA_MISMATCH")
    if not v57_ok: r.append("STATE_V57_BYTES_OR_SHA_MISMATCH")
    elif canon_sha(v57_raw.decode()) != c["v57_canonical_sha256"]: r.append("STATE_V57_CANONICAL_SHA_MISMATCH")
    if v57_ok and v57:
        if v57.get("work_object_id") != WO: r.append("V57_WORK_OBJECT_MISMATCH")
        if v57.get("state_revision") != 57 or v57.get("consumed_state_revision") != 56: r.append("V57_REVISION_BINDING_MISMATCH")
        if (v57.get("reconciliation_history") or {}).get("predecessor_sha256") != c["predecessor_state_sha256"]: r.append("V57_PREDECESSOR_BINDING_MISMATCH")
        if v57.get("sole_writer_lane") != c["controller_id"]: r.append("V57_WRITER_MISMATCH")
    if v58_status != 404: r.append("STATE_V58_EXISTS")
    if v57_versions != 1: r.append("STATE_V57_NOT_SINGLE_VERSION")
    return ("CONFLICT" if r else "PASS"), r

def execute(t, caller, now, c=FROZEN):
    """t: transport with read(path)->(bytes|None,etag), status(path)->int, versions(path)->int,
    put_if_match(path,etag,body)->int  (the ONLY mutating call). Returns receipt dict."""
    ptr_raw, etag = t.read(POINTER_PATH); v56_raw, _ = t.read(V56_PATH); v57_raw, _ = t.read(V57_PATH)
    verdict, reasons = preflight(c, caller, ptr_raw, etag, v56_raw or b"", v57_raw or b"", t.status(V58_PATH), t.versions(V57_PATH))
    rec = dict(transaction_id=c["transaction_id"], pointer_path=POINTER_PATH, state_path=V57_PATH, preflight=verdict,
               conflict_reasons=reasons, mutation_performed=False, writes_attempted=0, successor_created=False)
    if verdict == "ALREADY_EXECUTED": rec["status"] = "ALREADY_EXECUTED_READBACK_CONFIRMED"; return rec
    if verdict != "PASS": rec["status"] = "POINTER_RECOVERY_CONFLICT"; return rec
    body = dump_pointer(build_successor_pointer(ptr_raw, v57_raw.decode(), now, c)).encode()
    rec.update(writes_attempted=1, new_pointer_bytes=len(body), new_pointer_raw_sha256=raw_sha(body), etag_used=etag)
    status = t.put_if_match(POINTER_PATH, etag, body)
    rb, _ = t.read(POINTER_PATH)
    exact = rb == body
    ok2xx = isinstance(status, int) and 200 <= status < 300
    rec.update(cas_status_code=status, pointer_readback_exact=exact, readback_sha256=raw_sha(rb or b""))
    if ok2xx and exact: rec.update(status="POINTER_ONLY_RECOVERY_PASS", mutation_performed=True)
    else:
        rec["status"] = "CAS_CONFLICT"; rec["mutation_performed"] = None if exact else False
        rec["conflict_reason"] = ("CAS_HTTP_STATUS_MISSING" if not isinstance(status, int) else "CAS_IF_MATCH_CONFLICT" if status == 412
                                  else "CAS_AUTHENTICATION_FAILED" if status in (401, 403) else "CAS_HTTP_NON_SUCCESS" if not ok2xx
                                  else "CAS_POINTER_READBACK_MISMATCH")
        rec["reconciliation_required"] = (not ok2xx and exact) or (ok2xx and not exact)
    return rec

def rollback(t, etag_now, rollback_authority_sha256, prestate_bytes):
    """Pointer-only rollback to the exact prestate bytes. Never automatic: requires a separately valid
    Steward rollback authority (64-hex sha of the filed receipt) and the exact prestate bytes."""
    if not (isinstance(rollback_authority_sha256, str) and len(rollback_authority_sha256) == 64): return {"status": "ROLLBACK_REFUSED_NO_AUTHORITY"}
    if raw_sha(prestate_bytes) != FROZEN["pointer_prestate_raw_sha256"]: return {"status": "ROLLBACK_REFUSED_PRESTATE_BYTES_MISMATCH"}
    s = t.put_if_match(POINTER_PATH, etag_now, prestate_bytes); rb, _ = t.read(POINTER_PATH)
    ok = isinstance(s, int) and 200 <= s < 300 and rb == prestate_bytes
    return {"status": "ROLLBACK_PASS" if ok else "ROLLBACK_FAIL", "cas_status_code": s, "readback_sha256": raw_sha(rb or b"")}
