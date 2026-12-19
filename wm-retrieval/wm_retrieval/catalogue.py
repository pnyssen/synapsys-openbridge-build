"""Catalogue coverage matrix, inheritance conformance and bypass scan.
Inputs are READ-ONLY snapshots of the Odoo Service Catalogue; nothing here writes Odoo."""
import json, re, os
from collections import defaultdict

BEHAVIOURS = ["root_relative_path", "bounded_retry_two_failed_attempts", "hash_or_sha256",
              "parent_listing_before_absence", "search_miss_not_absence", "event_record"]
MECHANISM_STATE = "NOT_INSTALLED"   # sp_retrieve (server) and wm_retrieval (client) are candidates

def parse_runs(enc):
    out = []
    for tok in enc.split():
        m = re.fullmatch(r"(\d+)([acfhdw])([01])(?:r(\d))?(?:f(\d))?(W)?", tok)
        if not m: raise ValueError(f"bad run token {tok}")
        out.append({"svc": int(m[1]), "state": m[2], "rv": m[3] == "1", "retry": int(m[4] or 0),
                    "fb": int(m[5] or 0), "wm_provider": bool(m[6])})
    return out

def load(path): return json.load(open(path, encoding="utf-8"))

def run_stats(runs):
    st = defaultdict(lambda: {"runs": 0, "failed": 0, "held": 0, "return_invalid": 0, "retry_runs": 0, "fallback_runs": 0, "wm_provider_runs": 0})
    for r in runs:
        s = st[r["svc"]]; s["runs"] += 1; s["failed"] += r["state"] == "f"; s["held"] += r["state"] == "h"
        s["return_invalid"] += not r["rv"]; s["retry_runs"] += r["retry"] > 0; s["fallback_runs"] += r["fb"] > 0
        s["wm_provider_runs"] += r["wm_provider"]
    return st

def build_matrix(snap):
    runs = parse_runs(snap["runs_encoded"]); st = run_stats(runs); hits = snap["spec_hits"]
    rows = []
    for r in snap["rows"]:
        i = r["id"]; s = st.get(i, {"runs": 0})
        dep = r["status"] == "deprecated"
        spec = {b: ("EXEMPT_DEPRECATED" if dep else ("SPECIFIED_IN_ROW_TEXT" if i in hits.get(b, []) else "NOT_FOUND_IN_ROW"))
                for b in BEHAVIOURS if b != "event_record"}
        spec["event_record"] = "EXEMPT_DEPRECATED" if dep else "NO_STRUCTURED_FIELD"
        if s.get("wm_provider_runs"): uses = "OBSERVED_IN_RUN_PROVIDER_TEXT"
        elif i in hits["working_memory_mentioned"]: uses = "TEXT_MENTION_ONLY"
        else: uses = "UNKNOWN"
        rows.append({"code": r["code"], "status": r["status"], "method": r["method"], "uses_wm_retrieval": uses,
                     "specified": spec, "enforced": "EXEMPT_DEPRECATED" if dep else MECHANISM_STATE,
                     "observed_working": "NOT_OBSERVED" , "runs": s.get("runs", 0),
                     "non_clean_runs": s.get("failed", 0) + s.get("held", 0), "inherits_overlay_70": 70 in r["canon"]})
    return {"rows": rows, "runs_total": len(runs), "run_ids_with_retry": sum(r["retry"] > 0 for r in runs),
            "run_ids_with_fallback": sum(r["fb"] > 0 for r in runs)}

def summarise(matrix):
    live = [r for r in matrix["rows"] if r["status"] != "deprecated"]
    n = len(live); s = {"live_rows": n}
    for b in BEHAVIOURS:
        s[b] = sum(r["specified"][b] == "SPECIFIED_IN_ROW_TEXT" for r in live)
    s["enforced"] = sum(r["enforced"] not in (MECHANISM_STATE,) for r in live)
    s["observed_working"] = sum(r["observed_working"] == "OBSERVED_WORKING" for r in live)
    s["rows_with_zero_runs"] = [r["code"] for r in live if r["runs"] == 0]
    s["rows_without_overlay_70"] = [r["code"] for r in live if not r["inherits_overlay_70"]]
    s["rows_without_method"] = [r["code"] for r in live if r["method"] is None]
    return s

def conformance(snap, patch):
    """Fail any live Service that would not receive the clause by inheritance, and any per-service copy of it."""
    problems = []
    overlay = patch["inheritance"]["carrier_canonical_library_id"]
    attach = set(patch["inheritance"]["attach_carrier_to_rows"])
    for r in snap["rows"]:
        if r["status"] == "deprecated": continue
        if overlay not in r["canon"] and r["code"] not in attach:
            problems.append(f"{r['code']}: neither linked to canonical {overlay} nor in attach list")
    codes = {r["code"] for r in snap["rows"]}
    for c in attach:
        if c not in codes: problems.append(f"attach list names unknown row {c}")
    marker = patch["clause_marker"]
    copies = [k for k, v in patch.get("additive_text", {}).items() if marker in v]
    if len(copies) != 0 or patch["clause_text"].count(marker) != 1:
        problems.append(f"clause must exist once in the carrier only; per-row copies={copies}")
    for need in ("sp_retrieve", "verifies", "parent", "event"):
        if need not in patch["clause_text"].lower(): problems.append(f"clause lacks required element: {need}")
    return problems

BYPASS = [re.compile(p) for p in (r"graph\.microsoft\.com/.*drives", r"\bsp_read_bytes\b", r"\bsp_read\b", r"\bread_resource\b")]
APPROVED = ("sharepoint_mcp.py", "/wm_retrieval/", "/tests/", "catalogue.py")

def bypass_scan(paths):
    """Lines that direct a lane to read WM by a route other than sp_retrieve. Instruction files are scanned as text."""
    hits = []
    for base in paths:
        files = [base] if os.path.isfile(base) else [os.path.join(d, f) for d, _, fs in os.walk(base) for f in fs]
        for f in files:
            if any(a in f.replace("\\", "/") for a in APPROVED) or not f.endswith((".py", ".sh", ".md", ".txt", ".json", ".js")): continue
            try: lines = open(f, encoding="utf-8").read().splitlines()
            except Exception: continue
            for n, line in enumerate(lines, 1):
                if any(p.search(line) for p in BYPASS) and "sp_retrieve" not in line:
                    hits.append((f, n, line.strip()[:120]))
    return hits
