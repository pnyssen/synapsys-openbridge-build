import ast, copy, json
from pathlib import Path
import pytest
import propose_service_pattern_links as m

HERE = Path(__file__).parent
SNAP = HERE / "snapshot_20261130T1630Z.json"
OUT = HERE / "SERVICE_PATTERN_BINDING_PROPOSAL_20261130.json"


def snap():
    return json.loads(SNAP.read_text())


def mini(services, patterns):
    return {"service_columns": ["code", "id", "lifecycle", "method_id", "pattern_codes_v19"],
            "pattern_columns": ["id", "code", "v19_id", "method_ids", "canon_ids"],
            "services": services, "patterns": patterns}


def svc(p, code):
    return next(s for s in p["services"] if s["service"] == code)


# --- positive ---
def test_exact_v19_match_resolves():
    p = m.build_proposal(mini([["X", 1, "active", 7, "10,11"]],
                              [[100, "P-A", 10, [7], [5]], [101, "P-B", 11, [], []]]))
    s = svc(p, "X")
    assert s["propose_pattern_ids_add"] == [100, 101]
    assert s["propose_canon_ids_add"] == [5]
    assert s["method_coherent_patterns"] == ["P-A"] and s["method_coherence"] == "1/2"


def test_live_snapshot_specimens_and_summary():
    p = m.build_proposal(snap())
    assert {s["service"] for s in p["specimens"]} == {"SB-02", "SC-04"}
    assert p["summary"]["active_services"] == 29
    assert p["summary"]["l14_no_method"] == ["PPP-DI-001", "SC-08", "SM-02", "SM-03"]
    assert p["summary"]["unresolved_codes"] == [116]
    sb, sc = svc(p, "SB-02"), svc(p, "SC-04")
    assert len(sb["propose_pattern_ids_add"]) == 17 and len(sc["propose_pattern_ids_add"]) == 19
    assert sb["propose_canon_ids_add"] == [] and sc["propose_canon_ids_add"] == []


def test_snapshot_records_original_l16_failure():
    assert snap()["services_with_native_pattern_or_canon_links"] == 0


def test_committed_output_is_current():
    assert OUT.read_text() == m.render(SNAP)


# --- negative ---
def test_unknown_v19_code_is_unresolved_not_guessed():
    p = m.build_proposal(mini([["X", 1, "active", 1, "10,116"]], [[100, "P-A", 10, [], []], [101, "P-N", 115, [], []], [102, "P-M", 117, [], []]]))
    s = svc(p, "X")
    assert s["unresolved_v19_codes"] == [116]
    assert s["propose_pattern_ids_add"] == [100]
    assert "UNRESOLVED_V19_CODES" in s["flags"]


def test_duplicate_v19_id_refuses():
    with pytest.raises(m.DuplicateV19Id):
        m.build_proposal(mini([["X", 1, "active", 1, "10"]], [[100, "A", 10, [], []], [101, "B", 10, [], []]]))


def test_non_active_services_excluded():
    p = m.build_proposal(mini([["R", 1, "retired", 1, "10"], ["D", 2, "draft", 1, "10"]], [[100, "A", 10, [], []]]))
    assert p["services"] == []


def test_idempotent_when_links_exist():
    s = mini([["X", 1, "active", 1, "10"]], [[100, "A", 10, [1], [5]]])
    p = m.build_proposal(s, existing_links={"X": {"pattern_ids": [100], "canon_ids": [5]}})
    assert svc(p, "X")["propose_pattern_ids_add"] == [] and svc(p, "X")["propose_canon_ids_add"] == []


def test_no_method_and_no_codes_flagged():
    p = m.build_proposal(mini([["N", 1, "active", None, ""]], []))
    assert set(svc(p, "N")["flags"]) == {"L14_NO_METHOD", "NO_V19_PATTERN_CODES"}


def test_input_not_mutated():
    s = snap(); before = copy.deepcopy(s); m.build_proposal(s); assert s == before


def test_proposal_never_writes_and_imports_no_client():
    p = m.build_proposal(snap())
    assert p["writes"] == [] and "CHG" in p["authority"] and "D007" in p["authority"]
    tree = ast.parse((HERE / "propose_service_pattern_links.py").read_text())
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert mods <= {"argparse", "hashlib", "json", "sys", "pathlib"}
    src = (HERE / "propose_service_pattern_links.py").read_text()
    for bad in ("xmlrpc", "odoo20_write", "write_odoo", "requests", "urllib"):
        assert bad not in src
