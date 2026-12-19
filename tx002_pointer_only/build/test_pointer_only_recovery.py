import json, hashlib, os, pytest
import pointer_only_recovery as P
FX = os.environ.get("TX002_FIXTURES") or os.path.join(os.path.dirname(__file__), "..", "fixtures")
def rd(n): return open(os.path.join(FX, n), "rb").read()
PRE, V57 = rd("CURRENT_STATE_rev56_prestate.json"), rd("STATE_v57.json")
NOW = "2026-12-19T14:00:00Z"

class Fake:
    """Simulated SharePoint with etag semantics. Records every mutating call."""
    def __init__(s, ptr=PRE, v57=V57, v56=b"V56", v58=False, v57_versions=1, put_status="UNSET", corrupt_readback=False, stale_after_read=False):
        s.files = {P.POINTER_PATH: ptr, P.V57_PATH: v57, P.V56_PATH: v56}
        if v58: s.files[P.V58_PATH] = b"{}"
        s.etag = '"e1"'; s.vers = v57_versions; s.puts = []; s.creates = []; s.put_status = put_status
        s.corrupt = corrupt_readback; s.stale = stale_after_read
    def read(s, p): return s.files.get(p), (s.etag if p == P.POINTER_PATH else '"x"')
    def status(s, p): return 200 if p in s.files else 404
    def versions(s, p): return s.vers
    def put_if_match(s, p, etag, body):
        s.puts.append((p, etag, body))
        if s.stale: s.etag = '"e2"'
        if etag != s.etag: return 412
        if s.put_status != "UNSET": return s.put_status
        s.files[p] = body + b"X" if s.corrupt else body; s.etag = '"e2"'; return 200

def v56fx():  # bytes whose sha equals the frozen predecessor sha cannot be forged; patch frozen consts for the fake v56
    return b"V56"
@pytest.fixture
def C(monkeypatch):
    c = dict(P.FROZEN); c["predecessor_state_sha256"] = hashlib.sha256(b"V56").hexdigest()
    return c
def pre_with(c):  # prestate pointer whose state_sha256 matches the patched predecessor
    o = json.loads(PRE); o["state_sha256"] = c["predecessor_state_sha256"]
    b = json.dumps(o, indent=2).encode() + b"\n"; return b
def mk(C, **kw):
    ptr = pre_with(C); C["pointer_prestate_raw_sha256"] = hashlib.sha256(ptr).hexdigest(); C["pointer_prestate_bytes"] = len(ptr)
    v = json.loads(V57); v["reconciliation_history"]["predecessor_sha256"] = C["predecessor_state_sha256"]
    v57 = json.dumps(v, indent=2, ensure_ascii=False).encode() + b"\n"
    C["v57_raw_sha256"] = hashlib.sha256(v57).hexdigest(); C["v57_bytes"] = len(v57); C["v57_canonical_sha256"] = P.canon_sha(v57.decode())
    return Fake(ptr=kw.pop("ptr", ptr), v57=kw.pop("v57", v57), **kw), ptr, v57

# ---- real frozen identities (no patching) ----
def test_real_fixture_identities():
    assert P.raw_sha(PRE) == P.FROZEN["pointer_prestate_raw_sha256"] and len(PRE) == 1025
    assert P.raw_sha(V57) == P.FROZEN["v57_raw_sha256"] and len(V57) == 16054
    assert P.canon_sha(V57.decode()) == P.FROZEN["v57_canonical_sha256"]
    s = json.loads(V57)
    assert s["consumed_state_revision"] == 56 and s["reconciliation_history"]["predecessor_sha256"] == P.FROZEN["predecessor_state_sha256"]

def test_real_successor_pointer_is_allowlisted_diff_only():
    new = P.build_successor_pointer(PRE, V57.decode(), NOW); old = json.loads(PRE)
    changed = {k for k in set(new) | set(old) if new.get(k) != old.get(k)}
    assert changed <= P.ALLOWED_CHANGED
    assert new["current_revision"] == 57 and new["state_sha256"] == P.FROZEN["v57_canonical_sha256"]
    assert new["state_path"] == P.V57_PATH and new["hash_algorithm"] == "SHA256_CANONICAL_JSON_V1"
    assert new["expected_return"] == "RETURN_D009_CSM_R1_HASH_BOUND_REASSURANCE_V1"
    assert new["previous_pointer"]["state_sha256"] == P.FROZEN["predecessor_state_sha256"]
    assert new["last_transaction_id"] == "CAS-RECOVERY-TX-002" and new["sole_writer"] == "ChatGPT Hub / Navigator"
    assert not any(k in new for k in ("ppv", "ppv_state", "benefit", "asset"))

def test_real_prestate_preflight_pass_with_exact_hashes():
    # v56 bytes are not in this repo; preflight with the real frozen sha must flag only the v56 bytes we cannot supply
    v, r = P.preflight(P.FROZEN, P.FROZEN["controller_id"], PRE, '"e"', b"not-v56", V57, 404, 1)
    assert r == ["STATE_V56_RAW_SHA_MISMATCH"]

# ---- full execution on patched-consistent fixtures ----
def test_happy_path_one_conditional_write(C):
    f, ptr, v57 = mk(C); rec = P.execute(f, C["controller_id"], NOW, C)
    assert rec["status"] == "POINTER_ONLY_RECOVERY_PASS" and rec["mutation_performed"] is True
    assert len(f.puts) == 1 and f.puts[0][0] == P.POINTER_PATH and f.puts[0][1] == '"e1"'
    assert rec["successor_created"] is False and f.files[P.V57_PATH] == v57 and P.V58_PATH not in f.files
    assert json.loads(f.files[P.POINTER_PATH])["current_revision"] == 57
    assert rec["pointer_readback_exact"] and rec["writes_attempted"] == 1

def test_replay_is_idempotent_no_second_write(C):
    f, *_ = mk(C); P.execute(f, C["controller_id"], NOW, C)
    r2 = P.execute(f, C["controller_id"], "2026-12-19T15:00:00Z", C)
    assert r2["status"] == "ALREADY_EXECUTED_READBACK_CONFIRMED" and len(f.puts) == 1

@pytest.mark.parametrize("name,kw,reason", [
    ("v58_exists", dict(v58=True), "STATE_V58_EXISTS"),
    ("v57_two_versions", dict(v57_versions=2), "STATE_V57_NOT_SINGLE_VERSION"),
    ("v57_bytes_changed", dict(v57=V57 + b" "), "STATE_V57_BYTES_OR_SHA_MISMATCH"),
    ("pointer_changed", dict(ptr=PRE.replace(b"56", b"55", 1)), "POINTER_PRESTATE_SHA_MISMATCH"),
])
def test_preflight_conflicts_write_nothing(C, name, kw, reason):
    f, *_ = mk(C, **kw); rec = P.execute(f, C["controller_id"], NOW, C)
    assert rec["status"] == "POINTER_RECOVERY_CONFLICT" and reason in rec["conflict_reasons"] and f.puts == []

def test_wrong_lane_writes_nothing(C):
    f, *_ = mk(C); rec = P.execute(f, "Claude Code", NOW, C)
    assert "CALLER_NOT_SOLE_WRITER" in rec["conflict_reasons"] and f.puts == []

def test_v56_bytes_changed_writes_nothing(C):
    f, *_ = mk(C); f.files[P.V56_PATH] = b"V56-tampered"; rec = P.execute(f, C["controller_id"], NOW, C)
    assert "STATE_V56_RAW_SHA_MISMATCH" in rec["conflict_reasons"] and f.puts == []

def test_stale_etag_412_fail_closed(C):
    f, *_ = mk(C, stale_after_read=True); rec = P.execute(f, C["controller_id"], NOW, C)
    assert rec["status"] == "CAS_CONFLICT" and rec["conflict_reason"] == "CAS_IF_MATCH_CONFLICT" and rec["cas_status_code"] == 412
    assert rec["mutation_performed"] is False and len(f.puts) == 1

@pytest.mark.parametrize("st,reason", [(401, "CAS_AUTHENTICATION_FAILED"), (403, "CAS_AUTHENTICATION_FAILED"), (500, "CAS_HTTP_NON_SUCCESS"), (None, "CAS_HTTP_STATUS_MISSING")])
def test_non_success_status_never_infers_success(C, st, reason):
    f, *_ = mk(C, put_status=st); rec = P.execute(f, C["controller_id"], NOW, C)
    assert rec["status"] == "CAS_CONFLICT" and rec["conflict_reason"] == reason and rec["mutation_performed"] is False

def test_2xx_but_readback_mismatch_flags_reconciliation(C):
    f, *_ = mk(C, corrupt_readback=True); rec = P.execute(f, C["controller_id"], NOW, C)
    assert rec["status"] == "CAS_CONFLICT" and rec["conflict_reason"] == "CAS_POINTER_READBACK_MISMATCH" and rec["reconciliation_required"]

def test_transport_has_no_create_and_only_pointer_is_written(C):
    f, *_ = mk(C); P.execute(f, C["controller_id"], NOW, C)
    assert not hasattr(P, "create") and not hasattr(f, "create") and {p for p, *_ in f.puts} == {P.POINTER_PATH}

def test_rollback_requires_authority_and_exact_prestate(C):
    f, ptr, _ = mk(C); P.execute(f, C["controller_id"], NOW, C)
    _, et = f.read(P.POINTER_PATH)
    assert P.rollback(f, et, "", ptr)["status"] == "ROLLBACK_REFUSED_NO_AUTHORITY"
    assert P.rollback(f, et, "a" * 64, b"other")["status"] == "ROLLBACK_REFUSED_PRESTATE_BYTES_MISMATCH"
    saved = P.FROZEN["pointer_prestate_raw_sha256"]; P.FROZEN["pointer_prestate_raw_sha256"] = C["pointer_prestate_raw_sha256"]
    try: r = P.rollback(f, et, "a" * 64, ptr)
    finally: P.FROZEN["pointer_prestate_raw_sha256"] = saved
    assert r["status"] == "ROLLBACK_PASS" and f.files[P.POINTER_PATH] == ptr
