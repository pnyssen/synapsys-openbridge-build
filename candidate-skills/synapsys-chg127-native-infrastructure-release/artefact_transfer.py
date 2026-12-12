#!/usr/bin/env python3
"""A05 secure artefact transfer: raw-byte verification, mismatch refusal, atomic no-overwrite staging.
Offline-tested. Live use = D007 executor runs it on the host against the exact C3 archive; no network, no secrets."""
import hashlib, json, os, sys, time

class Refused(Exception):
    pass

def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()

def transfer(src, dst, expect_sha256, expect_bytes, receipt_path):
    expect_sha256 = expect_sha256.lower()
    if len(expect_sha256) != 64 or any(c not in "0123456789abcdef" for c in expect_sha256):
        raise Refused("expected hash malformed")
    if os.path.islink(src) or not os.path.isfile(src):
        raise Refused("source must be a regular file, not a symlink")
    if os.path.lexists(dst):
        raise Refused("destination exists (no overwrite)")
    size = os.path.getsize(src)
    if size != expect_bytes:
        raise Refused(f"byte count {size} != {expect_bytes}")
    got = sha256_file(src)
    if got != expect_sha256:
        raise Refused(f"source sha256 {got} != expected")
    tmp = f"{dst}.part.{os.getpid()}"
    try:
        with open(src, "rb") as a, open(tmp, "xb") as b:
            while c := a.read(1 << 20):
                b.write(c)
            b.flush(); os.fsync(b.fileno())
        if sha256_file(tmp) != expect_sha256:  # verify the bytes that landed, not the source
            raise Refused("staged copy hash mismatch")
        os.link(tmp, dst)  # atomic, fails if dst appeared meanwhile
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    os.chmod(dst, 0o440)
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "dst": dst, "bytes": size, "sha256": got, "verified_after_write": sha256_file(dst) == got}
    with open(receipt_path, "x") as f:
        json.dump(rec, f, indent=1)
    return rec

if __name__ == "__main__":
    s, d, h, n, r = sys.argv[1:6]
    try:
        print(json.dumps(transfer(s, d, h, int(n), r)))
    except Refused as e:
        print("REFUSED:", e); sys.exit(2)
