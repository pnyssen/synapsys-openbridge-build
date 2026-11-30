"""Offline binding proposal: V20 synapsys.service -> native pattern_ids / canon_ids.

Hub Priority 3 (L14/L16). Pure function over a read-only snapshot. It never
imports an Odoo client and never writes; applying the proposal is a protected
write that needs a CHG plus a D007 release.

Rules (no guessing):
  * a service's V19 pattern code resolves only by EXACT match on pattern.v19_id;
  * a code with no match is reported UNRESOLVED, never mapped to a neighbour;
  * duplicate v19_id across V20 patterns -> refuse the whole proposal;
  * only lifecycle == 'active' services are proposed;
  * canon is proposed only as the union of resolved patterns' canon_ids;
  * method coherence = service.method_id in pattern.method_ids (reported, not enforced);
  * a service with no method_id is flagged L14.
"""
import argparse, hashlib, json, sys
from pathlib import Path

SPECIMENS = ("SB-02", "SC-04")


class DuplicateV19Id(ValueError):
    pass


def _rows(snapshot, key):
    cols = snapshot[f"{key[:-1]}_columns"]
    return [dict(zip(cols, r)) for r in snapshot[key]]


def _codes(raw):
    out = []
    for tok in (raw or "").split(","):
        tok = tok.strip()
        if tok:
            out.append(int(tok))
    return out


def build_proposal(snapshot, existing_links=None):
    """existing_links: {service_code: {'pattern_ids': [...], 'canon_ids': [...]}}"""
    existing_links = existing_links or {}
    patterns = _rows(snapshot, "patterns")
    by_v19 = {}
    for p in patterns:
        v = p["v19_id"]
        if v in by_v19:
            raise DuplicateV19Id(f"v19_id {v} maps to V20 patterns {by_v19[v]['id']} and {p['id']}")
        by_v19[v] = p
    proposals = []
    for s in sorted(_rows(snapshot, "services"), key=lambda r: r["code"]):
        if s["lifecycle"] != "active":
            continue
        codes = _codes(s["pattern_codes_v19"])
        resolved = [by_v19[c] for c in codes if c in by_v19]
        unresolved = [c for c in codes if c not in by_v19]
        pat_ids = sorted({p["id"] for p in resolved})
        canon_ids = sorted({c for p in resolved for c in (p["canon_ids"] or [])})
        mid = s["method_id"]
        coherent = sorted(p["code"] for p in resolved if mid is not None and mid in (p["method_ids"] or []))
        have = existing_links.get(s["code"], {})
        add_p = sorted(set(pat_ids) - set(have.get("pattern_ids", [])))
        add_c = sorted(set(canon_ids) - set(have.get("canon_ids", [])))
        flags = []
        if mid is None:
            flags.append("L14_NO_METHOD")
        if not codes:
            flags.append("NO_V19_PATTERN_CODES")
        if unresolved:
            flags.append("UNRESOLVED_V19_CODES")
        if resolved and not canon_ids:
            flags.append("NO_CANON_DERIVABLE")
        if mid is not None and resolved and not coherent:
            flags.append("METHOD_NOT_IN_ANY_PATTERN")
        proposals.append({
            "service": s["code"], "service_id": s["id"], "method_id": mid,
            "v19_codes": codes, "unresolved_v19_codes": unresolved,
            "propose_pattern_ids_add": add_p, "propose_canon_ids_add": add_c,
            "method_coherent_patterns": coherent,
            "method_coherence": f"{len(coherent)}/{len(resolved)}",
            "flags": flags,
        })
    return {
        "writes": [],
        "authority": "PROPOSAL ONLY. Applying is a protected V20 write: CHG + D007 release, RUN_LOCK, prestate, readback.",
        "specimens": [p for p in proposals if p["service"] in SPECIMENS],
        "services": proposals,
        "summary": {
            "active_services": len(proposals),
            "with_pattern_proposal": sum(1 for p in proposals if p["propose_pattern_ids_add"]),
            "with_canon_proposal": sum(1 for p in proposals if p["propose_canon_ids_add"]),
            "l14_no_method": sorted(p["service"] for p in proposals if "L14_NO_METHOD" in p["flags"]),
            "unresolved_codes": sorted({c for p in proposals for c in p["unresolved_v19_codes"]}),
        },
    }


def render(snapshot_path):
    snap = json.loads(Path(snapshot_path).read_text())
    prop = build_proposal(snap)
    prop["snapshot"] = {"path": Path(snapshot_path).name,
                        "sha256": hashlib.sha256(Path(snapshot_path).read_bytes()).hexdigest()}
    return json.dumps(prop, indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot")
    ap.add_argument("out")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = render(a.snapshot)
    if a.check:
        ok = Path(a.out).exists() and Path(a.out).read_text() == text
        print("OK" if ok else "STALE"); sys.exit(0 if ok else 1)
    Path(a.out).write_text(text); print("wrote", a.out)
