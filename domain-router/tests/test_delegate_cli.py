import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import delegate_runtime as R

def setup(tmp):
    g = os.path.join(ROOT, "steward_delegation_grant_v0.1.json"); G = R.parse_grant(open(g, "rb").read())
    rat = tmp / "rat.json"; rat.write_text(json.dumps({"grant_id": G["grant_id"], "grant_sha256": G["_sha256"], "ratified_by": "Phil", "steward_message_id": "m"}))
    rev = tmp / "rev.jsonl"; rev.write_bytes(b"")
    req = tmp / "req.json"; req.write_text(json.dumps({"domain": "D004", "decision_class": "DC1_ORDER", "summary": "s", "reversible": True, "invoker": "carrier_5min", "request_id": "c1"}))
    return ["python3", os.path.join(ROOT, "delegate_cli.py"), "--root", str(tmp / "rt"), "--grant", g, "--ratification", str(rat), "--revocations", str(rev), "--anchors", str(tmp / "an"), str(req)], rev

def run(cmd): return subprocess.run(cmd, capture_output=True, text=True, cwd="/")

def test_cli_decides_then_revocation_stops_next_process(tmp_path):
    cmd, rev = setup(tmp_path); p = run(cmd); r = json.loads(p.stdout)
    assert p.returncode == 0 and r["outcome"] == "DECIDED_ALLOW"
    rev.write_text('{"grant_id":"SDG-20261219-001"}\n')
    (tmp_path / "req.json").write_text(json.dumps({"domain": "D004", "decision_class": "DC1_ORDER", "summary": "s2", "reversible": True, "invoker": "carrier_5min", "request_id": "c2"}))
    p = run(cmd); assert p.returncode == 0 and json.loads(p.stdout)["outcome"] == "RECOMMEND_ONLY"
def test_cli_missing_revocation_file_fails_closed(tmp_path):
    cmd, rev = setup(tmp_path); rev.unlink(); p = run(cmd); assert json.loads(p.stdout)["outcome"] == "RECOMMEND_ONLY"
def test_cli_custody_failure_exit_3_and_no_append(tmp_path):
    cmd, _ = setup(tmp_path); run(cmd)
    for f in os.listdir(tmp_path / "an"): os.remove(tmp_path / "an" / f)
    before = open(tmp_path / "rt" / "AUDIT.jsonl", "rb").read(); p = run(cmd)
    assert p.returncode == 3 and open(tmp_path / "rt" / "AUDIT.jsonl", "rb").read() == before
def test_cli_bad_request_exit_2(tmp_path):
    cmd, _ = setup(tmp_path); cmd[-1] = str(tmp_path / "missing.json"); assert run(cmd).returncode == 2
def test_cli_parallel_processes_respect_limit(tmp_path):
    g = open(os.path.join(ROOT, "steward_delegation_grant_v0.1.json"), "rb").read().replace(b'"max_decisions_per_day": 50', b'"max_decisions_per_day": 3')
    gp = tmp_path / "g.json"; gp.write_bytes(g); G = R.parse_grant(g)
    rat = tmp_path / "rat.json"; rat.write_text(json.dumps({"grant_id": G["grant_id"], "grant_sha256": G["_sha256"], "ratified_by": "Phil", "steward_message_id": "m"}))
    rev = tmp_path / "rev.jsonl"; rev.write_bytes(b""); procs = []
    for i in range(8):
        rq = tmp_path / f"q{i}.json"; rq.write_text(json.dumps({"domain": "D004", "decision_class": "DC1_ORDER", "summary": f"s{i}", "reversible": True, "invoker": "carrier_5min", "request_id": f"p{i}"}))
        procs.append(subprocess.Popen(["python3", os.path.join(ROOT, "delegate_cli.py"), "--root", str(tmp_path / "rt"), "--grant", str(gp), "--ratification", str(rat), "--revocations", str(rev), "--anchors", str(tmp_path / "an"), str(rq)], stdout=subprocess.PIPE, text=True, cwd="/"))
    outs = [json.loads(p.communicate()[0])["outcome"] for p in procs]
    assert outs.count("DECIDED_ALLOW") == 3 and len(outs) == 8
