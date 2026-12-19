"""Generate decision vectors by running the REAL Admission.admit_operational (reference implementation). conformance/decide.mjs is an
independent re-implementation from the written check order only; tests/test_conformance.py requires both to agree on every vector."""
import copy, json, os, shutil, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from engagement import Admission, sign_token
from trusted_state import TrustedState
NOW = 1800000000; KEY = "conformance-key-0000000000000000"
BASE = {"work_objects": {"WO-1": {"context": "CTX-SS", "status": "open", "eligible": True, "odoo_state_revision": 0}, "WO-2": {"context": "CTX-SS", "status": "open", "eligible": True, "odoo_state_revision": 0}},
        "contexts": {"CTX-SS": {"steward_user": 10, "members": [77]}, "CTX-X": {"steward_user": None, "members": []}},
        "pointer": {"work_object": "WO-1", "revision": 56, "state_sha256": "s" * 64}, "capsule_rev": "C182", "spend": {"state": "KNOWN", "remaining": 100}, "read_age": 10}
SC = {"context": "CTX-SS", "work_object": "WO-1", "evidence_pins": ["e"], "state_revision": 56, "state_sha256": "s" * 64, "packet_id": "P1", "release_class": "RC-00"}
def case(name, state=None, sc=None, tok=None, key_present=True, budget=10, repeat=False, state_none=False):
    st = copy.deepcopy(BASE); st.update(state or {}); s = dict(SC, **(sc or {})); t = dict({"packet_id": "P1", "actor_user": 10, "work_object": "WO-1", "state_revision": 56, "issued_at": NOW - 5, "key": KEY}, **(tok or {}))
    return {"name": name, "state": st, "scope": s, "token": t, "key_present": key_present, "budget": budget, "repeat": repeat, "state_none": state_none, "now": NOW}
def spec(): 
    wo = lambda **k: dict(BASE["work_objects"]["WO-1"], **k)
    return [case("ok"), case("member", tok={"actor_user": 77}), case("state_none", state_none=True), case("no_key", key_present=False), case("bad_key", tok={"key": "other-key-0000000000000000000000"}),
      case("expired", tok={"issued_at": NOW - 5000}), case("future", tok={"issued_at": NOW + 100}), case("token_pkt", tok={"packet_id": "OTHER"}), case("token_wo", tok={"work_object": "WO-2"}), case("token_rev", tok={"state_revision": 55}),
      case("stale_read", state={"read_age": 5000}), case("no_registry", state={"work_objects": None}), case("no_ctx", state={"contexts": None}), case("no_ptr", state={"pointer": None}), case("no_capsule", state={"capsule_rev": None}), case("no_spend", state={"spend": None}),
      case("wo_unknown", sc={"work_object": "WO-9"}, tok={"work_object": "WO-9"}), case("closed", state={"work_objects": {"WO-1": wo(status="done")}}), case("ineligible", state={"work_objects": {"WO-1": wo(eligible=False)}}),
      case("ctx_mismatch", sc={"context": "CTX-X"}), case("not_entitled", tok={"actor_user": 99}), case("no_actor", tok={"actor_user": None}, state={"work_objects": {"WO-1": wo(context="CTX-X")}}, sc={"context": "CTX-X"}),
      case("stale_rev", sc={"state_revision": 55}, tok={"state_revision": 55}), case("stale_sha", sc={"state_sha256": "z" * 64}), case("rev_conflict", state={"work_objects": {"WO-1": wo(odoo_state_revision=51)}}),
      case("spend_unknown", state={"spend": {"state": "UNKNOWN", "remaining": None}}), case("protected_no_release", sc={"release_class": "RC-02"}),
      case("protected_with_release", sc={"release_class": "RC-02", "d007_release_ref": {"path": "p", "sha256": "r" * 64}}), case("no_scope_pins", sc={"evidence_pins": []}),
      case("replay", repeat=True), case("budget_zero", budget=0), case("other_wo_pointer", sc={"work_object": "WO-2", "state_revision": 7}, tok={"work_object": "WO-2", "state_revision": 7}),
      case("other_wo_no_rev", sc={"work_object": "WO-2", "state_revision": None}, tok={"work_object": "WO-2", "state_revision": None})]
def run(c):
    os.environ["D009_ENGAGEMENT_KEY"] = KEY
    if not c["key_present"]: os.environ.pop("D009_ENGAGEMENT_KEY")
    d = tempfile.mkdtemp()
    try:
        a = Admission(d, c["budget"]); st = copy.deepcopy(c["state"]); age = st.pop("read_age")
        ts = None if c["state_none"] else TrustedState.from_dict(st, read_at=c["now"] - age); t = c["token"]
        tok = sign_token(t["key"].encode(), t["packet_id"], t["actor_user"], t["work_object"], t["state_revision"], t["issued_at"])
        r = a.admit_operational({"trigger": "hot_work_object"}, tok, c["scope"], ts, c["now"])
        return [r, a.admit_operational({"trigger": "hot_work_object"}, tok, c["scope"], ts, c["now"])] if c["repeat"] else [r]
    finally: shutil.rmtree(d); os.environ["D009_ENGAGEMENT_KEY"] = KEY
if __name__ == "__main__":
    out = []
    for c in spec(): c["expected"] = run(c); out.append(c)
    json.dump(out, open(os.path.join(ROOT, "conformance", "vectors.json"), "w"), indent=1, sort_keys=True)
    from collections import Counter; print(len(out), "vectors;", dict(Counter(x["expected"][0].split(":")[0] for x in out)))
