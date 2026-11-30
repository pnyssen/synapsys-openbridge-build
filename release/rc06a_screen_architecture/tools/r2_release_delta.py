"""Static upgrade delta for the synapsys addon: base git ref vs working tree. Pure; reads git objects and files only.

Counts, per kind, the XML records (by xmlid) and ACL rows the module declares, and lists xmlids added and removed.
On `-u synapsys` Odoo creates added xmlids and deletes removed ones (noupdate=0 data), so this predicts the menu / action / ACL deltas
the dry-run on a copy must reproduce. It is a prediction, not an observation.
  python tools/r2_release_delta.py <base-ref> [--check OUT]
"""
import csv, io, json, subprocess, sys, xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDON = "release/rc06a_screen_architecture/addon/synapsys"
GIT = ROOT.parents[1]


def _git(*a):
    return subprocess.run(["git", "-C", str(GIT), *a], capture_output=True, check=True).stdout


def files_at(ref):
    if ref is None:
        base = ROOT / "addon" / "synapsys"
        return {str(p.relative_to(base)): p.read_bytes() for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    names = _git("ls-tree", "-r", "--name-only", ref, ADDON + "/").decode().split()
    return {n[len(ADDON) + 1:]: _git("show", f"{ref}:{n}") for n in names}


def data_files(files):
    man = eval(files["__manifest__.py"].decode(), {"__builtins__": {}})
    return man, [f for f in man.get("data", [])]


def census(files):
    man, data = data_files(files)
    recs, acl = {}, []
    for f in data:
        b = files.get(f)
        if b is None:
            continue
        if f.endswith(".xml"):
            root = ET.fromstring(b)
            for el in root.iter():
                if el.tag == "menuitem":
                    recs[el.get("id")] = "ir.ui.menu"
                elif el.tag == "record":
                    recs[el.get("id")] = el.get("model")
        elif f.endswith(".csv"):
            rows = list(csv.DictReader(io.StringIO(b.decode("utf-8"))))
            for r in rows:
                recs[r["id"]] = Path(f).stem
            if Path(f).stem == "ir.access":
                acl = rows
    return man["version"], recs, len(acl)


def delta(base_ref):
    bv, b, bacl = census(files_at(base_ref))
    nv, n, nacl = census(files_at(None))
    kinds = sorted(set(b.values()) | set(n.values()), key=str)
    count = lambda d, k: sum(1 for v in d.values() if v == k)
    return {
        "base_ref": base_ref, "base_version": bv, "new_version": nv,
        "by_kind": {str(k): {"base": count(b, k), "new": count(n, k), "delta": count(n, k) - count(b, k)} for k in kinds},
        "acl_rows": {"base": bacl, "new": nacl, "delta": nacl - bacl},
        "added": sorted(f"{n[i]}:{i}" for i in set(n) - set(b)),
        "removed": sorted(f"{b[i]}:{i}" for i in set(b) - set(n)),
        "note": "Prediction from declared data files. Odoo deletes removed xmlids on -u (noupdate=0). Confirm on a copy before release.",
    }


if __name__ == "__main__":
    ref = sys.argv[1]
    text = json.dumps(delta(ref), indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--check") + 1])
        ok = out.exists() and out.read_text() == text
        print("OK" if ok else "STALE"); sys.exit(0 if ok else 1)
    sys.stdout.write(text)
