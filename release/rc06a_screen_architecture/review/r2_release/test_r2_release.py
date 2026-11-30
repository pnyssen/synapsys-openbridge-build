import json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).parent; ROOT = HERE.parents[1]
BASE = "caa54be6dd0c49aa59ce9ec0752318e6be93d02a"  # live HF1; live HF2 = 94caec1 (claude/live-v20-253-hf2-base)


def test_release_delta_is_current():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "r2_release_delta.py"), BASE, "--check", str(HERE / "RELEASE_DELTA_vs_caa54be.json")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_release_delta_expectations():
    d = json.loads((HERE / "RELEASE_DELTA_vs_caa54be.json").read_text())
    assert (d["base_version"], d["new_version"]) == ("20.0.2.5.3", "20.0.2.6.0")
    assert d["acl_rows"]["delta"] == 0                      # Release 2 changes no access rule
    assert not [x for x in d["added"] if x.startswith(("ir.access", "res.groups", "ir.rule"))]
    assert d["by_kind"]["ir.ui.menu"]["new"] == 101         # the Hub's 101 menu metadata records


def test_dry_run_never_names_the_live_database_in_an_odoo_or_sql_command():
    sh = (HERE / "DRYRUN_ON_COPY.sh").read_text()
    cmds = [l for l in sh.splitlines() if not l.lstrip().startswith("#") and ("$PSQL " in l or "$ODOO_CMD " in l or "$PG_RESTORE " in l)]
    assert cmds
    for l in cmds:
        assert ('-d "$COPY"' in l) or ("-d postgres" in l), l
        assert "LIVE_DB" not in l.split("-c", 1)[0], l          # the live name appears only as the template source
    assert "$PG_RESTORE --no-owner -d \"$COPY\" < \"$DUMP\"" in sh
    assert not [l for l in cmds if "template" in l.lower()]             # no TEMPLATE copy: it would need the live sessions closed
    odoo = [l for l in cmds if "$ODOO_CMD " in l]
    assert len(odoo) == 1 and "--stop-after-init" in odoo[0]


import io, tarfile
sys.path.insert(0, str(ROOT / "tools"))
import addon_tree_digest as TD
GIT = ROOT.parents[1]
ADDON = "release/rc06a_screen_architecture/addon/synapsys"
LIVE_HF1_DIGEST = "96e44edbdcdbd4960bb3f0a2c566864c275409f02500cd3b9a97820e8bdfc1c3"   # release lane, HF1 receipt (15:35Z export)
LIVE_HF2_DIGEST = "451e6ed3c28d37d1fadbc20ab5a500805ba970b3bf71cc935b11978b23b30ab7"   # release lane, read in odoo20-odoo-1 ~20:05Z, 96 files
HF2_HOME_JS = "906aa782913492ad5db89ab7f8bbc762f9a66ab3154418d71212882b63b0481c"


def _tree(ref, tmp_path):
    raw = subprocess.run(["git", "-C", str(GIT), "archive", ref, ADDON], capture_output=True, check=True).stdout
    tarfile.open(fileobj=io.BytesIO(raw)).extractall(tmp_path, filter="data")
    return tmp_path / ADDON


def test_base_is_the_live_tree_hf1_exactly_and_hf2_by_one_file(tmp_path):
    t = _tree(BASE, tmp_path)
    assert TD.digest(t) == (96, LIVE_HF1_DIGEST)
    assert TD.digest(t, {"static/src/home.js": HF2_HOME_JS}) == (96, LIVE_HF2_DIGEST)   # live HF2 = base + HF2 home.js, nothing else


def test_digest_tool_detects_any_other_drift(tmp_path):
    t = _tree(BASE, tmp_path)
    assert TD.digest(t, {"static/src/home.js": HF2_HOME_JS, "__manifest__.py": "0" * 64})[1] != LIVE_HF2_DIGEST


HF2_BASE = "94caec1489104200f6cbeefd1e5bb29076078a79"   # release lane: caa54be + live HF2 home.js, byte-for-byte from the host


def test_hf2_base_commit_is_the_live_hf2_tree(tmp_path):
    assert TD.digest(_tree(HF2_BASE, tmp_path)) == (96, LIVE_HF2_DIGEST)


def test_release2_sits_on_hf2_and_replaces_only_its_client(tmp_path):
    subprocess.run(["git", "-C", str(GIT), "merge-base", "--is-ancestor", HF2_BASE, "HEAD"], check=True)
    hf2 = TD.lines(_tree(HF2_BASE, tmp_path / "a"))
    assert any(l.startswith(HF2_HOME_JS) for l in hf2)
    js = (ROOT / "addon" / "synapsys" / "static" / "src" / "home.js").read_text()
    assert "useProps" not in js and "standardActionServiceProps" not in js   # HF2's hunk must not leak in through a merge
