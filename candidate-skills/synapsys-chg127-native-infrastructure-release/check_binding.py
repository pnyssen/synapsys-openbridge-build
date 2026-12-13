#!/usr/bin/env python3
"""Completeness gate for release_binding.json (v2, after D009 HOLD 7e0f8b3c...).
This is a COMPLETENESS helper, never a signer: it cannot verify authority. Signing needs the separate D007/D009 gate.
Closed schema: exact required field set, exact stage partition, typed non-empty values, evidence identity per bound field."""
import json, re, sys

REQUIRED = ["host","production_resource_baseline_7d","executor_identity","named_authenticated_executor","independent_signer_acceptor",
 "second_reader_r2_r3","release_and_authority_refs","compose_project_name","image_digests","c3_archive","stage_record","writer_fence_prestate",
 "credential_custody","specimen_caps_proposed","abort_thresholds_proposed","backup_restore_scripts","load_script","window_expiry","rollback",
 "disk_quota_enforcement"]
OK = {"OBSERVED", "RESOLVED", "FROZEN"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def _empty(v):
    return v is None or v is False or (isinstance(v, (str, list, dict, tuple)) and len(v) == 0) or (isinstance(v, str) and not v.strip())

def _evidence_ok(ev):
    if not isinstance(ev, dict): return False
    src = ev.get("source"); at = ev.get("observed_at")
    if not (isinstance(src, str) and src.strip() and isinstance(at, str) and at.strip()): return False
    return bool(HEX64.match(str(ev.get("sha256", "")))) or (isinstance(ev.get("ref"), str) and ev["ref"].strip() != "")

def schema_errors(doc):
    e = []
    f = doc.get("fields"); st = doc.get("stages")
    if not isinstance(f, dict) or not isinstance(st, dict): return ["fields/stages missing"]
    if set(f) != set(REQUIRED): e.append(f"field set differs: missing={sorted(set(REQUIRED)-set(f))} extra={sorted(set(f)-set(REQUIRED))}")
    flat = [k for v in st.values() if isinstance(v, list) for k in v]
    if sorted(flat) != sorted(REQUIRED) or set(st) != {"A", "B", "C"}: e.append("stages must be exactly A,B,C partitioning the required fields")
    return e

def evaluate(doc, stage=None):
    """returns list of (field, reason). Empty list == complete for that stage."""
    errs = [("SCHEMA", m) for m in schema_errors(doc)]
    if errs: return errs
    keys = doc["stages"][stage] if stage else REQUIRED
    out = []
    for k in keys:
        f = doc["fields"][k]
        if not isinstance(f, dict): out.append((k, "not an object")); continue
        if f.get("state") not in OK: out.append((k, f"state {f.get('state')!r} not bound")); continue
        if _empty(f.get("value")): out.append((k, "empty value")); continue
        if not _evidence_ok(f.get("evidence")): out.append((k, "no evidence identity (source, observed_at, sha256|ref)"))
    return out

if __name__ == "__main__":
    stage = sys.argv[2] if len(sys.argv) > 2 else None
    doc = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "release_binding.json"))
    if stage and stage not in ("A", "B", "C"): sys.exit("stage must be A, B or C")
    m = list(evaluate(doc, stage)) if not stage else [x for s in "ABC"[: "ABC".index(stage) + 1] for x in evaluate(doc, s)]
    for k, r in m: print(f"UNBOUND {k:32s} {r}")
    print(f"stage={stage or 'ALL'} unbound={len(m)}; complete={not m}  (completeness only; NOT a signature or authority check)")
    sys.exit(1 if m else 0)
