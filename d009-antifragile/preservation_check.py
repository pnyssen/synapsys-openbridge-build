#!/usr/bin/env python3
"""Independent source-preservation verifier (SUPPLEMENT04 consolidated delta, weakness 3). Deliberately shares NO code with
safe_mutate.py: it snapshots and verifies a directory tree on its own, so the harness is never the only witness of its own
cleanliness. Compared per entry: kind, permission bits, uid, gid, size, mtime_ns, content sha256 (files), link target
(symlinks); directories are included (empty directories, stray extra and missing entries are differences).
Not comparable: ctime/atime (the kernel sets them), documented here rather than ignored silently.
  preservation_check.py snapshot DIR OUT.json     preservation_check.py verify DIR MANIFEST.json   (exit 0 equal, 1 differences)
  preservation_check.py content-id DIR            (identity of the candidate: paths + content + permission bits, no mtime)"""
import hashlib, json, os, stat, sys

IGNORE = ("__pycache__",)

def _walk(root):
    for dp, dn, fn in os.walk(root, followlinks=False):
        dn[:] = sorted(d for d in dn if d not in IGNORE)
        yield dp, sorted(dn), sorted(f for f in fn if not f.endswith(".pyc"))

def _entry(p):
    st = os.lstat(p); k = "link" if stat.S_ISLNK(st.st_mode) else "dir" if stat.S_ISDIR(st.st_mode) else "file"
    e = {"kind": k, "mode": stat.S_IMODE(st.st_mode), "uid": st.st_uid, "gid": st.st_gid, "size": st.st_size, "mtime_ns": st.st_mtime_ns}
    if k == "file":
        with open(p, "rb") as f: e["sha256"] = hashlib.sha256(f.read()).hexdigest()
    if k == "link": e["target"] = os.readlink(p)
    return e

def snapshot(root):
    root = os.path.abspath(root); m = {".": _entry(root)}
    for dp, dn, fn in _walk(root):
        for n in dn + fn:
            p = os.path.join(dp, n); m[os.path.relpath(p, root)] = _entry(p)
    return m

def diff(a, b):
    out = []
    for k in sorted(set(a) | set(b)):
        if k not in b: out.append("MISSING " + k)
        elif k not in a: out.append("EXTRA " + k)
        else:
            for f in sorted(set(a[k]) | set(b[k])):
                if a[k].get(f) != b[k].get(f): out.append("CHANGED %s %s: %r -> %r" % (k, f, a[k].get(f), b[k].get(f)))
    return out

def content_id(root):
    s = snapshot(root); keep = {k: {f: v for f, v in e.items() if f in ("kind", "mode", "sha256", "target")} for k, e in s.items() if k != "."}
    return hashlib.sha256(json.dumps(keep, sort_keys=True).encode()).hexdigest()

def main(a):
    if len(a) >= 4 and a[1] == "snapshot": json.dump(snapshot(a[2]), open(a[3], "w"), sort_keys=True); return 0
    if len(a) >= 4 and a[1] == "verify":
        d = diff(json.load(open(a[3])), snapshot(a[2])); print("\n".join(d) if d else "PRESERVED"); return 1 if d else 0
    if len(a) >= 3 and a[1] == "content-id": print(content_id(a[2])); return 0
    print(__doc__); return 2

if __name__ == "__main__": sys.exit(main(sys.argv))
