#!/usr/bin/env python3
"""C: no-provider 1/3/10 distinct-request capacity runner (v3, after D009 retest N3).
target: callable(request_id)->None (isolated specimen only).
metrics: callable()->dict with finite typed values and an `observed_at` epoch-seconds stamp (fresh within MAX_AGE_S):
  host_mem_GiB, cpu_5min_pct, root_free_GiB, swap_in, prod_p95_x, observed_at.
Admission is ATOMIC: every request takes a fresh, valid, in-threshold sample under the admission lock immediately before it starts.
A request already running when a fault appears cannot be interrupted here (documented limit); no request STARTS after an abort.
Thresholds come from release_binding.json once D007 freezes them; none are enforced here by guess."""
import math, statistics, sys, threading, time

MAX_AGE_S = 5.0
REQ = ("host_mem_GiB", "cpu_5min_pct", "root_free_GiB", "swap_in", "prod_p95_x")

def _fin(v, lo=0.0):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v >= lo

def validate(m, now):
    """-> list of reasons; empty means a valid, fresh sample."""
    if not isinstance(m, dict): return ["metrics_missing"]
    if any(k not in m or m[k] is None for k in REQ + ("observed_at",)): return ["metrics_missing"]
    r = []
    if not all(_fin(m[k]) for k in REQ + ("observed_at",)) or m["prod_p95_x"] <= 0: r.append("metrics_invalid")
    elif not (0 <= now - m["observed_at"] <= MAX_AGE_S): r.append("metrics_stale")
    return r

def breached(m, th, now):
    bad = validate(m, now)
    if bad: return bad
    r = []
    if m["host_mem_GiB"] > th["host_mem_used_GiB_gt"]: r.append("mem")
    if m["cpu_5min_pct"] > th["host_cpu_5min_avg_pct_gt"]: r.append("cpu")
    if m["root_free_GiB"] < th["root_disk_free_GiB_lt"]: r.append("disk")
    if m["swap_in"] > 0: r.append("swap")
    if m["prod_p95_x"] > th["prod_p95_latency_x_baseline_gt"]: r.append("prod_latency")
    return r

def _sample(metrics, th, clock):
    try: return breached(metrics(), th, clock())
    except Exception: return ["metrics_missing"]

def run_level(n, target, metrics, th, seen_ids, single_flight_cap=1, clock=time.time):
    sem = threading.BoundedSemaphore(single_flight_cap)
    admit = threading.Lock(); lat, errs, aborted = [], [], []
    stop = threading.Event(); lock = threading.Lock()
    pre = _sample(metrics, th, clock)             # synchronous preflight: zero admissions if invalid
    if pre:
        return {"requests": n, "completed": 0, "errors": [], "aborted_on": pre, "admitted": 0, "p50_s": None, "max_s": None, "wall_s": 0.0, "throughput_per_s": None}
    def mon():
        while not stop.is_set():
            b = _sample(metrics, th, clock)
            if b:
                with lock: aborted.extend(x for x in b if x not in aborted)
                stop.set()
            time.sleep(0.01)
    mt = threading.Thread(target=mon, daemon=True); mt.start()
    admitted = [0]
    def one(i):
        rid = f"req-{n}-{i}"
        with lock:
            if rid in seen_ids: errs.append(("duplicate", rid)); return
            seen_ids.add(rid)
        with sem:                                  # queued requests wait here...
            with admit:                            # ...and are re-checked atomically at the moment of admission
                if stop.is_set(): return
                b = _sample(metrics, th, clock)
                if b:
                    with lock: aborted.extend(x for x in b if x not in aborted)
                    stop.set(); return
                admitted[0] += 1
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
    return {"requests": n, "completed": len(lat), "admitted": admitted[0], "errors": errs, "aborted_on": aborted,
            "p50_s": round(statistics.median(lat), 4) if lat else None, "max_s": round(max(lat), 4) if lat else None,
            "wall_s": round(wall, 4), "throughput_per_s": round(len(lat) / wall, 2) if wall else None}

def run(target, metrics, th, levels=(1, 3, 10), clock=time.time):
    seen, out = set(), []
    for n in levels:
        r = run_level(n, target, metrics, th, seen, clock=clock); out.append(r)
        if r["aborted_on"]: break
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
