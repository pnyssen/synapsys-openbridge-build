"""Run the Hub's L01-L20 predicates (vendored, hash-pinned, pure) on read-only V20 evidence and on the SIMULATED post-proposal case.

Live rows are OBSERVED (read-only). The 'after proposal' row is SIMULATED from SERVICE_PATTERN_BINDING_PROPOSAL_20261130.json:
it shows what L16 would read if the proposal were applied; it is not an observation and not a release.
"""
import hashlib, importlib.util, json, sys
from pathlib import Path

HERE = Path(__file__).parent


def load_checks(path=HERE / "hub_checks_v1.py", expect=None):
    data = path.read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if expect and got != expect:
        raise ValueError(f"hub_checks_v1.py sha256 {got} != pinned {expect}")
    spec = importlib.util.spec_from_file_location("hub_checks_v1", path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def simulated_after_proposal(evidence, proposal):
    sc04 = next(s for s in proposal["services"] if s["service"] == "SC-04")
    ev = json.loads(json.dumps(evidence))
    ev["source_identity"] = "SIMULATED: live evidence + SC-04 pattern_ids from the binding proposal; NOT observed"
    ev["facts"]["L16"] = {"priority_pattern_link_count": len(sc04["propose_pattern_ids_add"])}
    return ev


def render(expect_sha):
    hub = load_checks(expect=expect_sha)
    ev = json.loads((HERE / "evidence_live_20261130T1720Z.json").read_text())
    prop = json.loads((HERE.parent / "SERVICE_PATTERN_BINDING_PROPOSAL_20261130.json").read_text())
    pick = lambda res: {r["test_id"]: r["result"] for r in res["rows"] if r["test_id"] in ("L14", "L16", "L17")}
    live, sim = hub.run(ev), hub.run(simulated_after_proposal(ev, prop))
    out = {"live_observed": pick(live), "simulated_after_proposal": pick(sim),
           "out_of_scope_rows": "L01-L13, L15, L18-L20: no facts supplied here -> HOLD by the Hub's own missing-field rule",
           "l17_structural_note": "INFERRED from field labels (slots_filled of 15, plug_in_ready): readiness looks like it needs 15/15 slots; max observed is 9/15, so Pattern binding alone is unlikely to make L17 pass. Unverified: the compute rule was not read.",
           "max_slots_filled": max(ev["slots_filled"].values())}
    return json.dumps(out, indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    expect = sys.argv[1] if len(sys.argv) > 1 else None
    sys.stdout.write(render(expect))
