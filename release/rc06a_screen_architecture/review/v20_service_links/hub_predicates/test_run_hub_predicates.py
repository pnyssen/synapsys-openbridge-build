import json, sys
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import pytest
import run_hub_predicates as R

PIN = "4b3f5cf2982e5f0167568a2384a8688ec3d3f0e3a73eaa4f64455a0bf0204066"  # Hub zip checks.py, decoded from the filed base64 (67dd7bcd…)


def test_vendored_hub_checks_are_the_filed_bytes():
    R.load_checks(expect=PIN)


def test_tampered_hub_checks_are_refused(tmp_path):
    p = tmp_path / "hub_checks_v1.py"; p.write_bytes((HERE / "hub_checks_v1.py").read_bytes() + b"\n#x")
    with pytest.raises(ValueError):
        R.load_checks(p, expect=PIN)


def test_original_failures_reproduce_on_live_evidence():
    out = json.loads(R.render(PIN))
    assert out["live_observed"] == {"L14": "FAIL", "L16": "FAIL", "L17": "FAIL"}


def test_proposal_turns_only_l16_and_only_in_simulation():
    out = json.loads(R.render(PIN))
    assert out["simulated_after_proposal"] == {"L14": "FAIL", "L16": "PASS_SCOPED", "L17": "FAIL"}


def test_simulated_evidence_is_labelled_and_live_evidence_untouched():
    ev = json.loads((HERE / "evidence_live_20261130T1720Z.json").read_text())
    before = json.dumps(ev, sort_keys=True)
    prop = json.loads((HERE.parent / "SERVICE_PATTERN_BINDING_PROPOSAL_20261130.json").read_text())
    sim = R.simulated_after_proposal(ev, prop)
    assert sim["source_identity"].startswith("SIMULATED") and "NOT observed" in sim["source_identity"]
    assert json.dumps(ev, sort_keys=True) == before


def test_missing_facts_hold_not_pass():
    hub = R.load_checks(expect=PIN)
    res = hub.run({"source_identity": "x", "facts": {}})
    assert res["totals"] == {"PASS_SCOPED": 0, "FAIL": 0, "HOLD": 20}


def test_committed_results_are_current():
    assert (HERE / "RESULTS_20261130T1720Z.json").read_text() == R.render(PIN)


def test_l14_needs_governed_exceptions_not_silence():
    hub = R.load_checks(expect=PIN)
    c = next(c for c in hub.checks if c.id == "L14")
    assert hub.evaluate(c, {"active_services": 29, "bound_active_services": 25, "approved_method_exceptions": 4})[0] == "PASS_SCOPED"
    assert hub.evaluate(c, {"active_services": 29, "bound_active_services": 25, "approved_method_exceptions": 0})[0] == "FAIL"
