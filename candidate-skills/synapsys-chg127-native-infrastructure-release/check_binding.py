#!/usr/bin/env python3
"""Completeness gate for release_binding.json (v3, after D009 retest HOLD N1/N2/N4).
COMPLETENESS helper, never a signer: it validates structure, types, ranges and evidence syntax. It cannot verify authority,
provenance or rights; that stays with D007/D009 and the existing release gate. Stage membership and field schemas are fixed
HERE, not read from the document under test."""
import json, math, re, sys
from datetime import datetime, timezone

STAGES = {
 "A": ["host","executor_identity","named_authenticated_executor","independent_signer_acceptor","release_and_authority_refs",
       "writer_fence_prestate","credential_custody","window_expiry","rollback"],
 "B": ["compose_project_name","image_digests","c3_archive","stage_record","second_reader_r2_r3","backup_restore_scripts",
       "specimen_caps_proposed","disk_quota_enforcement"],
 "C": ["production_resource_baseline_7d","abort_thresholds_proposed","load_script"]}
REQUIRED = [k for s in "ABC" for k in STAGES[s]]
OK = {"OBSERVED", "RESOLVED", "FROZEN"}
HEX64 = re.compile(r"^[0-9a-f]{64}$"); HEX16 = re.compile(r"^[0-9a-f]{16}$")
PLACEHOLDER = {"", "unverified", "unknown", "unresolved", "todo", "tbd", "n/a", "na", "none", "null", "x", "pending", "proposed"}
MAX = {"cpu": 1.0, "mem_gib": 1.5, "disk_gib": 10.0, "pids": 768}   # envelope; D007 may freeze lower, never higher
QUOTA_MECHANISMS = {"xfs-project-quota", "loop-volume-fixed-size", "lvm-thin-quota"}

def num(v, lo=None, hi=None, lo_open=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v): return False
    if lo is not None and (v <= lo if lo_open else v < lo): return False
    return hi is None or v <= hi
def s(v): return isinstance(v, str) and v.strip().lower() not in PLACEHOLDER
def hx(v, n=64): return isinstance(v, str) and bool((HEX64 if n == 64 else HEX16).match(v))
def iso(v):
    try:
        if not isinstance(v, str): return None
        return datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(timezone.utc) if "T" in v else None
    except ValueError: return None
def d(v, **req):
    return isinstance(v, dict) and all(k in v and f(v[k]) for k, f in req.items())

V = {
 "host": lambda v: d(v, vps_id=lambda x: isinstance(x, int) and not isinstance(x, bool) and x > 0, hostname=s, cpus=lambda x: num(x, 0, lo_open=True), memory_mb=lambda x: num(x, 0, lo_open=True)),
 "executor_identity": lambda v: d(v, uid=lambda x: isinstance(x, int) and not isinstance(x, bool) and x >= 0, gate_path=s, gate_sha256=hx, manifest_sha256=hx),
 "named_authenticated_executor": s,
 "independent_signer_acceptor": lambda v: d(v, key_id=lambda x: hx(x, 16), role=lambda x: x == "D009_ACCEPTOR", registered_by=s),
 "release_and_authority_refs": lambda v: d(v, release_id=s, cr=lambda x: isinstance(x, int) and not isinstance(x, bool) and x > 0, gpc6_ref=s),
 "writer_fence_prestate": lambda v: d(v, lease_id=s, epoch=lambda x: isinstance(x, int) and not isinstance(x, bool) and x >= 0, holder=s),
 "credential_custody": lambda v: d(v, custodian=s, status=lambda x: x in {"applicable_remediation_done", "not_applicable"}, secret_transfer=lambda x: x is False),
 "window_expiry": lambda v: d(v, start=lambda x: iso(x) is not None, end=lambda x: iso(x) is not None) and 0 < (iso(v["end"]) - iso(v["start"])).total_seconds() <= 86400,
 "rollback": s,
 "compose_project_name": lambda v: s(v) and bool(re.fullmatch(r"[a-z0-9][a-z0-9_-]{5,62}", v)),
 "image_digests": lambda v: isinstance(v, dict) and len(v) > 0 and all(s(k) and isinstance(x, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", x) for k, x in v.items()),
 "c3_archive": lambda v: d(v, sha256=hx, bytes=lambda x: isinstance(x, int) and not isinstance(x, bool) and x > 0, target=s),
 "stage_record": lambda v: d(v, sha256=hx, bytes=lambda x: isinstance(x, int) and not isinstance(x, bool) and x > 0),
 "second_reader_r2_r3": s,
 "backup_restore_scripts": lambda v: d(v, files=lambda f: isinstance(f, dict) and len(f) > 0 and all(s(k) and hx(x) for k, x in f.items())),
 "specimen_caps_proposed": lambda v: d(v, aggregate_cpu_cores=lambda x: num(x, 0, MAX["cpu"], True), aggregate_mem_GiB=lambda x: num(x, 0, MAX["mem_gib"], True),
        specimen_disk_quota_GiB=lambda x: num(x, 0, MAX["disk_gib"], True), pids_limit_total=lambda x: isinstance(x, int) and not isinstance(x, bool) and 0 < x <= MAX["pids"]),
 "disk_quota_enforcement": lambda v: d(v, mechanism=lambda x: x in QUOTA_MECHANISMS, quota_gib=lambda x: num(x, 0, MAX["disk_gib"], True), verified_by=s),
 "production_resource_baseline_7d": lambda v: d(v, mem_used_max_GiB=lambda x: num(x, 0, 8), cpu_pct_hourly_max=lambda x: num(x, 0, 100), disk_used_max_GiB=lambda x: num(x, 0, 100),
        swap_in_observed=lambda x: num(x, 0), prod_p95_latency_s=lambda x: num(x, 0, lo_open=True)),
 "abort_thresholds_proposed": lambda v: d(v, host_mem_used_GiB_gt=lambda x: num(x, 0, 8, True), host_cpu_5min_avg_pct_gt=lambda x: num(x, 0, 100, True),
        root_disk_free_GiB_lt=lambda x: num(x, 0, 100, True), prod_p95_latency_x_baseline_gt=lambda x: num(x, 1, lo_open=True)),
 "load_script": lambda v: d(v, files=lambda f: isinstance(f, dict) and len(f) > 0 and all(s(k) and hx(x) for k, x in f.items())),
}

def evidence_ok(ev):
    if not isinstance(ev, dict) or not s(ev.get("source")) or iso(ev.get("observed_at")) is None: return False
    if hx(ev.get("sha256", "")): return True
    r = ev.get("ref"); return isinstance(r, str) and s(r) and len(r) >= 8 and ("/" in r or "#" in r)

def schema_errors(doc):
    f = doc.get("fields"); e = []
    if not isinstance(f, dict): return ["fields missing"]
    if set(f) != set(REQUIRED): e.append(f"field set differs: missing={sorted(set(REQUIRED)-set(f))} extra={sorted(set(f)-set(REQUIRED))}")
    if doc.get("stages") != STAGES: e.append("document stage membership differs from the fixed stages in this checker")
    return e

def evaluate(doc, stage=None):
    errs = [("SCHEMA", m) for m in schema_errors(doc)]
    if errs: return errs
    out = []
    for k in (STAGES[stage] if stage else REQUIRED):
        f = doc["fields"][k]
        if not isinstance(f, dict): out.append((k, "not an object")); continue
        if f.get("state") not in OK: out.append((k, f"state {f.get('state')!r} not bound")); continue
        if not V[k](f.get("value")): out.append((k, "value fails field schema")); continue
        if not evidence_ok(f.get("evidence")): out.append((k, "evidence identity invalid (source, ISO observed_at, sha256|ref)"))
    return out

def cumulative(doc, stage):
    return [x for st in "ABC"[: "ABC".index(stage) + 1] for x in evaluate(doc, st)]

if __name__ == "__main__":
    stage = sys.argv[2] if len(sys.argv) > 2 else None
    doc = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "release_binding.json"))
    if stage and stage not in STAGES: sys.exit("stage must be A, B or C")
    m = cumulative(doc, stage) if stage else evaluate(doc)
    for k, r in m: print(f"UNBOUND {k:32s} {r}")
    print(f"stage={stage or 'ALL'} unbound={len(m)}; complete={not m}  (completeness only; NOT a signature or authority check)")
    sys.exit(1 if m else 0)
