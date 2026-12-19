import copy, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import steward_delegate as S

G = S.load_grant()
NOW = "2026-12-19T12:30:00Z"
RAT = {"grant_id": G["grant_id"], "grant_sha256": G["_sha256"], "ratified_by": "Phil", "steward_message_id": "cmsg_test"}

def req(**k):
    d = {"domain": "D004", "decision_class": "DC1_ORDER", "summary": "order two items", "reversible": True}
    d.update(k); return d

def run(r, rat=RAT, rev=None, now=NOW, chain=None, state=None):
    chain = chain if chain is not None else []
    return S.decide(r, G, rat, rev or [], now, chain, state), chain

# mode
def test_unratified_is_recommend_only_even_when_allowed():
    rec, _ = run(req(), rat=None); assert rec["mode"] == "RECOMMEND_ONLY" and rec["outcome"] == "RECOMMEND_ONLY" and rec["evaluation"] == "DECIDED_ALLOW"
def test_ratified_allows_in_scope():
    rec, _ = run(req()); assert rec["mode"] == "DECIDE" and rec["outcome"] == "DECIDED_ALLOW" and rec["rules"] == ["R09_WITHIN_GRANT:DC1_ORDER"]
def test_ratification_for_other_hash_does_not_count():
    rec, _ = run(req(), rat=dict(RAT, grant_sha256="0" * 64)); assert rec["mode"] == "RECOMMEND_ONLY" and "exact grant" in rec["mode_reason"]
def test_ratification_needs_phil_and_message_id():
    assert run(req(), rat=dict(RAT, ratified_by="Claude"))[0]["mode"] == "RECOMMEND_ONLY"
    assert run(req(), rat=dict(RAT, steward_message_id=""))[0]["mode"] == "RECOMMEND_ONLY"
def test_revocation_stops_immediately():
    rec, _ = run(req(), rev=[{"grant_id": G["grant_id"]}]); assert rec["mode"] == "RECOMMEND_ONLY" and rec["mode_reason"] == "revoked"
def test_revocation_of_other_grant_ignored():
    assert run(req(), rev=[{"grant_id": "OTHER"}])[0]["mode"] == "DECIDE"
def test_expiry_and_not_yet_valid():
    assert run(req(), now="2027-01-18T00:00:00Z")[0]["mode"] == "RECOMMEND_ONLY"
    assert run(req(), now="2026-12-18T23:59:59Z")[0]["mode"] == "RECOMMEND_ONLY"

# Steward-only
def test_every_steward_only_tag_escalates():
    for tag in G["steward_only_tags"]:
        rec, _ = run(req(touches=[tag])); assert rec["outcome"] == "ESCALATE_STEWARD" and rec["rules"] == ["R01_STEWARD_ONLY:" + tag], tag
def test_steward_only_beats_otherwise_allowed():
    assert run(req(decision_class="DC5_LINEAGE", touches=["instructions"]))[0]["outcome"] == "ESCALATE_STEWARD"
def test_escalation_carries_one_card_with_recommendation():
    rec, _ = run(req(touches=["appointment"], summary="appoint D008 owner")); c = rec["steward_card"]
    assert c["question"].startswith("Decide:") and "Approve" in c["options"] and c["recommended"] == "Approve"

# protected effect and acceptance never decided by delegate
def test_protected_effect_routes_to_d007_never_allowed():
    rec, _ = run(req(protected_effect=True)); assert rec["outcome"] == "ROUTE_D007"
def test_release_claim_routes_to_d007():
    assert run(req(release_claim=True))[0]["outcome"] == "ROUTE_D007"
def test_acceptance_claim_routes_to_d009():
    assert run(req(acceptance_claim=True))[0]["outcome"] == "ROUTE_D009"

# limits
def test_unknown_reversibility_escalates():
    assert run(req(reversible=None))[0]["rules"] == ["R04_NOT_PROVEN_REVERSIBLE"]
    assert run(req(reversible=False))[0]["outcome"] == "ESCALATE_STEWARD"
def test_spend_and_external_escalate():
    assert run(req(spend=1))[0]["rules"] == ["R05_EXTERNAL_OR_SPEND"]
    assert run(req(external=True))[0]["rules"] == ["R05_EXTERNAL_OR_SPEND"]
def test_undelegated_class_escalates():
    assert run(req(decision_class="DC9_ANYTHING"))[0]["rules"] == ["R06_CLASS_NOT_DELEGABLE"]
def test_unknown_domain_refused():
    assert run(req(domain="D099"))[0]["outcome"] == "REFUSED"
def test_cr_change_needs_cr_evidence_and_no_new_right():
    base = dict(decision_class="DC4_CR_CHANGE")
    assert run(req(**base))[0]["rules"] == ["R07_CR_CHANGE_CONDITIONS"]
    assert run(req(**base, within_cr="CHG-2026-815"))[0]["outcome"] == "ESCALATE_STEWARD"
    assert run(req(**base, within_cr="CHG-2026-815", test_evidence=True, new_right=True))[0]["outcome"] == "ESCALATE_STEWARD"
    assert run(req(**base, within_cr="CHG-2026-815", test_evidence=True))[0]["outcome"] == "DECIDED_ALLOW"
def test_rate_limit_counts_only_real_decisions():
    st = {"decisions_today": 0}
    for _ in range(G["limits"]["max_decisions_per_day"]): assert run(req(), state=st)[0]["outcome"] == "DECIDED_ALLOW"
    assert run(req(), state=st)[0]["rules"] == ["R08_RATE_LIMIT"]
    st2 = {"decisions_today": 0}; run(req(), rat=None, state=st2); assert st2["decisions_today"] == 0
def test_all_delegable_classes_decide_in_every_domain():
    for dom in G["domains"]:
        for c in G["delegable_classes"]:
            extra = dict(within_cr="CHG-1", test_evidence=True) if c == "DC4_CR_CHANGE" else {}
            assert run(req(domain=dom, decision_class=c, **extra))[0]["outcome"] == "DECIDED_ALLOW", (dom, c)

# audit chain
def test_chain_verifies_and_detects_tamper_reorder_delete():
    ch = []
    for i in range(4): run(req(summary=f"item {i}"), chain=ch)
    assert S.verify_chain(ch) == (True, None)
    t = copy.deepcopy(ch); t[2]["outcome"] = "DECIDED_ALLOW" if t[2]["outcome"] != "DECIDED_ALLOW" else "ESCALATE_STEWARD"; t[2]["reason"] = "x"
    assert S.verify_chain(t)[0] is False
    t = copy.deepcopy(ch); del t[1]; assert S.verify_chain(t)[0] is False
    t = copy.deepcopy(ch); t[1], t[2] = t[2], t[1]; assert S.verify_chain(t)[0] is False
def test_record_binds_grant_hash_and_request_hash():
    rec, _ = run(req()); assert rec["grant_sha256"] == G["_sha256"] and len(rec["request_sha256"]) == 64 and rec["acts_as"].startswith("AGENTIC_STEWARD")
def test_jsonl_roundtrip():
    ch = []; run(req(), chain=ch); run(req(touches=["credentials"]), chain=ch)
    back = [json.loads(l) for l in S.to_jsonl(ch).splitlines()]; assert S.verify_chain(back) == (True, None)
def test_grant_text_has_no_wiggle():
    assert G["limits"]["reversible_only"] is True and G["limits"]["spend_cap_usd"] == 0 and G["limits"]["external_messages"] == 0
    assert "grant_change" in G["steward_only_tags"] and "conflict" in G["steward_only_tags"]
