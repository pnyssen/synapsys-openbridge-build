"""Builds data/ from real events: OBSERVED = tool output seen in this thread (2026-12-19);
RECORDED = from the filed seat-delivery-lessons return; RELAYED = Phil-relayed D007 claim."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wm_retrieval import events, measures, closure
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"); os.makedirs(D, exist_ok=True)
ENV = "claude_code_cloud/sharepoint_v2@927bf0cc"; ME = "claude_code"
ST = "05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/SEAT_START_20261219"
SELF = ST + "/SELFTEST_CHECK_20261219_v1.txt"
LESSONS = "05_AI_RETURNS_HASHED/WO-SYNAPSYS-CANONICAL-REFERENCE-ARCHITECTURE-001/RETURNS/RETURN_CLAUDE_CODE_SEAT_DELIVERY_LESSONS_20261219_v1.md"
E = []
def ev(eid, ts, **kw):
    e = events.make_event(**kw); e["event_id"] = eid; e["ts"] = ts; E.append(e)
base = dict(capability="wm_retrieval", identity=ME, env=ENV, runtime="claude_code_mcp_tool_call", session_id="thread-m5hn8e", attempts=1, first_attempt_success=True, autonomous=True, operator_effort=0)
ev("obs-001","2026-12-19T11:29:10Z", **base, attempted_outcome="list SEAT_START folder by root-relative path", actual_result="SUCCESS", tool="sp_list", source=ST, evidence_ref=ST+"#9_items_listed")
ev("obs-002","2026-12-19T11:29:11Z", **base, attempted_outcome="read self-test file bytes root-relative", actual_result="SUCCESS", tool="sp_read_bytes", source=SELF, evidence_ref=SELF+"#sha256=a768442e79658f63c0812638ed5aeb0a99873794dfcba9350437d4d521b0e90f;bytes=177")
ev("obs-003","2026-12-19T11:29:12Z", **base, attempted_outcome="read self-test file bytes WITH SynapSys-Control/11_WORKING_MEMORY/ prefix", actual_result="SUCCESS", tool="sp_read_bytes", source=SELF, evidence_ref=SELF+"#sha256=a768442e...e90f;same_item_id=01INC5JSVO5F3AOA3UIBBLOEXXS2QIHS6J", remaining_gap="prefix accepted by THIS replica; D007's replica may differ; wrong-prefix failure not reproduced here")
ev("obs-004","2026-12-19T11:30:40Z", **base, attempted_outcome="list MESH_QUEUE/HEALTH", actual_result="SUCCESS", tool="sp_list", source="MESH_QUEUE/HEALTH", remaining_gap="unbounded listing returned ~270 entries (large context cost); sp_list has no filter/limit", evidence_ref="MESH_QUEUE/HEALTH#listing")
ev("obs-005","2026-12-19T11:30:41Z", **base, attempted_outcome="read seat delivery lessons text", actual_result="SUCCESS", tool="sp_read", source=LESSONS, evidence_ref=LESSONS)
rec = dict(capability="wm_retrieval", evidence_grade="RECORDED", runtime="seat_mcp", session_id="task277-v3", evidence_ref=LESSONS)
ev("rec-001","2026-12-19T09:30:00Z", env="d007_seat/unknown", **rec, identity="D007", attempted_outcome="D007 reads Task277 v2 prompt", actual_result="FAILED", tool="d007_route_unknown", source="05_AI_RETURNS_HASHED/TASK277_V2 (path not named in lesson)", first_attempt_success=False, failure_mechanism="SESSION_TERMINATED", failure_class="SESSION_TERMINATED", recovery_action="manual: Steward relay", autonomous=False, operator_effort=1, remaining_gap="no deterministic retry existed")
ev("rec-002","2026-12-19T09:40:00Z", env="d007_seat/unknown", **rec, identity="D007", attempted_outcome="D007 reads Task277 v3 prompt", actual_result="FAILED", tool="d007_route_unknown", source="05_AI_RETURNS_HASHED/TASK277_V3_0_PROMPT_D007_D009_20261219_v3.md", first_attempt_success=False, failure_mechanism="NOT_FOUND", failure_class="NOT_FOUND", recovery_action="manual: Steward relay", autonomous=False, operator_effort=1, remaining_gap="server hash matched, seat reported NOT_RETRIEVED; cause unproven (index lag or flaky session); lesson says 5 failures total, only 2 mechanisms identifiable")
ev("rec-003","2026-12-19T10:03:00Z", env=ENV, **rec, identity=ME, attempted_outcome="read .zip/.tgz/extensionless via Microsoft read_resource", actual_result="RECOVERED", tool="ms.read_resource", source="SHA256SUMS / *.zip / *.tgz", first_attempt_success=False, failure_mechanism="REFUSED_EXTENSION", failure_class="REFUSED_EXTENSION", recovery_action="filed .txt copies; binaries via sp_read_bytes", autonomous=True, operator_effort=0)
ev("rec-004","2026-12-19T10:03:30Z", env=ENV, **rec, identity=ME, attempted_outcome="find 177 B self-test via search ~2 min after filing", actual_result="RECOVERED", tool="ms.search", source=SELF, first_attempt_success=False, failure_mechanism="SEARCH_LAG", failure_class="SEARCH_LAG", recovery_action="read by exact path", autonomous=True, operator_effort=0)
ev("rel-001","2026-12-19T11:21:00Z", capability="wm_retrieval", evidence_grade="RELAYED", identity="D007", env="d007_seat/unknown", runtime="seat_mcp", session_id="d007-live-test", attempted_outcome="D007 sp_read_bytes root-relative D007_START_20261219_v2.md", actual_result="SUCCESS", tool="sp_read_bytes", source=ST+"/D007_START_20261219_v2.md", first_attempt_success=True, autonomous=True, evidence_ref="relayed by Phil; 16571 B sha 5e009940...", remaining_gap="not independently observed here")
with open(D+"/events_20261219.jsonl","w") as f:
    for e in E: f.write(json.dumps(e, sort_keys=True, separators=(",",":"))+"\n")
FIXBUILT = "2026-12-19T11:50:00Z"
reg = closure.new_register()
FIXES = {"SESSION_TERMINATED":("FIX-WMR-001","test_session_terminated_retries_same_route_then_ok"),
         "NOT_FOUND":("FIX-WMR-002","test_search_lag_style_miss_but_listed_is_not_absent"),
         "REFUSED_EXTENSION":("FIX-WMR-003","test_refused_extension_falls_to_sp_route_only"),
         "SEARCH_LAG":("FIX-WMR-004","test_search_lag_style_miss_but_listed_is_not_absent")}
for e in E:
    if e["failure_mechanism"]: closure.record_failure(reg, e["failure_mechanism"], e["event_id"], e["ts"])
for m,(fx,t) in FIXES.items(): closure.record_fix(reg, m, fx, t, True, FIXBUILT)
closure.evaluate(reg, E)
json.dump(reg, open(D+"/failure_register_20261219.json","w"), indent=1, sort_keys=True)
lanes = {"D007":{"delivered_ref":None,"acknowledged":False},"D009":{},"Navigator":{},"claude_code_threads":{"delivered_ref":None}}
prop = {m: closure.propagation_record(lanes, E, fx) for m,(fx,_) in FIXES.items()}
json.dump(prop, open(D+"/propagation_20261219.json","w"), indent=1, sort_keys=True)
json.dump({"observed_only": measures.compute(E, reg), "observed_plus_recorded": measures.compute(E, reg, ("OBSERVED","RECORDED"))}, open(D+"/measures_20261219.json","w"), indent=1, sort_keys=True)
print({k:v["status"] for k,v in reg.items()})
