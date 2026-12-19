import os, json, pytest
import pointer_only_release as R
import pointer_only_recovery as P
from test_pointer_only_recovery import mk, C, Fake, NOW, PRE, V57   # noqa: F401  (C is a pytest fixture)

def test_release_interface_has_no_rollback():
    assert not hasattr(R, "rollback") and "rollback" not in R.__all__
    assert set(R.__all__) == {"preflight", "build_successor_pointer", "execute_forward_only", "POINTER_PATH", "FROZEN"}

def test_forward_only_execute_writes_once_to_pointer(C):
    f, *_ = mk(C); rec = R.execute_forward_only(f, C["controller_id"], NOW, C)
    assert rec["status"] == "POINTER_ONLY_RECOVERY_PASS" and rec["writes_attempted"] == 1
    assert len(f.puts) == 1 and f.puts[0][0] == P.POINTER_PATH and f.creates == []

def test_guard_refuses_second_write_other_path_and_missing_etag(C):
    f, *_ = mk(C); g = R._Guard(f)
    with pytest.raises(PermissionError, match="WRITE_OUTSIDE_POINTER_REFUSED"): g.put_if_match(P.V58_PATH, '"e1"', b"{}")
    with pytest.raises(PermissionError, match="IF_MATCH_REQUIRED"): g.put_if_match(P.POINTER_PATH, "", b"{}")
    g.put_if_match(P.POINTER_PATH, '"e1"', b"{}")
    with pytest.raises(PermissionError, match="SECOND_WRITE_REFUSED"): g.put_if_match(P.POINTER_PATH, '"e2"', b"{}")
    assert not any(hasattr(g, n) for n in ("rollback", "create", "delete", "put", "write"))

def test_rollback_cannot_be_reached_through_the_release_path(C):
    f, ptr, _ = mk(C); R.execute_forward_only(f, C["controller_id"], NOW, C)
    g = R._Guard(f); _, et = f.read(P.POINTER_PATH)
    g.put_if_match(P.POINTER_PATH, et, b"x")            # the one allowed write, used up
    saved = P.FROZEN["pointer_prestate_raw_sha256"]; P.FROZEN["pointer_prestate_raw_sha256"] = C["pointer_prestate_raw_sha256"]
    try:
        with pytest.raises(PermissionError, match="SECOND_WRITE_REFUSED"): P.rollback(g, et, "a" * 64, ptr)
    finally: P.FROZEN["pointer_prestate_raw_sha256"] = saved

def test_real_v56_bytes_if_supplied():
    p = os.environ.get("TX002_V56")
    if not p: pytest.skip("TX002_V56 not set: real STATE_v56 bytes not supplied")
    v56 = open(p, "rb").read()
    v, r = P.preflight(P.FROZEN, P.FROZEN["controller_id"], PRE, '"e"', v56, V57, 404, 1)
    assert (v, r) == ("PASS", [])

def test_successor_pointer_does_not_claim_a_sealed_v57():
    new = R.build_successor_pointer(PRE, V57.decode(), NOW)
    assert new["state_commit_protocol"] == "LEGACY_UNSEALED_REBOUND" and "IMMUTABLE_CAS_V2" not in json.dumps(new)
    assert new["state_seal_status"] == "V57_EXISTING_UNSEALED_NOT_SEALED_BY_THIS_RECOVERY" and "state_seal" not in json.loads(V57)
