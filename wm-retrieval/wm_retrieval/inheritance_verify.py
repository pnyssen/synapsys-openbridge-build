"""Inheritance verification for [WMR-INHERIT-V1] / [EXEC-GATE-V1] (CANDIDATE; offline-tested; NOT run against a post-apply state).
Pure function over READ-ONLY evidence gathered by D007 (procedure in data/INHERITANCE_VERIFICATION_PROCEDURE_20261219_v1.md).
Returns problems; empty list = inheritance holds. Fails closed when any input is missing."""
import hashlib

def verify(ev, clauses):
    """ev: {carrier:{id,x_file_path,x_sha256,x_version,x_supersession_of}, carrier_bytes:bytes|None, superseded:{id,x_file_path,x_sha256}|None,
            live_rows:[{code,status}], linked_codes:[codes linked to carrier], row_texts:{code:str of all text fields}}
       clauses: [{marker, clause_sha256, clause_text}]"""
    P = []
    c, b = ev.get("carrier"), ev.get("carrier_bytes")
    if not c: return ["NO_CARRIER_RECORD"]
    if b is None: return ["NO_CARRIER_BYTES (retrieval receipt missing)"]
    if hashlib.sha256(b).hexdigest() != c.get("x_sha256"): P.append("CARRIER_SHA_MISMATCH: file bytes do not match the Odoo record")
    text = b.decode("utf-8", "replace")
    for cl in clauses:
        m = cl["marker"]; n = text.count(m)
        if n != 1: P.append(f"{m}: appears {n} times in carrier (must be exactly 1)")
        elif cl["clause_text"].strip() not in text: P.append(f"{m}: carrier text differs from the ratified clause text")
        if hashlib.sha256((cl["clause_text"].strip() + "\n").encode()).hexdigest() != cl["clause_sha256"]:
            P.append(f"{m}: ratified clause text does not match its pinned sha256")
        copies = sorted(k for k, v in ev.get("row_texts", {}).items() if m in v)
        if copies: P.append(f"{m}: copied into Service rows {copies} (inherit once, do not copy)")
    s = ev.get("superseded")
    if not s: P.append("NO_SUPERSEDED_RECORD: cannot show the carrier was versioned, not overwritten")
    else:
        if c.get("x_supersession_of") != s.get("id"): P.append("carrier does not name the previous overlay as x_supersession_of")
        if c.get("x_sha256") == s.get("x_sha256"): P.append("carrier sha256 equals the previous overlay: no new version was made")
    linked = set(ev.get("linked_codes", []))
    for r in ev.get("live_rows", []):
        if r.get("status") == "deprecated": continue
        if r["code"] not in linked: P.append(f"{r['code']}: live Service not linked to the carrier")
    if not ev.get("live_rows"): P.append("NO_LIVE_ROWS")
    return P
