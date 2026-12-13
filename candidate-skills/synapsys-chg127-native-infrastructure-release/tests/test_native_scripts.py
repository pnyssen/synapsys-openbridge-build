import os, sys, json, hashlib, subprocess, time, pytest
H = os.path.dirname(os.path.dirname(__file__)); sys.path.insert(0, H)
import artefact_transfer as T, specimen_drill as S, capacity_runner as C

def mk(tmp, data=b"archive-bytes"):
    p = tmp / "src.bin"; p.write_bytes(data); return p, hashlib.sha256(data).hexdigest(), len(data)

def test_transfer_ok_and_receipt(tmp_path):
    p, h, n = mk(tmp_path); d = tmp_path / "dst.bin"
    r = T.transfer(str(p), str(d), h, n, str(tmp_path / "r.json"))
    assert r["verified_after_write"] and d.read_bytes() == p.read_bytes()

@pytest.mark.parametrize("case", ["hash", "size", "exists", "symlink", "malformed"])
def test_transfer_refusals(tmp_path, case):
    p, h, n = mk(tmp_path); d = tmp_path / "dst.bin"; src = str(p)
    if case == "hash": h = "0" * 64
    if case == "size": n += 1
    if case == "exists": d.write_bytes(b"x")
    if case == "symlink": l = tmp_path / "l"; l.symlink_to(p); src = str(l)
    if case == "malformed": h = "zz"
    with pytest.raises(T.Refused): T.transfer(src, str(d), h, n, str(tmp_path / "r.json"))
    assert not list(tmp_path.glob("dst.bin.part.*"))
    if case != "exists": assert not d.exists()

def mkstore(tmp):
    root = tmp / "spec"; fs = root / "filestore"; fs.mkdir(parents=True)
    (fs / "a").write_bytes(b"1"); (fs / "b").write_bytes(b"2"); return str(root), str(fs), str(root / "bak")

def test_drill_capture_mutate_rollback(tmp_path):
    root, fs, bak = mkstore(tmp_path)
    c = S.capture(root, fs, bak)
    open(fs + "/a", "wb").write(b"CORRUPT"); os.unlink(fs + "/b")
    assert S.manifest_hash(S.tree_manifest(fs)) != c["manifest_sha256"]
    r = S.rollback(root, fs, bak, c["manifest_sha256"])
    assert r["restored_matches_capture"]
    S.teardown(root, fs, bak); assert not os.path.exists(fs)

def test_drill_refuses_outside_root_and_tampered_backup(tmp_path):
    root, fs, bak = mkstore(tmp_path)
    prod = tmp_path / "prod"; prod.mkdir()
    with pytest.raises(S.Refused): S.capture(root, str(prod), bak)
    with pytest.raises(S.Refused): S.teardown(root, str(prod))
    with pytest.raises(S.Refused): S.teardown(root, root)
    c = S.capture(root, fs, bak); open(bak + "/a", "wb").write(b"tamper")
    with pytest.raises(S.Refused): S.rollback(root, fs, bak, c["manifest_sha256"])

TH = {"host_mem_used_GiB_gt": 6.0, "host_cpu_5min_avg_pct_gt": 60, "root_disk_free_GiB_lt": 30, "prod_p95_latency_x_baseline_gt": 2.0}
OKM = lambda: {"host_mem_GiB": 4.0, "cpu_5min_pct": 10, "root_free_GiB": 50, "swap_in": 0, "prod_p95_x": 1.0}

def test_capacity_levels_no_duplicates_single_flight():
    inflight = [0]; peak = [0]
    import threading; lk = threading.Lock()
    def tgt(_):
        with lk: inflight[0] += 1; peak[0] = max(peak[0], inflight[0])
        time.sleep(0.005)
        with lk: inflight[0] -= 1
    out = C.run(tgt, OKM, TH)
    assert [o["completed"] for o in out] == [1, 3, 10] and all(not o["errors"] for o in out) and peak[0] == 1

@pytest.mark.parametrize("k,v,tag", [("host_mem_GiB", 6.5, "mem"), ("cpu_5min_pct", 70, "cpu"), ("root_free_GiB", 20, "disk"), ("swap_in", 1, "swap"), ("prod_p95_x", 3, "prod_latency")])
def test_capacity_aborts_on_each_threshold(k, v, tag):
    m = lambda: {**OKM(), k: v}
    out = C.run(lambda _: time.sleep(0.05), m, TH)
    assert tag in out[0]["aborted_on"] and len(out) == 1

def test_watchdog_tears_down_on_executor_death(tmp_path):
    flag = tmp_path / "torn"
    ex = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(30)"])
    wd = subprocess.Popen(C.watchdog_cmd(ex.pid, ["touch", str(flag)]))
    time.sleep(0.2); assert not flag.exists()
    ex.kill(); ex.wait(); wd.wait(timeout=5)
    assert flag.exists()

def test_capacity_aborts_on_missing_or_failing_metrics():
    out = C.run(lambda _: time.sleep(0.05), lambda: {"host_mem_GiB": 4.0}, TH)
    assert "metrics_missing" in out[0]["aborted_on"]
    def boom(): raise RuntimeError("x")
    out = C.run(lambda _: time.sleep(0.05), boom, TH)
    assert "metrics_missing" in out[0]["aborted_on"]
