#!/usr/bin/env python3
"""C: no-provider 1/3/10 distinct-request capacity runner with abort thresholds and an independent watchdog.
target: callable(request_id)->None (isolated specimen only). metrics: callable()->dict(host_mem_GiB,cpu_5min_pct,root_free_GiB,swap_in,prod_p95_x).
Thresholds come from release_binding.json abort_thresholds_proposed once D007 freezes them; none are enforced here by guess."""
import threading, time, statistics, subprocess, sys, os

class Abort(Exception):
    pass

REQ = ("host_mem_GiB", "cpu_5min_pct", "root_free_GiB", "swap_in", "prod_p95_x")

def breached(m, th):
    r = []
    if not isinstance(m, dict) or any(k not in m or m[k] is None for k in REQ):
        return ["metrics_missing"]   # stop on missing metrics (D009)
    if m["host_mem_GiB"] > th["host_mem_used_GiB_gt"]: r.append("mem")
    if m["cpu_5min_pct"] > th["host_cpu_5min_avg_pct_gt"]: r.append("cpu")
    if m["root_free_GiB"] < th["root_disk_free_GiB_lt"]: r.append("disk")
    if m["swap_in"] > 0: r.append("swap")
    if m["prod_p95_x"] > th["prod_p95_latency_x_baseline_gt"]: r.append("prod_latency")
    return r

def run_level(n, target, metrics, th, seen_ids, single_flight_cap=1):
    sem = threading.BoundedSemaphore(single_flight_cap)
    lat, errs, lock = [], [], threading.Lock()
    stop = threading.Event(); aborted = []
    def mon():
        while not stop.is_set():
            try: b = breached(metrics(), th)
            except Exception: b = ["metrics_missing"]
            if b: aborted.extend(b); stop.set()
            time.sleep(0.01)
    mt = threading.Thread(target=mon, daemon=True); mt.start()
    def one(i):
        rid = f"req-{n}-{i}"
        with lock:
            if rid in seen_ids: errs.append(("duplicate", rid)); return
            seen_ids.add(rid)
        if stop.is_set(): return
        with sem:
            t = time.monotonic()
            try: target(rid)
            except Exception as e: errs.append((type(e).__name__, rid)); return
            with lock: lat.append(time.monotonic() - t)
    ts = [threading.Thread(target=one, args=(i,)) for i in range(n)]
    w = time.monotonic()
    for t in ts: t.start()
    for t in ts: t.join()
    stop.set(); mt.join()
    wall = time.monotonic() - w
    return {"requests": n, "completed": len(lat), "errors": errs, "aborted_on": aborted,
            "p50_s": round(statistics.median(lat), 4) if lat else None, "max_s": round(max(lat), 4) if lat else None,
            "wall_s": round(wall, 4), "throughput_per_s": round(len(lat) / wall, 2) if wall else None}

def run(target, metrics, th, levels=(1, 3, 10)):
    seen, out = set(), []
    for n in levels:
        r = run_level(n, target, metrics, th, seen); out.append(r)
        if r["aborted_on"]: break   # stop and let the caller clean up
    return out

def watchdog_cmd(parent_pid, teardown_argv, grace=0.05):
    """Independent watchdog process: tears the specimen down if the executor pid disappears."""
    code = ("import os,time,subprocess,sys\n"
            f"pid={parent_pid}\n"
            "while True:\n"
            "    try: os.kill(pid,0)\n"
            "    except OSError: break\n"
            f"    time.sleep({grace})\n"
            f"subprocess.run({teardown_argv!r})\n")
    return [sys.executable, "-I", "-c", code]
