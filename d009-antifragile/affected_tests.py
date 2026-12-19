"""Revision-to-affected-test scheduling (SUPPLEMENT04 correction, T10). Given the files a candidate revision changed, return the tests to
re-run. The map is derived from the tests' own imports (static, no execution); a changed path the map does not know, or a changed test
file, widens the answer to the whole suite (fail safe: never narrower than the evidence supports). Pure function; writes nothing."""
import os, re

_IMP = re.compile(r"^\s*(?:import|from)\s+([A-Za-z_][\w.]*)", re.M)

def build_map(src_dir, tests_dir):
    mods = {os.path.splitext(f)[0]: f for f in os.listdir(src_dir) if f.endswith(".py")}
    m = {f: set() for f in mods.values()}; tests = []
    for t in sorted(os.listdir(tests_dir)):
        if not (t.startswith("test_") and t.endswith(".py")): continue
        tests.append(t)
        with open(os.path.join(tests_dir, t), encoding="utf-8") as fh: text = fh.read()
        for name in _IMP.findall(text):
            top = name.split(".")[0]
            if top in mods: m[mods[top]].add(t)
        for top, f in mods.items():                                        # scripts run by name or path also bind the test to the module
            if re.search(r"\b%s\.(py|mjs)\b" % re.escape(top), text): m[f].add(t)
    return {"modules": {k: sorted(v) for k, v in m.items()}, "tests": tests}

def affected(changed_paths, tmap):
    """-> (sorted test list, reason). Unknown or test-file changes widen to all tests."""
    out = set(); wide = None
    for p in changed_paths or []:
        b = os.path.basename(p)
        if b in tmap["modules"]: out |= set(tmap["modules"][b])
        elif b.startswith("test_") and b.endswith(".py"): out.add(b)
        else: wide = "UNMAPPED_PATH:" + b
    if wide or not changed_paths: return sorted(tmap["tests"]), wide or "NO_CHANGED_PATHS_GIVEN"
    return sorted(out), "MAPPED"
