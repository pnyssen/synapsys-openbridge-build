"""Tree digest of an addon directory, byte-compatible with the release lane's host method:
  cd <addon>; find . -type f ! -path '*__pycache__*' | LC_ALL=C sort | xargs sha256sum | sha256sum
Optional overrides replace one file's sha256 (to model the live tree from a base plus a known hotfix file hash).
  python tools/addon_tree_digest.py <dir> [relpath=sha256 ...]
"""
import hashlib, os, sys


def lines(root, overrides=None):
    overrides = overrides or {}
    paths = []
    for d, dirs, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            if "__pycache__" in p:
                continue
            paths.append("./" + os.path.relpath(p, root).replace(os.sep, "/"))
    out = []
    for rel in sorted(paths, key=lambda s: s.encode()):
        h = overrides.get(rel[2:]) or hashlib.sha256(open(os.path.join(root, rel[2:]), "rb").read()).hexdigest()
        out.append(f"{h}  {rel}\n")
    return out


def digest(root, overrides=None):
    ls = lines(root, overrides)
    return len(ls), hashlib.sha256("".join(ls).encode()).hexdigest()


if __name__ == "__main__":
    ov = dict(a.split("=", 1) for a in sys.argv[2:])
    n, d = digest(sys.argv[1], ov)
    print(n, d)
