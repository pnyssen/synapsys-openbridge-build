import json, os, sys, threading, copy, shutil, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
import steward_delegate as S
import delegate_runtime as R

GRANT = open(os.path.join(os.path.dirname(__file__), "..", "steward_delegation_grant_v0.1.json"), "rb").read()
G = R.parse_grant(GRANT)

def rat_for(g):
    return json.dumps({"grant_id": g["grant_id"], "grant_sha256": g["_sha256"], "ratified_by": "Phil", "steward_message_id": "cmsg_x"}).encode()

class Mem:
    def __init__(self, b=b""): self.b = b
    def read(self):
        if isinstance(self.b, Exception): raise self.b
        return self.b

class Env:
    def __init__(self, tmp, grant=GRANT, now="2026-12-19T13:00:00Z", rat=None, rev=b""):
        self.tmp = tmp; self.now = [now]
        self.grant = Mem(grant); self.rat = Mem(rat if rat is not None else rat_for(R.parse_grant(grant))); self.rev = Mem(rev)
        self.anchors = R.DirAnchors(os.path.join(tmp, "anchors"))
        self.rt = R.Runtime(os.path.join(tmp, "rt"), self.grant, self.rat, self.rev, self.anchors, clock=lambda: self.now[0])
    def call(self, n=1, **k):
        req = {"domain": "D004", "decision_class": "DC1_ORDER", "summary": "order", "reversible": True, "invoker": "worker_full_run", "request_id": f"r{n}"}
        req.update(k); return self.rt.invoke(req)

@pytest.fixture
def env(tmp_path): return Env(str(tmp_path))

# invocation
def test_allowed_invoker_decides_and_records(env):
    r = env.call(); assert r["mode"] == "DECIDE" and r["outcome"] == "DECIDED_ALLOW" and r["runtime"] == R.RUNTIME_ID and r["invoker"] == "worker_full_run"
def test_unknown_invoker_refused_and_recorded(env):
    r = env.call(invoker="delegate_itself"); assert r["outcome"] == "REFUSED" and r["rules"] == ["R11_INVOKER_OR_REQUEST_ID"] and len(env.rt.chain()) == 1
def test_missing_request_id_refused(env):
    r = env.call(request_id=""); assert r["outcome"] == "REFUSED"
def test_non_dict_request_refused(env):
    assert env.rt.invoke("oops")["outcome"] == "REFUSED"
def test_clock_is_runtimes_not_callers(env):
    r = env.call(at="2000-01-01T00:00:00Z", now="2000-01-01T00:00:00Z"); assert r["at"] == "2026-12-19T13:00:00Z"
def test_idempotent_same_request_id(env):
    a = env.call(); b = env.call()
    assert b["replayed"] is True and b["record_sha256"] == a["record_sha256"] and len(env.rt.chain()) == 1
def test_request_id_reuse_with_other_content_refused(env):
    env.call(); r = env.call(summary="different"); assert r["outcome"] == "REFUSED" and r["rules"] == ["R10_REQUEST_ID_REUSED"]

# revocation: fresh read every invocation, fail closed
def test_revocation_takes_effect_before_next_decision(env):
    assert env.call(1)["outcome"] == "DECIDED_ALLOW"
    env.rev.b = (json.dumps({"grant_id": "SDG-20261219-001", "revoked_by": "Phil"}) + "\n").encode()
    r = env.call(2); assert r["mode"] == "RECOMMEND_ONLY" and r["mode_reason"] == "revoked" and r["outcome"] == "RECOMMEND_ONLY"
def test_revocation_of_other_grant_ignored(env):
    env.rev.b = b'{"grant_id":"OTHER"}\n'; assert env.call()["outcome"] == "DECIDED_ALLOW"
def test_unreadable_revocation_source_fails_closed(env):
    env.rev.b = FileNotFoundError("gone"); r = env.call(); assert r["outcome"] == "RECOMMEND_ONLY" and r["mode_reason"] == "revoked"
def test_malformed_revocation_fails_closed(env):
    env.rev.b = b"not json\n"; assert env.call()["outcome"] == "RECOMMEND_ONLY"
    env.rev.b = b"[1,2]\n"; assert env.call(2)["outcome"] == "RECOMMEND_ONLY"
def test_missing_revocation_file_via_filesource_fails_closed(tmp_path):
    e = Env(str(tmp_path)); e.rt.rev_src = R.FileRevocations(str(tmp_path / "nope.jsonl"))
    assert e.call()["outcome"] == "RECOMMEND_ONLY"
def test_empty_revocation_file_means_none(tmp_path):
    p = tmp_path / "rev.jsonl"; p.write_bytes(b""); e = Env(str(tmp_path)); e.rt.rev_src = R.FileRevocations(str(p))
    assert e.call()["outcome"] == "DECIDED_ALLOW"
def test_revocation_applies_to_escalations_too_no_decisions_leak(env):
    env.rev.b = b'{"grant_id":"SDG-20261219-001"}\n'; r = env.call(touches=["credentials"]); assert r["outcome"] == "ESCALATE_STEWARD"
def test_unreadable_ratification_is_recommend_only(env):
    env.rat.b = OSError("x"); assert env.call()["outcome"] == "RECOMMEND_ONLY"
def test_ratification_for_a_changed_grant_does_not_count(tmp_path):
    g2 = GRANT.replace(b'"max_decisions_per_day": 50', b'"max_decisions_per_day": 5000')
    e = Env(str(tmp_path), grant=g2, rat=rat_for(G))     # ratification names the ORIGINAL sha
    assert e.call()["mode"] == "RECOMMEND_ONLY"
def test_grant_swap_midway_needs_matching_ratification(env):
    assert env.call(1)["outcome"] == "DECIDED_ALLOW"
    env.grant.b = GRANT.replace(b"50", b"5000", 1)                 # grant changed on disk, ratification not
    r = env.call(2)
    assert r["outcome"] != "DECIDED_ALLOW"                         # new sha: audit custody fails (grant id same, rec binds old sha) or recommend-only

# durable daily count
def small_env(tmp, limit):
    g = GRANT.replace(b'"max_decisions_per_day": 50', b'"max_decisions_per_day": %d' % limit); return Env(tmp, grant=g)
def test_daily_limit_from_chain(tmp_path):
    e = small_env(str(tmp_path), 3)
    out = [e.call(i)["outcome"] for i in range(1, 6)]
    assert out == ["DECIDED_ALLOW"] * 3 + ["ESCALATE_STEWARD"] * 2
def test_limit_rolls_over_at_utc_day(tmp_path):
    e = small_env(str(tmp_path), 1); assert e.call(1)["outcome"] == "DECIDED_ALLOW"; assert e.call(2)["outcome"] == "ESCALATE_STEWARD"
    e.now[0] = "2026-12-20T00:00:01Z"; assert e.call(3)["outcome"] == "DECIDED_ALLOW"
def test_recommendations_do_not_consume_the_limit(tmp_path):
    e = small_env(str(tmp_path), 1); e.rev.b = b'{"grant_id":"SDG-20261219-001"}\n'
    for i in range(5): e.call(i)
    e.rev.b = b""; assert e.call(9)["outcome"] == "DECIDED_ALLOW"
def test_limit_cannot_be_reset_by_caller_state(tmp_path):
    e = small_env(str(tmp_path), 1); e.call(1)
    r = e.rt.invoke({"domain": "D004", "decision_class": "DC1_ORDER", "summary": "x", "reversible": True, "invoker": "worker_full_run", "request_id": "z", "decisions_today": 0})
    assert r["outcome"] == "ESCALATE_STEWARD"
def test_concurrent_invocations_never_exceed_limit(tmp_path):
    e = small_env(str(tmp_path), 5); res = []; lock = threading.Lock()
    def go(i):
        r = e.call(i, summary=f"s{i}")
        with lock: res.append(r["outcome"])
    ts = [threading.Thread(target=go, args=(i,)) for i in range(30)]; [t.start() for t in ts]; [t.join() for t in ts]
    assert res.count("DECIDED_ALLOW") == 5 and len(e.rt.chain()) == 30

# audit custody
def test_chain_and_anchors_agree_after_many(env):
    for i in range(6): env.call(i)
    ch = env.rt.chain(); ok, why = R.verify_anchors(ch, env.anchors.read_all(), "SDG-20261219-001"); assert ok and len(ch) == 6
def lines(env): return open(env.rt.audit_path, "rb").read().splitlines(keepends=True)
def test_tampered_record_fails_closed(env):
    for i in range(3): env.call(i)
    L = lines(env); L[1] = L[1].replace(b"DECIDED_ALLOW", b"ESCALATE_STEWARD"); open(env.rt.audit_path, "wb").write(b"".join(L))
    r = env.call(9); assert r["outcome"] == "REFUSED_AUDIT_CUSTODY" and r["unrecorded"]
def test_truncated_tail_fails_closed(env):
    for i in range(3): env.call(i)
    open(env.rt.audit_path, "wb").write(b"".join(lines(env)[:2])); assert env.call(9)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_deleted_chain_fails_closed(env):
    env.call(1); os.remove(env.rt.audit_path); assert env.call(2)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_whole_chain_replaced_by_valid_forgery_fails_closed(tmp_path):
    e = Env(str(tmp_path)); e.call(1); e.call(2)
    forged = []; 
    for i in range(2): S.decide({"domain": "D004", "decision_class": "DC1_ORDER", "summary": "forged", "reversible": True}, G, json.loads(e.rat.b), [], e.now[0], forged, None, {"request_id": f"f{i}"})
    open(e.rt.audit_path, "wb").write("".join(json.dumps(r, sort_keys=True) + "\n" for r in forged).encode())
    assert S.verify_chain(forged)[0] and e.call(3)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_deleted_anchor_store_fails_closed(env):
    env.call(1); shutil.rmtree(env.anchors.d); os.makedirs(env.anchors.d); assert env.call(2)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_anchor_removed_from_tail_fails_closed(env):
    env.call(1); env.call(2); os.remove(env.anchors._p(2)); assert env.call(3)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_anchor_ahead_of_chain_after_crash_fails_closed(env):
    env.call(1); real = open(env.rt.audit_path, "rb").read()
    env.call(2); open(env.rt.audit_path, "wb").write(real)        # crash after anchor, before append
    assert env.call(3)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_anchor_overwrite_refused_create_only(env):
    env.call(1)
    with pytest.raises(FileExistsError): env.anchors.write(1, b"x")
def test_anchor_content_tampered_fails_closed(env):
    env.call(1); env.call(2); p = env.anchors._p(1); d = json.load(open(p)); d["head_sha256"] = "0" * 64; open(p, "w").write(json.dumps(d))
    assert env.call(3)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_anchor_write_failure_releases_nothing_and_appends_nothing(env):
    class Boom(R.DirAnchors):
        def write(self, seq, raw): raise OSError("WM unavailable")
    env.rt.anchors = Boom(env.anchors.d)
    r = env.call(); assert r["outcome"] == "REFUSED_AUDIT_CUSTODY" and not os.path.exists(env.rt.audit_path) or open(env.rt.audit_path, "rb").read() == b""
def test_anchor_store_unreadable_fails_closed(env):
    env.call(1)
    class Dead:
        def read_all(self): raise OSError("WM down")
        def write(self, *a): raise AssertionError("must not write")
    env.rt.anchors = Dead(); assert env.call(2)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_anchor_chain_links_previous(env):
    env.call(1); env.call(2); a = env.anchors.read_all()
    assert json.loads(a[1][0])["prev_anchor_sha256"] == R.sha(a[0][0])
def test_reordered_anchors_fail(env):
    for i in range(3): env.call(i)
    a = env.anchors._p(1); b = env.anchors._p(2); x, y = open(a, "rb").read(), open(b, "rb").read(); open(a, "wb").write(y); open(b, "wb").write(x)
    assert env.call(9)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_unrecorded_refusal_appends_nothing(env):
    env.call(1); before = open(env.rt.audit_path, "rb").read(); os.remove(env.anchors._p(1)); env.call(2); assert open(env.rt.audit_path, "rb").read() == before

# interface the bridge relies on
def test_chain_view_is_verified_and_contains_returned_record(env):
    r = env.call(); ch = env.rt.chain(); assert r in ch and S.verify_chain(ch)[0]
def test_chain_view_none_when_custody_fails(env):
    env.call(1); os.remove(env.anchors._p(1)); assert env.rt.chain() is None
def test_bridge_style_check_engine_decision_conditions(env):
    req = {"domain": "D004", "decision_class": "DC1_ORDER", "summary": "order", "reversible": True, "invoker": "worker_full_run", "request_id": "b1", "target": "t", "content_sha256": "a" * 64}
    rec = env.rt.invoke(req)
    assert S.sha(json.dumps(req, sort_keys=True, separators=(",", ":"))) == rec["request_sha256"] and rec["grant_sha256"] == G["_sha256"] and rec["domain"] == req["domain"]

def test_anchor_prev_link_tampered_fails_closed(env):
    for i in range(3): env.call(i)
    p = env.anchors._p(2); d = json.load(open(p)); d["prev_anchor_sha256"] = "1" * 64; open(p, "w").write(json.dumps(d, sort_keys=True, separators=(",", ":")) + "\n")
    assert env.call(9)["outcome"] == "REFUSED_AUDIT_CUSTODY"
def test_earlier_anchor_rewritten_with_same_head_breaks_next_link(env):
    for i in range(3): env.call(i)
    p = env.anchors._p(1); d = json.load(open(p)); d["at"] = "2026-12-19T13:00:01Z"; open(p, "w").write(json.dumps(d, sort_keys=True, separators=(",", ":")) + "\n")
    assert env.call(9)["outcome"] == "REFUSED_AUDIT_CUSTODY"


# replay must not outrank current authority (D009/seat review 2026-12-19: four-case fixture)
REVOKE = (json.dumps({"grant_id": "SDG-20261219-001", "revoked_by": "Phil"}) + "\n").encode()

def test_replay_normal_returns_previous_decision(env):
    a = env.call(); b = env.call()
    assert b["replayed"] is True and b["outcome"] == "DECIDED_ALLOW" and b["executable"] is True and b["record_sha256"] == a["record_sha256"]
def test_replay_after_revocation_refused(env):
    env.call(); env.rev.b = REVOKE; b = env.call()
    assert b["outcome"] == "REFUSED_REPLAY_NOT_CURRENT" and b["executable"] is False and b["historical_receipt"]["executable"] is False
    assert "revoked" in b["reason"] and len(env.rt.chain()) == 1
def test_replay_with_unreadable_revocation_fails_closed(env):
    env.call(); env.rev.b = OSError("gone"); b = env.call()
    assert b["outcome"] == "REFUSED_REPLAY_NOT_CURRENT" and b["executable"] is False
def test_replay_with_malformed_revocation_fails_closed(env):
    env.call(); env.rev.b = b"not json\n"; assert env.call()["outcome"] == "REFUSED_REPLAY_NOT_CURRENT"
def test_fresh_request_after_revocation_refused(env):
    env.call(1); env.rev.b = REVOKE; assert env.call(2)["outcome"] == "RECOMMEND_ONLY"
def test_replay_after_unrevoke_works_again(env):
    env.call(); env.rev.b = REVOKE; env.call(); env.rev.b = b""; assert env.call()["outcome"] == "DECIDED_ALLOW"
def test_replay_with_unreadable_ratification_refused(env):
    env.call(); env.rat.b = OSError("x"); assert env.call()["outcome"] == "REFUSED_REPLAY_NOT_CURRENT"
def test_replay_outside_validity_window_refused(env):
    env.call(); env.now[0] = "2027-02-01T00:00:00Z"; assert env.call()["outcome"] == "REFUSED_REPLAY_NOT_CURRENT"
def test_replay_under_changed_grant_refused(env):
    env.call(); g = json.loads(GRANT); g["note"] = "changed"; nb = json.dumps(g).encode()
    env.grant.b = nb; env.rat.b = rat_for(R.parse_grant(nb)); assert env.call()["outcome"] == "REFUSED_REPLAY_NOT_CURRENT"
def test_replay_still_refuses_reused_id_with_other_content(env):
    env.call(); env.rev.b = REVOKE; assert env.call(summary="other")["rules"] == ["R10_REQUEST_ID_REUSED"]

# execution gate
def test_gate_passes_current_decision(env):
    r = env.call(); assert env.rt.authorise_execution(r)[0] is True
def test_gate_refuses_after_revocation(env):
    r = env.call(); env.rev.b = REVOKE; ok, why = env.rt.authorise_execution(r); assert ok is False and "revoked" in why
def test_gate_refuses_unreadable_revocation(env):
    r = env.call(); env.rev.b = OSError("x"); assert env.rt.authorise_execution(r)[0] is False
def test_gate_refuses_forged_or_unchained_record(env):
    r = env.call(); f = dict(r, outcome="DECIDED_ALLOW", record_sha256="0" * 64); assert env.rt.authorise_execution(f)[0] is False
    assert env.rt.authorise_execution({"outcome": "DECIDED_ALLOW"})[0] is False and env.rt.authorise_execution(None)[0] is False
def test_gate_refuses_non_allow_record(env):
    r = env.call(invoker="nobody"); assert env.rt.authorise_execution(r)[0] is False
def test_gate_refuses_when_custody_broken(env):
    r = env.call(); os.remove(env.rt.audit_path); assert env.rt.authorise_execution(r)[0] is False
def test_gate_refuses_replayed_nested_receipt_after_revocation(env):
    env.call(); env.rev.b = REVOKE; b = env.call(); assert env.rt.authorise_execution(b["historical_receipt"])[0] is False
def test_gate_refuses_old_record_after_grant_swap_with_matching_ratification(env):
    r = env.call(); g = json.loads(GRANT); g["note"] = "changed"; nb = json.dumps(g).encode()
    env.grant.b = nb; env.rat.b = rat_for(R.parse_grant(nb)); ok, why = env.rt.authorise_execution(r)
    assert ok is False
def test_gate_fails_closed_when_grant_unreadable(env):
    r = env.call(); env.grant.b = OSError("x"); ok, why = env.rt.authorise_execution(r); assert ok is False and "fail closed" in why
def test_gate_refuses_record_with_valid_hash_but_altered_fields(env):
    r = env.call(); f = dict(r, domain="D001"); assert env.rt.authorise_execution(f)[0] is False

# explicit return shape and append policy (decided 2026-12-19 after D009 source review)
def test_every_return_has_explicit_executable_bool(env):
    outs = [env.call(1), env.call(2, invoker="nobody"), env.call(3, touches=["spend"]), env.call(1)]
    env.rev.b = REVOKE; outs += [env.call(1), env.call(4)]
    for o in outs: assert isinstance(o["executable"], bool)
    assert [o["executable"] for o in outs[:3]] == [True, False, False]
def test_fresh_refusal_appends_exactly_one_audited_record_not_executable(env):
    env.rev.b = REVOKE; n = len(env.rt.chain()); r = env.call(); assert r["executable"] is False and len(env.rt.chain()) == n + 1
def test_replay_refusal_appends_nothing(env):
    env.call(); env.rev.b = REVOKE; n = len(env.rt.chain()); r = env.call(); assert r["executable"] is False and len(env.rt.chain()) == n
def test_replay_of_refused_record_never_executable(env):
    env.call(1, invoker="nobody"); r = env.call(1, invoker="nobody"); assert r["replayed"] is True and r["executable"] is False
def test_custody_failure_not_executable_and_appends_nothing(env):
    env.call(); lines_ = lines(env); open(env.rt.audit_path, "wb").write(lines_[0][:-5] + b"x\n"); r = env.call(2)
    assert r["executable"] is False and r["unrecorded"] is True
def test_gate_shape_explicit(env):
    r = env.call(); g = env.rt.gate(r); assert g["executable"] is True and isinstance(g["reason"], str)
    env.rev.b = REVOKE; g = env.rt.gate(r); assert g["executable"] is False and "revoked" in g["reason"]
    assert env.rt.gate(None)["executable"] is False
