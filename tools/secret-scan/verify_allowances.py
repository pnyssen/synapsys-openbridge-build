#!/usr/bin/env python3
"""Fail-closed verifier for .gitleaksignore content-hash allowances.

Every line of .gitleaksignore that is not blank or a comment must be an exact
gitleaks fingerprint (commit:path:rule:line) with a matching entry in
tools/secret-scan/integrity_allowances.json, and vice versa. For each entry the
verifier re-reads the raw bytes AT THAT SAME COMMIT and proves the flagged line
is a public SHA-256 content pin, not a credential:

  * commit exists in this clone (missing history -> FAIL, never skipped)
  * that commit itself adds the flagged line (wrong commit -> FAIL)
  * file and source blobs exist and equal the recorded blob ids
  * rule is generic-api-key (the only rule ever allowed here)
  * the flagged line holds exactly the recorded key and 64-hex value
  * sha256(source file bytes at that commit) == that 64-hex value
  * JSON files parse with no duplicate keys, and the value is reachable at the
    recorded JSON path (so a duplicate or shadowed key cannot pass)

With --scan, gitleaks is also run on the history reachable from --rev WITHOUT
the ignore file, and the raw findings must equal the allowance set exactly:
any unrelated finding (a real or planted credential) or any allowance the
history does not need -> FAIL.

Exit 0 only when every check passes. No network, no writes.
"""
import argparse, hashlib, json, os, re, subprocess, sys, tempfile

HEX64 = re.compile(r"^[0-9a-f]{64}$")
ALLOWED_RULE = "generic-api-key"


class Fail(Exception):
    pass


def git(repo, *args, binary=False):
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if p.returncode != 0:
        raise Fail("git %s failed: %s" % (" ".join(args), p.stderr.decode(errors="replace").strip()))
    return p.stdout if binary else p.stdout.decode()


def read_ignore(path):
    if not os.path.isfile(path):
        raise Fail("missing %s" % path)
    out = []
    for raw in open(path, encoding="utf-8"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        out.append(line)
    if len(out) != len(set(out)):
        raise Fail(".gitleaksignore has duplicate fingerprints")
    return out


def no_dup_pairs(pairs):
    seen = set()
    for k, _ in pairs:
        if k in seen:
            raise Fail("duplicate JSON key %r" % k)
        seen.add(k)
    return dict(pairs)


def load_registry(path):
    with open(path, encoding="utf-8") as fh:
        reg = json.load(fh, object_pairs_hook=no_dup_pairs)
    if reg.get("schema") != "synapsys.secretscan.allowances.v1":
        raise Fail("registry schema mismatch")
    return reg["allowances"]


def verify_entry(repo, e):
    fp = e["fingerprint"]
    parts = fp.split(":")
    if len(parts) != 4:
        raise Fail("%s: fingerprint must be commit:path:rule:line" % fp)
    commit, path, rule, line = parts
    if (commit, path, rule, line) != (e["commit"], e["path"], e["rule"], str(e["line"])):
        raise Fail("%s: fingerprint fields disagree with registry fields" % fp)
    if rule != ALLOWED_RULE:
        raise Fail("%s: rule %s not allowed" % (fp, rule))
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise Fail("%s: commit must be a full 40-hex sha" % fp)
    if git(repo, "cat-file", "-t", commit).strip() != "commit":
        raise Fail("%s: commit missing" % fp)
    blob = git(repo, "rev-parse", "%s:%s" % (commit, path)).strip()
    if blob != e["file_blob"]:
        raise Fail("%s: file blob %s != recorded %s" % (fp, blob, e["file_blob"]))
    data = git(repo, "cat-file", "blob", blob, binary=True)
    if not data:
        raise Fail("%s: file bytes missing" % fp)
    lines = data.decode("utf-8").split("\n")
    n = int(line)
    if n < 1 or n > len(lines):
        raise Fail("%s: line %d out of range" % (fp, n))
    pin = e["pinned_sha256"]
    if not HEX64.match(pin):
        raise Fail("%s: pinned value is not 64-hex" % fp)
    want = '"%s": "%s"' % (e["key"], pin)
    if lines[n - 1].strip().rstrip(",") != want:
        raise Fail("%s: line %d is %r, expected %r" % (fp, n, lines[n - 1].strip(), want))
    if not line_added_by_commit(repo, commit, path, n):
        raise Fail("%s: commit does not add line %d of %s" % (fp, n, path))
    if e["kind"] == "json_pin":
        doc = json.loads(data.decode("utf-8"), object_pairs_hook=no_dup_pairs)
        node = doc
        for k in e["json_path"]:
            node = node[k]
        if node != pin:
            raise Fail("%s: JSON path value %r != pin" % (fp, node))
    elif e["kind"] != "py_literal":
        raise Fail("%s: unknown kind %s" % (fp, e["kind"]))
    sblob = git(repo, "rev-parse", "%s:%s" % (commit, e["source_path"])).strip()
    if sblob != e["source_blob"]:
        raise Fail("%s: source blob %s != recorded %s" % (fp, sblob, e["source_blob"]))
    sdata = git(repo, "cat-file", "blob", sblob, binary=True)
    if not sdata:
        raise Fail("%s: source bytes missing" % fp)
    actual = hashlib.sha256(sdata).hexdigest()
    if actual != pin:
        raise Fail("%s: sha256(%s)=%s != pin %s" % (fp, e["source_path"], actual, pin))


def line_added_by_commit(repo, commit, path, n):
    """True only if `commit` itself adds new-file line n of path (the same
    commit/line gitleaks attributes the finding to)."""
    diff = git(repo, "show", "--format=", "-U0", "--no-color", "--no-renames", commit, "--", path)
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        start, count = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
        if start <= n < start + count:
            return True
    return False


def raw_findings(repo, rev, gitleaks, cfg=None):
    # gitleaks always also reads <source>/.gitleaksignore, so scan through a
    # worktree-less proxy dir whose .git points at the real object store. The
    # repo's own .gitleaks.toml (rules + existing narrow path allowlist) is
    # still applied, so this is the CI scan minus only the fingerprint file.
    gitdir = git(repo, "rev-parse", "--absolute-git-dir").strip()
    with tempfile.TemporaryDirectory() as td:
        rep = os.path.join(td, "r.json")
        empty = os.path.join(td, "noignore")
        src = os.path.join(td, "src")
        os.mkdir(empty)
        os.mkdir(src)
        with open(os.path.join(src, ".git"), "w") as fh:
            fh.write("gitdir: %s\n" % gitdir)
        cmd = [gitleaks, "detect", "--source", src, "--no-banner", "--redact",
               "--gitleaks-ignore-path", empty, "--log-opts", rev,
               "--report-format", "json", "--report-path", rep]
        cfg = cfg or os.path.join(repo, ".gitleaks.toml")
        if os.path.isfile(cfg):
            cmd += ["--config", cfg]
        p = subprocess.run(cmd, capture_output=True)
        if p.returncode not in (0, 1) or not os.path.exists(rep):
            raise Fail("gitleaks did not run cleanly: %s" % p.stderr.decode(errors="replace")[-500:])
        return sorted({f["Fingerprint"] for f in json.load(open(rep))})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--ignore", default=None)
    ap.add_argument("--registry", default=None)
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--config", default=None)
    ap.add_argument("--gitleaks", default=os.environ.get("GITLEAKS", "gitleaks"))
    a = ap.parse_args(argv)
    repo = os.path.abspath(a.repo)
    ignore = a.ignore or os.path.join(repo, ".gitleaksignore")
    registry = a.registry or os.path.join(repo, "tools", "secret-scan", "integrity_allowances.json")
    try:
        ign = read_ignore(ignore)
        reg = load_registry(registry)
        regfps = [e["fingerprint"] for e in reg]
        if len(regfps) != len(set(regfps)):
            raise Fail("registry has duplicate fingerprints")
        if set(ign) != set(regfps):
            raise Fail("ignore/registry mismatch: unregistered=%s unused=%s"
                       % (sorted(set(ign) - set(regfps)), sorted(set(regfps) - set(ign))))
        for e in reg:
            verify_entry(repo, e)
            print("OK  %s" % e["fingerprint"])
        if a.scan:
            found = raw_findings(repo, a.rev, a.gitleaks, a.config)
            extra = sorted(set(found) - set(ign))
            unused = sorted(set(ign) - set(found))
            if extra:
                raise Fail("unallowed gitleaks findings: %s" % extra)
            if unused:
                raise Fail("allowances not required by this history: %s" % unused)
            print("OK  scan: %d raw findings, all exact verified allowances" % len(found))
    except (Fail, KeyError, ValueError, UnicodeDecodeError, OSError) as ex:
        print("FAIL %s" % ex, file=sys.stderr)
        return 1
    print("PASS %d allowance(s) verified" % len(reg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
