#!/usr/bin/env python3
"""Safe mutation harness (corrective learning from the 2026-12-19 incident in which an earlier harness restored the
wrong file and left mutated source in the candidate).
Guarantees, each independently tested in tests/test_safe_mutate.py:
 1. immutable baseline: sha256 of every source file is taken first, and a pristine snapshot is stored outside the source;
 2. disposable copies: every mutant runs in its own temp copy; the source is never edited by the harness;
 3. source is made read-only while mutants run (defence in depth; root can bypass, so 4 is the real control);
 4. before/after hashes: the source tree hash is recomputed after every mutant and at the end; any difference is
    reported CONTAMINATED, the changed files are restored from the snapshot and verified, and the exit code is 3;
 5. invalid mutations (text not found, not unique, or a no-op) are reported INVALID and never counted as killed;
 6. the UNMUTATED copy must pass the test command first (BASELINE_FAILED, exit 4, otherwise); a mutant counts as KILLED only
    when the command exits with a test-failure code (default 1, --fail-codes to change). Any other non-zero exit (126/127 command
    not found, signals, timeouts, a missing runner) is INFRA_ERROR, never credited as a kill (SUPPLEMENT04: exit 127 was KILLED);
 7. cleanup of copies and permissions in finally blocks.
Usage: safe_mutate.py SRC_DIR MUTATIONS.json [--report OUT.json] -- TEST_CMD... (TEST_CMD is run with cwd = the copy;
the token {ROOT} in TEST_CMD is replaced by the copy path). Exit: 0 all valid mutants killed, 1 a mutant survived, was invalid or
hit INFRA_ERROR, 3 source contamination detected, 4 baseline failed."""
import hashlib, json, os, shutil, stat, subprocess, sys, tempfile

IGNORE = ("__pycache__",)

def _files(root):
    out = []
    for dp, dn, fn in os.walk(root):
        dn[:] = sorted(d for d in dn if d not in IGNORE)
        out += [os.path.join(dp, f) for f in sorted(fn) if not f.endswith(".pyc")]
    return out

def tree_hashes(root):
    h = {}
    for p in _files(root):
        with open(p, "rb") as f: h[os.path.relpath(p, root)] = hashlib.sha256(f.read()).hexdigest()
    return h

def tree_id(hashes): return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()

def _set_readonly(root, ro):
    for p in _files(root):
        m = os.stat(p).st_mode
        os.chmod(p, (m & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)) if ro else (m | stat.S_IWUSR))

def apply_mutation(text, old, new):
    """Returns (new_text, error). Mutation must match exactly once and must change the text."""
    n = text.count(old)
    if n == 0: return None, "INVALID: text not found"
    if n > 1: return None, "INVALID: text not unique (%d matches)" % n
    out = text.replace(old, new, 1)
    if out == text: return None, "INVALID: mutation is a no-op"
    return out, None

def restore(src, snapshot, baseline):
    """Restore any file that differs from baseline (or is missing/extra) from the snapshot; return list restored."""
    fixed = []
    now = tree_hashes(src)
    for rel, hh in baseline.items():
        if now.get(rel) != hh:
            dst = os.path.join(src, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst): os.chmod(dst, os.stat(dst).st_mode | stat.S_IWUSR)
            shutil.copy2(os.path.join(snapshot, rel), dst); fixed.append(rel)
    for rel in set(now) - set(baseline):
        os.remove(os.path.join(src, rel)); fixed.append(rel + " (removed extra)")
    return fixed

def _exec(cmd, cwd, timeout):
    """Returns (rc, infra_error_text). Missing runner and timeouts are infrastructure errors, not test results."""
    try: r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
    except OSError as e: return None, "runner not found: %s" % e
    except subprocess.TimeoutExpired: return None, "timeout after %ss" % timeout
    return r.returncode, None

def run(src, mutations, test_cmd, timeout=900, fail_codes=(1,)):
    src = os.path.abspath(src)
    baseline = tree_hashes(src); base_id = tree_id(baseline)
    work = tempfile.mkdtemp(prefix="safemut_"); snapshot = os.path.join(work, "pristine")
    shutil.copytree(src, snapshot, ignore=shutil.ignore_patterns(*IGNORE))
    assert tree_hashes(snapshot) == baseline, "snapshot differs from source at start"
    report = {"source": src, "baseline_tree_id": base_id, "files": len(baseline), "mutants": [], "contaminated": False}
    bc = os.path.join(work, "baseline"); shutil.copytree(snapshot, bc)
    try: rc, infra = _exec([a.replace("{ROOT}", bc) for a in test_cmd], bc, timeout)
    finally: shutil.rmtree(bc, ignore_errors=True)
    report["baseline_rc"] = rc
    if rc != 0:
        report["baseline_failed"] = infra or "unmutated copy exited %s" % rc
        report.update(final_tree_id=tree_id(tree_hashes(src)), source_unchanged=(tree_hashes(src) == baseline), killed=0, survived=0, invalid=0, infra=0)
        shutil.rmtree(work, ignore_errors=True); return report
    _set_readonly(src, True)
    try:
        for i, m in enumerate(mutations):
            f, old, new = m["file"], m["old"], m["new"]
            rec = {"n": i + 1, "file": f, "old": old[:70], "status": None}
            cp = os.path.join(work, "m%d" % i)
            try:
                shutil.copytree(snapshot, cp)                       # copy from the pristine snapshot, never from a mutated tree
                p = os.path.join(cp, f)
                with open(p) as fh: text = fh.read()
                out, err = apply_mutation(text, old, new)
                if err: rec["status"] = err
                else:
                    with open(p, "w") as fh: fh.write(out)
                    rc, infra = _exec([a.replace("{ROOT}", cp) for a in test_cmd], cp, timeout)
                    rec["rc"] = rc
                    rec["status"] = ("INFRA_ERROR: " + infra) if infra else "SURVIVED" if rc == 0 else "KILLED" if rc in fail_codes else "INFRA_ERROR: exit %s is not a test-failure code %s" % (rc, list(fail_codes))
            finally:
                shutil.rmtree(cp, ignore_errors=True)
            after = tree_hashes(src)
            if after != baseline:                                   # contamination check after EVERY mutant
                _set_readonly(src, False); rec["contamination"] = restore(src, snapshot, baseline); _set_readonly(src, True)
                report["contaminated"] = True
                rec["status"] += " + SOURCE_CONTAMINATED_AND_RESTORED"
            report["mutants"].append(rec)
    finally:
        _set_readonly(src, False)
        final = tree_hashes(src)
        if final != baseline:
            report["contaminated"] = True; report["late_restore"] = restore(src, snapshot, baseline); final = tree_hashes(src)
        report["final_tree_id"] = tree_id(final); report["source_unchanged"] = (final == baseline)
        shutil.rmtree(work, ignore_errors=True)
    st = [m["status"] for m in report["mutants"]]
    report["killed"] = sum(s.startswith("KILLED") for s in st)
    report["survived"] = sum(s.startswith("SURVIVED") for s in st)
    report["invalid"] = sum(s.startswith("INVALID") for s in st)
    report["infra"] = sum(s.startswith("INFRA_ERROR") for s in st)
    return report

def main(argv):
    if "--" not in argv or len(argv) < 5: print(__doc__); return 2
    cut = argv.index("--"); a = argv[1:cut]; cmd = argv[cut + 1:]
    rep = None
    if "--report" in a: i = a.index("--report"); rep = a[i + 1]; del a[i:i + 2]
    codes = (1,)
    if "--fail-codes" in a: i = a.index("--fail-codes"); codes = tuple(int(x) for x in a[i + 1].split(",")); del a[i:i + 2]
    with open(a[1]) as f: muts = json.load(f)
    r = run(a[0], muts, cmd, fail_codes=codes)
    if rep:
        with open(rep, "w") as f: json.dump(r, f, indent=1)
    print(json.dumps({k: r[k] for k in ("baseline_tree_id", "final_tree_id", "source_unchanged", "contaminated", "killed", "survived", "invalid", "infra")}, indent=1))
    if r.get("baseline_failed"): print("BASELINE_FAILED:", r["baseline_failed"]); return 4
    for m in r["mutants"]: print(m["status"], m["file"], m["old"][:50].replace("\n", " "))
    return 3 if r["contaminated"] else (0 if r["survived"] == 0 and r["invalid"] == 0 and r["infra"] == 0 else 1)

if __name__ == "__main__": sys.exit(main(sys.argv))
