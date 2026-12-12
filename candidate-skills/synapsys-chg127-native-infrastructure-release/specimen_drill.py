#!/usr/bin/env python3
"""A06 recovery drill on a SPECIMEN only: capture -> neutralise -> verify baseline -> mutate -> rollback -> verify,
with timing and evidence hashes. Pure functions over a filestore directory and a row-count/checksum manifest, so the same
verification logic is reused by the host runner (which supplies pg_dump/restore commands under D007 release).
Refuses any path outside the declared specimen root (production protection)."""
import hashlib, json, os, shutil, time

class Refused(Exception):
    pass

def _inside(root, p):
    r = os.path.realpath(root); q = os.path.realpath(p)
    return q == r or q.startswith(r + os.sep)

def tree_manifest(d):
    out = {}
    for base, _, files in os.walk(d):
        for f in sorted(files):
            p = os.path.join(base, f)
            if os.path.islink(p):
                raise Refused(f"symlink in specimen tree: {p}")
            out[os.path.relpath(p, d)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return dict(sorted(out.items()))

def manifest_hash(m):
    return hashlib.sha256(json.dumps(m, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def capture(specimen_root, filestore, backup_dir):
    for p in (filestore, backup_dir):
        if not _inside(specimen_root, p):
            raise Refused(f"{p} outside specimen root")
    if os.path.exists(backup_dir):
        raise Refused("backup dir exists")
    t = time.monotonic()
    shutil.copytree(filestore, backup_dir, symlinks=False)
    m = tree_manifest(backup_dir)
    return {"manifest_sha256": manifest_hash(m), "files": len(m), "elapsed_s": round(time.monotonic() - t, 4)}

def rollback(specimen_root, filestore, backup_dir, expect_manifest_sha256):
    for p in (filestore, backup_dir):
        if not _inside(specimen_root, p):
            raise Refused(f"{p} outside specimen root")
    if manifest_hash(tree_manifest(backup_dir)) != expect_manifest_sha256:
        raise Refused("backup does not match its captured manifest; restore refused")
    t = time.monotonic()
    shutil.rmtree(filestore)
    shutil.copytree(backup_dir, filestore, symlinks=False)
    ok = manifest_hash(tree_manifest(filestore)) == expect_manifest_sha256
    return {"restored_matches_capture": ok, "elapsed_s": round(time.monotonic() - t, 4)}

def teardown(specimen_root, *paths):
    for p in paths:
        if not _inside(specimen_root, p) or os.path.realpath(p) == os.path.realpath(specimen_root):
            raise Refused(f"teardown target {p} not strictly inside specimen root")
    for p in paths:
        shutil.rmtree(p, ignore_errors=False)
    return {"removed": list(paths)}
