import hashlib, json, os, sys, copy
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import domain_router as R

T = R.load_table()  # v0.2
NOW = "2026-12-19T12:00:00Z"
OLD = "2026-12-17T08:00:00Z"
CODES = ["D%03d" % i for i in range(12)]

def store(files):
    def read(p):
        if p not in files: raise R.NotFound(p)
        v = files[p]
        if isinstance(v, Exception): raise v
        return v
    return read

def ret(h, body="ok\n", line=None):
    return ((line or h["binding_line"]) + "\n" + body).encode()

# table integrity
def test_twelve_domains_match_odoo_roster():
    assert [d["code"] for d in T["domains"]] == CODES
    for d in T["domains"]:
        assert len(d["instruction"]["seat_sha256"]) == 64 and d["owner"]["confidence"] and d["routes_to"]
        assert all(x in CODES for x in d["routes_to"])
    assert set(T["tie_break_order"]) == set(CODES) and T["gap_route"] in CODES

def test_steward_owns_all_twelve_with_delegate_and_working_seat():
    for d in T["domains"]:
        assert d["owner"]["seat"] == "Steward (Phil)" and d["owner"]["confidence"] == "RULED_DEFAULT"
        assert d["delegate"]["grant_id"] == "SDG-20261219-001" and "working_seat" in d
    assert T["steward_ruling"]["message_id"].startswith("cmsg_")
    assert [d["code"] for d in T["domains"] if d["working_seat"]["confidence"] == "OWNER_GAP"] == ["D003", "D008", "D011"]

def gapped_table(code):
    t = copy.deepcopy(T); t["_by"][code]["owner"]["confidence"] = "OWNER_GAP"; return t

# classification
def test_explicit_and_dependents():
    assert R.classify({"domain": "D007", "depends_on": ["D009"]}, T)[:2] == ("D007", ["D009"])
def test_unknown_domain_refused_to_gap():
    p, d, why = R.classify({"domain": "D099"}, T); assert p == "D001" and "refused" in why
def test_no_match_is_gap_not_forced():
    p, d, why = R.classify({"title": "zzz qqq"}, T); assert p == "D001" and "gap" in why
def test_keyword_primary_and_tiebreak():
    p, d, _ = R.classify({"title": "n8n workflow install release"}, T); assert p == "D007"
    p2, _, _ = R.classify({"title": "retest regression"}, T); assert p2 == "D009"
def test_d011_items_route_on_own_owner_is_steward_no_gap():
    pl = R.plan({"title": "regulatory compliance obligation"}, T)
    assert pl["primary"] == "D011" and not R.owner_gaps(pl)
    assert [h for h in pl["hops"] if h["domain"] == "D011"][0]["owner_seat"] == "Steward (Phil)"
def test_gap_mechanism_still_works_if_an_owner_is_ever_unset():
    G = gapped_table("D011"); assert any(h["domain"] == "D011" for h in R.owner_gaps(R.plan({"title": "regulatory compliance obligation"}, G)))

# triggers and plan
def test_no_trigger_means_no_d007_d009_hop():
    pl = R.plan({"title": "market opportunity pipeline", "slug": "x"}, T)
    st = [h["stage"] for h in pl["hops"]]
    assert "S4_RELEASE" not in st and "S6_ASSURE" not in st and st[-2:] == ["S7_CONSUME", "S8_ACCEPT"]
def test_protected_effect_adds_release_execute_assure_in_order():
    pl = R.plan({"title": "odoo schema", "triggers": {"protected_effect": True}}, T)
    st = [h["stage"] for h in pl["hops"]]
    assert st == ["S1_INTAKE", "S2_BUILD", "S4_RELEASE", "S5_EXECUTE", "S6_ASSURE", "S7_CONSUME", "S8_ACCEPT"]
def test_acceptance_claim_alone_adds_d009_not_d007():
    st = [h["stage"] for h in R.plan({"title": "a", "triggers": {"acceptance_claim": True}}, T)["hops"]]
    assert "S6_ASSURE" in st and "S4_RELEASE" not in st
def test_urgency_never_removes_a_trigger_hop():
    a = R.plan({"title": "odoo", "urgency": "high", "triggers": {"protected_effect": True}}, T)
    assert any(h["stage"] == "S4_RELEASE" for h in a["hops"])
def test_every_hop_has_unique_path_and_binding():
    pl = R.plan({"title": "odoo schema", "triggers": {"protected_effect": True}}, T)
    paths = [h["expected_return"] for h in pl["hops"]]; assert len(set(paths)) == len(paths)
    assert all(h["binding_line"].startswith("packet: handoff/") and h["manifest_sha256"] in h["binding_line"] for h in pl["hops"])
    assert all(p.startswith("05_AI_RETURNS_HASHED/WO-") and "/RETURNS/RETURN_" in p for p in paths)
def test_packet_id_stable_and_content_bound():
    i = {"title": "t", "x": 1}; assert R.packet_id(i) == R.packet_id(dict(i)); assert R.packet_id(i) != R.packet_id({"title": "t", "x": 2})

# tick
def item(**k):
    d = {"title": "V20 native install", "slug": "v20", "main_path": True, "since": OLD, "triggers": {"protected_effect": True}}
    d.update(k); return d

def test_tick_pending_reports_next_and_stall_on_main_path():
    r = R.tick([item()], T, store({}), {}, NOW)[0]
    assert r["level"] == "none" and r["next"]["stage"] == "S1_INTAKE" and r["stalled"] and not r["complete"]
def test_non_main_path_not_stalled_before_72h():
    r = R.tick([item(main_path=False)], T, store({}), {}, NOW)[0]; assert not r["stalled"]
def test_full_chain_complete_with_bound_returns():
    it = item(); pl = R.plan(it, T); files = {h["expected_return"]: ret(h) for h in pl["hops"]}
    r = R.tick([it], T, store(files), {}, NOW)[0]
    assert r["complete"] and r["level"] == "accepted" and r["next"] is None and not r["stalled"]
def test_partial_chain_level_not_rounded_up():
    it = item(); pl = R.plan(it, T); files = {h["expected_return"]: ret(h) for h in pl["hops"][:2]}
    r = R.tick([it], T, store(files), {}, NOW)[0]
    assert r["level"] == "tested" and r["next"]["stage"] == "S4_RELEASE" and r["next"]["domain"] == "D007"
def test_unbound_return_held():
    it = item(); pl = R.plan(it, T); h = pl["hops"][0]
    r = R.tick([it], T, store({h["expected_return"]: b"no binding line\n"}), {}, NOW)[0]
    assert r["level"] == "none" and r["blocked"][0]["status"] == "UNBOUND"
def test_wrong_packet_hash_held():
    it = item(); h = R.plan(it, T)["hops"][0]
    bad = ret(h, line="packet: handoff/d001/x/MANIFEST.json sha256 " + "0" * 64)
    r = R.tick([it], T, store({h["expected_return"]: bad}), {}, NOW)[0]
    assert r["blocked"][0]["status"] == "BOUND_TO_OTHER" and r["level"] == "none"
def test_read_error_is_unverified_not_absent():
    it = item(); h = R.plan(it, T)["hops"][0]
    r = R.tick([it], T, store({h["expected_return"]: RuntimeError("session terminated")}), {}, NOW)[0]
    assert r["blocked"][0]["status"] == "UNVERIFIED_NOT_RETRIEVED"
def test_second_tick_does_not_reconsume():
    it = item(); h = R.plan(it, T)["hops"][0]; files = {h["expected_return"]: ret(h)}; consumed = {}
    R.tick([it], T, store(files), consumed, NOW); n = len(consumed)
    r2 = R.tick([it], T, store(files), consumed, NOW)[0]
    assert len(consumed) == n and r2["level"] == "candidate"
def test_owner_gap_escalates_only_when_next_hop_is_gapped():
    it = {"title": "regulatory obligation licence", "slug": "reg", "since": OLD}
    pl = R.plan(it, T); files = {h["expected_return"]: ret(h) for h in pl["hops"] if h["stage"] == "S1_INTAKE"}
    G = gapped_table("D011")
    r = R.tick([it], G, store(files), {}, NOW)[0]
    assert r["next"]["domain"] == "D011" and r["owner_gap_on_next"] and "name an owner for D011" in r["escalation"]
    r2 = R.tick([it], T, store(files), {}, NOW)[0]
    assert r2["next"]["domain"] == "D011" and not r2["owner_gap_on_next"] and r2["escalation"] is None
def test_no_escalation_when_owner_known():
    r = R.tick([item()], T, store({}), {}, NOW)[0]; assert r["escalation"] is None
def test_render_lists_each_item():
    out = R.render(R.tick([item()], T, store({}), {}, NOW)); assert "S1_INTAKE" in out and "STALLED" in out

def test_second_tick_marks_already_consumed():
    it = item(); h = R.plan(it, T)["hops"][0]; files = {h["expected_return"]: ret(h)}; consumed = {}; state = {}
    R.tick([it], T, store(files), consumed, NOW, state)
    pid = R.packet_id(it); assert state[pid]["hops"]["S1_INTAKE"] == "RETURN_PRESENT_VERIFIED"
    R.tick([it], T, store(files), consumed, NOW, state)
    assert state[pid]["hops"]["S1_INTAKE"] == "ALREADY_CONSUMED"

def test_level_is_highest_not_last():
    it = item(needs_ruling=True, triggers={}); pl = R.plan(it, T)
    files = {h["expected_return"]: ret(h) for h in pl["hops"] if h["stage"] in ("S1_INTAKE", "S2_BUILD", "S3_OWNER_RULING")}
    r = R.tick([it], T, store(files), {}, NOW)[0]
    assert r["level"] == "tested" and r["next"]["stage"] == "S7_CONSUME"

def test_use_handoff_reuses_published_pointer():
    pl = R.plan({"title": "d002 rulings", "domain": "D002", "use_handoff": True}, T)
    h = [x for x in pl["hops"] if x["stage"] == "S2_BUILD"][0]
    assert h["handoff_id"] == "HO-9c1e06af757d2424" and h["expected_return"].endswith("RETURN_D002_D004_CORRECTIVE_RULINGS_20261219_v1.md")
    assert h["binding_line"] == "packet: handoff/d002/HO-9c1e06af757d2424/MANIFEST.json sha256 d9f8a8d82cabe9e184458b39ced1d3ee20206e41c0c9ddbba44ef3185118bcf6"
def test_use_handoff_ignored_when_domain_has_none():
    pl = R.plan({"title": "x", "domain": "D004", "use_handoff": True}, T)
    assert "handoff_id" not in [x for x in pl["hops"] if x["stage"] == "S2_BUILD"][0]

def test_published_handoff_satisfies_intake_only():
    it = {"title": "d002", "domain": "D002", "use_handoff": True, "since": OLD}
    r = R.tick([it], T, store({}), {}, NOW)[0]
    assert r["level"] == "candidate" and r["next"]["stage"] == "S2_BUILD" and r["next"]["domain"] == "D002"
