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
 7. cleanup of copies and permissions in finally blocks;
 8. (SUPPLEMENT04 consolidated delta) METADATA preservation: the baseline is content + permission bits + owner + mtime_ns of every file and
    directory; read-only protection is lifted back to the ORIGINAL modes (never a blanket u+w); restore reinstates content, mode, owner and
    mtime; the work directory carries RECOVERY.json so an interrupted run (SIGTERM/SIGINT handled in-process; SIGKILL via --recover WORKDIR)
    is recoverable. Preservation is verified independently by preservation_check.py, which shares no code with this file.
Usage: safe_mutate.py SRC_DIR MUTATIONS.json [--report OUT.json] -- TEST_CMD... (TEST_CMD is run with cwd = the copy;
the token {ROOT} in TEST_CMD is replaced by the copy path). Exit: 0 all valid mutants killed, 1 a mutant survived, was invalid or
hit INFRA_ERROR, 3 source contamination detected, 4 baseline failed, 130 interrupted (source restored and verified).
--recover WORKDIR restores a source left read-only or changed by a killed run, from WORKDIR/RECOVERY.json and the pristine snapshot."""
import hashlib, json, os, shutil, signal, stat, subprocess, sys, tempfile

IGNORE = ("__pycache__",)

class Interrupted(Exception): pass

def _files(root):
    out = []
    for dp, dn, fn in os.walk(root):
        dn[:] = sorted(d for d in dn if d not in IGNORE)
        out += [os.path.join(dp, f) for f in sorted(fn) if not f.endswith(".pyc")]
    return out

def _dirs(root):
    out = []
    for dp, dn, fn in os.walk(root):
        dn[:] = sorted(d for d in dn if d not in IGNORE)
        out += [os.path.join(dp, d) for d in dn]
    return out

def tree_hashes(root):
    h = {}
    for p in _files(root):
        with open(p, "rb") as f: h[os.path.relpath(p, root)] = hashlib.sha256(f.read()).hexdigest()
    return h

def tree_meta(root):
    """Content + permission bits + owner + mtime_ns of every file, and mode/owner/mtime_ns of every directory (key ends with '/')."""
    m = {}
    for p in _files(root):
        st = os.stat(p)
        with open(p, "rb") as f: m[os.path.relpath(p, root)] = [hashlib.sha256(f.read()).hexdigest(), stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid, st.st_mtime_ns]
    for p in [root] + _dirs(root):
        st = os.stat(p); m[os.path.relpath(p, root) + "/"] = ["dir", stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid, st.st_mtime_ns]
    return m

def tree_id(hashes): return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()

def _set_readonly(root, ro, meta=None):
    """ro=True clears write bits on files. ro=False restores the ORIGINAL permission bits from meta (exact), or, with no meta, adds u+w."""
    for p in _files(root):
        rel = os.path.relpath(p, root); m = os.stat(p).st_mode
        if ro: os.chmod(p, m & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
        elif meta and rel in meta: os.chmod(p, meta[rel][1])
        else: os.chmod(p, m | stat.S_IWUSR)

def apply_mutation(text, old, new):
    """Returns (new_text, error). Mutation must match exactly once and must change the text."""
    n = text.count(old)
    if n == 0: return None, "INVALID: text not found"
    if n > 1: return None, "INVALID: text not unique (%d matches)" % n
    out = text.replace(old, new, 1)
    if out == text: return None, "INVALID: mutation is a no-op"
    return out, None

def _chown(p, uid, gid):
    try:
        if os.geteuid() == 0: os.chown(p, uid, gid)
    except OSError: pass

def restore(src, snapshot, baseline):
    """Restore any entry that differs from baseline (content, mode, owner, mtime, missing or extra) from the snapshot; return list restored.
    baseline may be a content-only {rel: sha} map (old form) or a tree_meta map."""
    fixed = []
    meta = baseline if any(k.endswith("/") for k in baseline) else None
    now = tree_meta(src)
    if meta is None:
        want = {k: v for k, v in baseline.items()}
        for rel, hh in want.items():
            if now.get(rel, [None])[0] != hh:
                dst = os.path.join(src, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.exists(dst): os.chmod(dst, os.stat(dst).st_mode | stat.S_IWUSR)
                shutil.copy2(os.path.join(snapshot, rel), dst); fixed.append(rel)
        for rel in set(k for k in now if not k.endswith("/")) - set(want):
            os.remove(os.path.join(src, rel)); fixed.append(rel + " (removed extra)")
        return fixed
    for rel in sorted((k for k in now if k not in meta), reverse=True):                    # extras (deepest first)
        p = os.path.join(src, rel.rstrip("/"))
        if rel.endswith("/"): shutil.rmtree(p, ignore_errors=True)
        elif os.path.exists(p): os.remove(p)
        fixed.append(rel + " (removed extra)")
    for rel in sorted(k for k in meta if k.endswith("/")):                                  # missing dirs first
        p = os.path.join(src, rel.rstrip("/"))
        if not os.path.isdir(p): os.makedirs(p, exist_ok=True); fixed.append(rel + " (recreated)")
    for rel, v in meta.items():
        if rel.endswith("/"): continue
        dst = os.path.join(src, rel); cur = now.get(rel)
        if cur is None or cur[0] != v[0]:
            if os.path.exists(dst): os.chmod(dst, os.stat(dst).st_mode | stat.S_IWUSR)
            shutil.copyfile(os.path.join(snapshot, rel), dst); fixed.append(rel)
        if cur is None or cur != v or True:
            os.chmod(dst, v[1]); _chown(dst, v[2], v[3]); os.utime(dst, ns=(v[4], v[4]))
    for rel in sorted((k for k in meta if k.endswith("/")), reverse=True):                  # dir metadata last, deepest first
        p = os.path.join(src, rel.rstrip("/")); v = meta[rel]
        os.chmod(p, v[1]); _chown(p, v[2], v[3]); os.utime(p, ns=(v[4], v[4]))
    after = tree_meta(src)
    for rel in meta:
        if now.get(rel) != meta[rel] and rel not in fixed and after.get(rel) == meta[rel]: fixed.append(rel + " (metadata)")
    return fixed

def _exec(cmd, cwd, timeout):
    """Returns (rc, infra_error_text). Missing/non-executable runner and timeouts are infrastructure errors, not test results."""
    try: r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
    except OSError as e: return None, "runner not found: %s" % e
    except subprocess.TimeoutExpired: return None, "timeout after %ss" % timeout
    return r.returncode, None

def _on_signal(signum, frame): raise Interrupted(signal.Signals(signum).name)

def recover(workdir):
    """Restore a source left changed or read-only by a run that was killed without cleanup. Returns (ok, report)."""
    j = json.load(open(os.path.join(workdir, "RECOVERY.json")))
    src, meta, snap = j["source"], j["baseline_meta"], os.path.join(workdir, "pristine")
    try: _set_readonly(src, False, meta); fixed = restore(src, snap, meta); _set_readonly(src, False, meta)
    except OSError as e: return False, {"source": src, "restored": [], "error": "recovery failed: %s" % e, "verified_equal_to_baseline": False}
    ok = tree_meta(src) == meta
    if ok: shutil.rmtree(workdir, ignore_errors=True)
    return ok, {"source": src, "restored": fixed, "verified_equal_to_baseline": ok}

def run(src, mutations, test_cmd, timeout=900, fail_codes=(1,), work_root=None):
    src = os.path.abspath(src)
    baseline = tree_meta(src); base_id = tree_id(baseline)
    work = tempfile.mkdtemp(prefix="safemut_", dir=work_root); snapshot = os.path.join(work, "pristine")
    shutil.copytree(src, snapshot, ignore=shutil.ignore_patterns(*IGNORE))
    assert tree_hashes(snapshot) == tree_hashes(src), "snapshot differs from source at start"
    with open(os.path.join(work, "RECOVERY.json"), "w") as f: json.dump({"source": src, "baseline_meta": baseline}, f)
    print("RECOVERY_JOURNAL=%s" % work, file=sys.stderr, flush=True)
    report = {"source": src, "baseline_tree_id": base_id, "files": len(baseline), "mutants": [], "contaminated": False, "interrupted": None, "work": work}
    old = {s: signal.signal(s, _on_signal) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)} if _main_thread() else {}
    ro = False
    try:
        bc = os.path.join(work, "baseline"); shutil.copytree(snapshot, bc)
        try: rc, infra = _exec([a.replace("{ROOT}", bc) for a in test_cmd], bc, timeout)
        finally: shutil.rmtree(bc, ignore_errors=True)
        report["baseline_rc"] = rc
        if rc != 0:
            report["baseline_failed"] = infra or "unmutated copy exited %s" % rc
            report.update(final_tree_id=tree_id(tree_meta(src)), source_unchanged=(tree_meta(src) == baseline), killed=0, survived=0, invalid=0, infra=0)
            return report
        _set_readonly(src, True); ro = True; baseline_ro = tree_meta(src)      # what 'unchanged' looks like while protected
        for i, m in enumerate(mutations):
            f, oldt, new = m["file"], m["old"], m["new"]
            rec = {"n": i + 1, "file": f, "old": oldt[:70], "status": None}
            cp = os.path.join(work, "m%d" % i)
            try:
                shutil.copytree(snapshot, cp)                       # copy from the pristine snapshot, never from a mutated tree
                p = os.path.join(cp, f)
                with open(p) as fh: text = fh.read()
                out, err = apply_mutation(text, oldt, new)
                if err: rec["status"] = err
                else:
                    with open(p, "w") as fh: fh.write(out)
                    rc, infra = _exec([a.replace("{ROOT}", cp) for a in test_cmd], cp, timeout)
                    rec["rc"] = rc
                    rec["status"] = ("INFRA_ERROR: " + infra) if infra else "SURVIVED" if rc == 0 else "KILLED" if rc in fail_codes else "INFRA_ERROR: exit %s is not a test-failure code %s" % (rc, list(fail_codes))
            finally:
                shutil.rmtree(cp, ignore_errors=True)
            report["mutants"].append(rec)
            if tree_meta(src) != baseline_ro:                       # contamination check after EVERY mutant, content AND metadata
                _set_readonly(src, False, baseline); rec["contamination"] = restore(src, snapshot, baseline); _set_readonly(src, True)
                report["contaminated"] = True
                rec["status"] += " + SOURCE_CONTAMINATED_AND_RESTORED"
        return report
    except Interrupted as e:
        report["interrupted"] = str(e); return report
    finally:
        for s, h in old.items(): signal.signal(s, h)
        _set_readonly(src, False, baseline)                         # exact original modes, not a blanket u+w
        final = tree_meta(src)
        if final != baseline:
            report["contaminated"] = report["contaminated"] or ro; report["late_restore"] = restore(src, snapshot, baseline); _set_readonly(src, False, baseline); final = tree_meta(src)
        report["final_tree_id"] = tree_id(final); report["source_unchanged"] = (final == baseline)
        if report["source_unchanged"]: shutil.rmtree(work, ignore_errors=True)       # a journal is kept only if source could not be verified clean
        st = [m["status"] for m in report["mutants"]]
        report["killed"] = sum(x.startswith("KILLED") for x in st); report["survived"] = sum(x.startswith("SURVIVED") for x in st)
        report["invalid"] = sum(x.startswith("INVALID") for x in st); report["infra"] = sum(x.startswith("INFRA_ERROR") for x in st)

def _main_thread():
    import threading; return threading.current_thread() is threading.main_thread()

def main(argv):
    if len(argv) >= 3 and argv[1] == "--recover":
        ok, r = recover(argv[2]); print(json.dumps(r, indent=1)); return 0 if ok else 1
    if "--" not in argv or len(argv) < 5: print(__doc__); return 2
    cut = argv.index("--"); a = argv[1:cut]; cmd = argv[cut + 1:]
    rep = None
    if "--report" in a: i = a.index("--report"); rep = a[i + 1]; del a[i:i + 2]
    codes = (1,)
    if "--fail-codes" in a: i = a.index("--fail-codes"); codes = tuple(int(x) for x in a[i + 1].split(",")); del a[i:i + 2]
    wr = None
    if "--work-root" in a: i = a.index("--work-root"); wr = a[i + 1]; del a[i:i + 2]
    with open(a[1]) as f: muts = json.load(f)
    r = run(a[0], muts, cmd, fail_codes=codes, work_root=wr)
    if rep:
        with open(rep, "w") as f: json.dump(r, f, indent=1)
    print(json.dumps({k: r[k] for k in ("baseline_tree_id", "final_tree_id", "source_unchanged", "contaminated", "interrupted", "killed", "survived", "invalid", "infra")}, indent=1))
    if r.get("interrupted"): print("INTERRUPTED:", r["interrupted"]); return 130
    if r.get("baseline_failed"): print("BASELINE_FAILED:", r["baseline_failed"]); return 4
    for m in r["mutants"]: print(m["status"], m["file"], m["old"][:50].replace("\n", " "))
    return 3 if r["contaminated"] else (0 if r["survived"] == 0 and r["invalid"] == 0 and r["infra"] == 0 else 1)

if __name__ == "__main__": sys.exit(main(sys.argv))
