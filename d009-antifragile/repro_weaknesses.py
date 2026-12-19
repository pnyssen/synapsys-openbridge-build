#!/usr/bin/env python3
"""Reproduce the five consolidated-delta weaknesses against ANY tree of this candidate (old commit worktree or current).
Usage: python3 repro_weaknesses.py SRC_DIR  -> JSON lines {case, outcome, weakness_present}. FIXTURE trusted state is used only to prove what the
control does when trusted state IS present; it is never operational evidence."""
import json, os, shutil, signal, stat, subprocess, sys, tempfile, time
SRC = os.path.abspath(sys.argv[1]); sys.dont_write_bytecode = True; sys.path.insert(0, SRC)
import engagement, mesh_events, learning_bridge, safe_mutate
NOW = 1_800_000_000.0; KEY = "repro-key-000000000000000000000000"; os.environ["D009_ENGAGEMENT_KEY"] = KEY
OUT = []
def emit(case, outcome, weak): OUT.append({"case": case, "outcome": outcome, "weakness_present": bool(weak)}); print(json.dumps(OUT[-1]), flush=True)
def pk(pid, wo, ctx, rev=56):
    return ("f" + pid, {"id": pid, "from": "x", "verb": "verify", "goal": "EXECUTOR: d009 a", "context": ctx, "work_object_id": wo, "oba_test": {}, "sources": [{"path": "a", "sha256": "1" * 64}],
                       "scope": {"release_class": "RC-00"}, "expected_return": "r", "priority": "NOW", "created": "t", "state_revision": rev, "state_sha256": "s" * 64})
d = tempfile.mkdtemp()
try:
    # W1 operational admission without trusted state: an invented Work Object under an invented Context
    if hasattr(mesh_events, "scan_operational"):
        r = mesh_events.scan_operational([pk("1", "WO-FAKE", "CTX-FAKE")], [], lambda x: "1" * 64, d + "/w1", d + "/w1o", 9, {}, None, NOW)
    else:
        r = mesh_events.scan_contract([pk("1", "WO-FAKE", "CTX-FAKE")], [], lambda x: "1" * 64, d + "/w1", d + "/w1o", 9, True, NOW, entitled_contexts={"CTX-FAKE"})
    dec = [x["decision"] for x in r if x.get("trigger")]; emit("W1 invented Work Object, no trusted state", dec, "ADMITTED" in dec or "ADMITTED_OPERATIONAL" in dec)
    # W4 stale revision (pointer says 56, packet says 55) with trusted state present
    if hasattr(engagement, "sign_token"):
        from trusted_state import TrustedState
        ts = TrustedState.from_dict({"work_objects": {"WO-1": {"context": "CTX-SS", "status": "open", "eligible": True, "odoo_state_revision": 0}}, "contexts": {"CTX-SS": {"steward_user": 10, "members": []}},
              "pointer": {"work_object": "WO-1", "revision": 56, "state_sha256": "s" * 64}, "capsule_rev": "C1", "spend": {"state": "KNOWN", "remaining": 9}}, read_at=NOW - 5)
        tok = {"2": engagement.sign_token(KEY.encode(), "2", 10, "WO-1", 55, NOW - 5)}
        r = mesh_events.scan_operational([pk("2", "WO-1", "CTX-SS", 55)], [], lambda x: "1" * 64, d + "/w4", d + "/w4o", 9, tok, ts, NOW)
    else:
        r = mesh_events.scan_contract([pk("2", "WO-1", "CTX-SS", 55)], [], lambda x: "1" * 64, d + "/w4", d + "/w4o", 9, True, NOW, entitled_contexts={"CTX-SS"})
    dec = [x["decision"] for x in r if x.get("trigger")]; emit("W4 stale revision 55 vs pointer 56", dec, "ADMITTED" in dec or "ADMITTED_OPERATIONAL" in dec)
    # W5 actual expenditure: budget 5, one admission whose measured spend was 5
    a = engagement.Admission(d + "/w5", 5, entitled_contexts={"CTX-SS"}); a.admit({"trigger": "hot_work_object"}, True, {"context": "CTX-SS", "work_object": "WO-1", "evidence_pins": ["a"]})
    if hasattr(a, "record_actual"): a.record_actual(list(a.d["ids"])[0], 5, "meter"); second = a.admit({"trigger": "hot_work_object"}, True, {"context": "CTX-SS", "work_object": "WO-2", "evidence_pins": ["b"]}); note = "actual spend recorded"
    else: second = a.admit({"trigger": "hot_work_object"}, True, {"context": "CTX-SS", "work_object": "WO-2", "evidence_pins": ["b"]}); note = "no actual-spend input exists; count only"
    emit("W5 admission after actual spend exhausted the budget (%s)" % note, second, second == "ADMITTED")
    # W2 forged receipt: every field self-consistent, no executor seal
    tx = json.dumps({"work_object": "WO-1", "context": "C", "failed_control": "evidence_route:r", "failure_mechanism": "connector", "evidence": "e", "affected_scope": "x", "event_id": "ev1", "ts": NOW - 100})
    key = learning_bridge.key_of("evidence_route:r", "connector"); ev, wo = learning_bridge.events_for(tx, "evidence_route:r", "connector")
    forged = {"key": key, "binding": learning_bridge.binding_of(ev, wo, "a" * 64, "case"), "executed": True, "executed_at": NOW - 5, "result": "pass", "command": "x", "exit_code": 0, "seconds": 0.1,
              "output_sha256": "a" * 64, "started_at": NOW - 5, "ended_at": NOW - 4.9, "candidate_tree_id": "t" * 64, "executor": {"host": "h", "uid": 0, "pid": 1}}
    kw = dict(retests={key: forged}, artifact_sha256="a" * 64, case="case")
    if "receipt_key" in learning_bridge.build_delta.__code__.co_varnames: kw.update(receipt_key=b"k" * 32, candidate_tree_id="t" * 64, now=NOW)
    dl = learning_bridge.build_delta(tx, "a" * 64, "a" * 64, 20, "E", {"path": "p", "sha256": "b" * 64, "bytes": 1}, {"service_ref": "SC-09", "secondary": [], "method_pattern_refs": [], "owner_assignment": "PROPOSED", "action_owner": "o"}, **kw)["add_defects"][0]
    emit("W2 forged self-consistent receipt (no executor seal)", [dl["status"], dl["original_failure_retest"]["executed"]], dl["original_failure_retest"]["executed"])
    # W3 mutation harness preserves permissions and survives SIGTERM
    s = d + "/src"; os.makedirs(s + "/tests"); open(s + "/m.py", "w").write("def f(x):\n    return x + 1\n"); open(s + "/tests/t.py", "w").write("import sys; sys.path.insert(0,'.')\nimport m\nassert m.f(1)==2\n")
    os.chmod(s + "/m.py", 0o664); os.utime(s + "/m.py", ns=(1_700_000_000_000_000_000,) * 2)
    muts = d + "/mut.json"; json.dump([{"file": "m.py", "old": "x + 1", "new": "x + 2"}], open(muts, "w"))
    subprocess.run([sys.executable, "-I", SRC + "/safe_mutate.py", s, muts, "--", sys.executable, "-I", "tests/t.py"], capture_output=True)
    mode = stat.S_IMODE(os.stat(s + "/m.py").st_mode); emit("W3a permissions after a clean harness run (was 664)", oct(mode), mode != 0o664)
    slow = [sys.executable, "-I", "-c", "import sys,time\nt=open('m.py').read()\nsys.exit(0) if 'x + 1' in t else (time.sleep(40) or 1)"]
    p = subprocess.Popen([sys.executable, "-I", SRC + "/safe_mutate.py", s, muts, "--"] + slow, stdout=subprocess.PIPE, stderr=subprocess.PIPE); time.sleep(2.0); p.send_signal(signal.SIGTERM)
    try: p.communicate(timeout=20)
    except subprocess.TimeoutExpired: p.kill(); p.communicate()
    mode2 = stat.S_IMODE(os.stat(s + "/m.py").st_mode); emit("W3b permissions after SIGTERM mid-mutant (was 664)", [oct(mode2), p.returncode], mode2 != 0o664)
finally:
    for dp, dn, fn in os.walk(d):
        for n in dn + fn:
            try: os.chmod(os.path.join(dp, n), 0o777 if n in dn else 0o666)
            except OSError: pass
    shutil.rmtree(d, ignore_errors=True)
print("WEAKNESSES_PRESENT=%d/%d" % (sum(o["weakness_present"] for o in OUT), len(OUT)))
