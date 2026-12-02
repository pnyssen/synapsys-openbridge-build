#!/usr/bin/env python3
"""Regression tests for the D007 Gitleaks correction. Offline; writes only to
throwaway git worktrees that are removed afterwards and never pushed.

Run:  GITLEAKS=/path/to/gitleaks python3 -I tools/secret-scan/test_secret_scan.py
Repo defaults to the current git top level (override with SECRET_SCAN_REPO).

  T1  baseline: the committed allowances verify, and the CI-equivalent scan is clean
  T2  synthetic credentials (generic key in the allow-listed file, AWS key, GitHub
      token) are still detected and the verifier rejects them
  T3  a different 64-hex value under the same key in the same file is detected
      (no broad 64-hex / key / path allowance)
  T4  rebase simulation: identical pin line re-committed under a new commit id is
      detected and blocked (the original failure mechanism)
  T5  integrity mismatches fail closed: pin, line, commit, path, rule, blobs,
      missing source bytes, missing commit, unregistered/unused fingerprint,
      duplicate registry key, duplicate JSON key in the pinned file
"""
import copy, hashlib, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("SECRET_SCAN_REPO") or subprocess.run(
    ["git", "-C", HERE, "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
GL = os.environ.get("GITLEAKS", "gitleaks")
VERIFY = os.path.join(HERE, "verify_allowances.py")
REG = os.path.join(REPO, "tools", "secret-scan", "integrity_allowances.json")
IGN = os.path.join(REPO, ".gitleaksignore")
ID = ["-c", "user.name=secret-scan-test", "-c", "user.email=secret-scan-test@invalid", "-c", "commit.gpgsign=false"]

# Synthetic, never-valid credentials, assembled at runtime so this file itself
# does not trip the scanner.
FAKE_GENERIC = "Zx9Qm4Lp7Rt2Vw8Ny3Kb6Hd1Fj5Gs0Ac"
FAKE_AWS = "AKIA" + "Q7XJ3KZ5M2WN8R4T"
FAKE_GH = "ghp_" + "R8mK2xV9qL4tZ7wN1cB5hJ3fD6sG0pY2eUaQ"


def wr(path, text):
    with open(path, "w") as fh:
        fh.write(text)


def rd(path):
    with open(path) as fh:
        return fh.read()


def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def verify(*extra, repo=REPO):
    return run([sys.executable, "-I", VERIFY, "--repo", repo, "--gitleaks", GL, *extra])


def gitleaks_findings(src):
    # Scan the history reachable from HEAD only (what CI scans). gitleaks'
    # default is --all, which would also scan unrelated local branches.
    with tempfile.TemporaryDirectory() as td:
        rep = os.path.join(td, "r.json")
        p = run([GL, "detect", "--source", src, "--no-banner", "--redact", "--log-opts", "HEAD",
                 "--report-format", "json", "--report-path", rep])
        return p.returncode, [f["Fingerprint"] for f in json.loads(rd(rep))]


def json_pin(at_head=False):
    """A json_pin allowance; with at_head, one whose pin line is in HEAD's file."""
    reg = json.loads(rd(REG))["allowances"]
    pins = [e for e in reg if e["kind"] == "json_pin"]
    if at_head:
        def head_has(e):
            p = run(["git", "-C", REPO, "show", "HEAD:" + e["path"]])
            return p.returncode == 0 and ('"%s": "%s"' % (e["key"], e["pinned_sha256"])) in p.stdout
        pins = [e for e in pins if head_has(e)]
    assert pins, "no json_pin allowance applicable"
    return pins[-1], reg


class Worktree:
    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix="ssw-")
        os.rmdir(self.dir)
        p = run(["git", "-C", REPO, "worktree", "add", "-q", "--detach", self.dir, "HEAD"])
        assert p.returncode == 0, p.stderr
        return self

    def commit(self, msg):
        run(["git", *ID, "-C", self.dir, "add", "-A"])
        p = run(["git", *ID, "-C", self.dir, "commit", "-q", "-m", msg])
        assert p.returncode == 0, p.stderr
        return run(["git", "-C", self.dir, "rev-parse", "HEAD"]).stdout.strip()

    def __exit__(self, *a):
        run(["git", "-C", REPO, "worktree", "remove", "--force", self.dir])
        shutil.rmtree(self.dir, ignore_errors=True)


class T1Baseline(unittest.TestCase):
    def test_allowances_verify_and_scan_exact(self):
        p = verify("--scan")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("PASS", p.stdout)

    def test_ci_equivalent_scan_clean(self):
        rc, found = gitleaks_findings(REPO)
        self.assertEqual((rc, found), (0, []))


class T2SyntheticCredentials(unittest.TestCase):
    def test_planted_credentials_detected(self):
        e, _ = json_pin(at_head=True)
        with Worktree() as w:
            path = os.path.join(w.dir, e["path"])
            lines = rd(path).split("\n")
            lines.insert(1, ' "api_key": "%s",' % FAKE_GENERIC)
            wr(path, "\n".join(lines))
            with open(os.path.join(w.dir, "planted_test_creds.env"), "w") as fh:
                fh.write("aws_access_key_id = %s\nGITHUB_TOKEN=%s\n" % (FAKE_AWS, FAKE_GH))
            sha = w.commit("synthetic credential plant (test only, never pushed)")
            rc, found = gitleaks_findings(w.dir)
            self.assertEqual(rc, 1)
            mine = [f for f in found if f.startswith(sha)]
            self.assertTrue(any(f.startswith("%s:%s:" % (sha, e["path"])) for f in mine), found)
            self.assertTrue(any(":aws-access-token:" in f for f in mine), found)
            self.assertTrue(any(":github-pat:" in f for f in mine), found)
            p = verify("--scan", "--rev", sha, repo=w.dir)
            self.assertEqual(p.returncode, 1)
            self.assertIn("unallowed gitleaks findings", p.stderr)


class T3NoBroad64Hex(unittest.TestCase):
    def test_other_hex_same_key_same_file_detected(self):
        e, _ = json_pin(at_head=True)
        with Worktree() as w:
            path = os.path.join(w.dir, e["path"])
            src = rd(path)
            self.assertTrue(e["pinned_sha256"] in src, "pin not in HEAD file")
            wr(path, src.replace(e["pinned_sha256"], hashlib.sha256(b"synthetic, not a real pin").hexdigest(), 1))
            sha = w.commit("different 64-hex under same key")
            rc, found = gitleaks_findings(w.dir)
            self.assertEqual(rc, 1)
            self.assertTrue(any(f.startswith("%s:%s:generic-api-key:" % (sha, e["path"])) for f in found), found)


class T4RebaseRegression(unittest.TestCase):
    def test_same_line_new_commit_id_blocked(self):
        e, _ = json_pin(at_head=True)
        with Worktree() as w:
            path = os.path.join(w.dir, e["path"])
            src = rd(path)
            wr(path, src.replace(e["pinned_sha256"], "0" * 64, 1))
            w.commit("drop pin")
            wr(path, src)
            sha = w.commit("re-add identical pin line (what a rebase does)")
            rc, found = gitleaks_findings(w.dir)
            self.assertEqual(rc, 1, "rebased pin under a new commit id must be flagged")
            self.assertTrue(any(f.startswith(sha) for f in found), found)
            p = verify("--scan", "--rev", sha, repo=w.dir)
            self.assertEqual(p.returncode, 1)
            self.assertIn("unallowed gitleaks findings", p.stderr)


class T5IntegrityMismatch(unittest.TestCase):
    def mutate(self, fn, ignore_extra=None):
        e, reg = json_pin()
        reg = copy.deepcopy(reg)
        tgt = [x for x in reg if x["fingerprint"] == e["fingerprint"]][0]
        old = tgt["fingerprint"]
        fn(tgt)
        c, p, r, l = tgt["commit"], tgt["path"], tgt["rule"], tgt["line"]
        tgt["fingerprint"] = "%s:%s:%s:%s" % (c, p, r, l)
        with tempfile.TemporaryDirectory() as td:
            rp, ip = os.path.join(td, "reg.json"), os.path.join(td, "ign")
            wr(rp, json.dumps({"schema": "synapsys.secretscan.allowances.v1", "allowances": reg}))
            ign = rd(IGN).replace(old, tgt["fingerprint"])
            if ignore_extra:
                ign += ignore_extra + "\n"
            wr(ip, ign)
            return verify("--registry", rp, "--ignore", ip)

    def assertFails(self, p, needle):
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn(needle, p.stderr)

    def test_control_unmutated_passes(self):
        self.assertEqual(self.mutate(lambda t: None).returncode, 0)

    def test_pin_one_char(self):
        self.assertFails(self.mutate(lambda t: t.update(pinned_sha256=t["pinned_sha256"][:-1] + ("0" if t["pinned_sha256"][-1] != "0" else "1"))), "expected")

    def test_wrong_line(self):
        self.assertFails(self.mutate(lambda t: t.update(line=t["line"] + 1)), "line")

    def test_wrong_commit(self):
        head = run(["git", "-C", REPO, "rev-parse", "HEAD"]).stdout.strip()
        self.assertFails(self.mutate(lambda t: t.update(commit=head)), "FAIL")

    def test_missing_commit(self):
        self.assertFails(self.mutate(lambda t: t.update(commit="f" * 40)), "FAIL")

    def test_wrong_path(self):
        self.assertFails(self.mutate(lambda t: t.update(path=t["path"].replace(".json", "_x.json"))), "FAIL")

    def test_wrong_rule(self):
        self.assertFails(self.mutate(lambda t: t.update(rule="aws-access-token")), "not allowed")

    def test_wrong_file_blob(self):
        self.assertFails(self.mutate(lambda t: t.update(file_blob="0" * 40)), "file blob")

    def test_wrong_source_blob(self):
        self.assertFails(self.mutate(lambda t: t.update(source_blob="0" * 40)), "source blob")

    def test_missing_source_bytes(self):
        self.assertFails(self.mutate(lambda t: t.update(source_path=t["source_path"] + ".missing")), "FAIL")

    def test_unregistered_fingerprint(self):
        self.assertFails(self.mutate(lambda t: None, ignore_extra="0" * 40 + ":x.txt:generic-api-key:1"), "unregistered")

    def test_duplicate_registry_key(self):
        with tempfile.TemporaryDirectory() as td:
            rp = os.path.join(td, "reg.json")
            raw = rd(REG).replace('"schema":', '"allowances": [], "schema":', 1)
            wr(rp, raw)
            self.assertFails(verify("--registry", rp), "duplicate JSON key")

    def test_duplicate_json_key_in_pinned_file(self):
        e, reg = json_pin(at_head=True)
        with Worktree() as w:
            path = os.path.join(w.dir, e["path"])
            lines = rd(path).split("\n")
            assert lines[0].strip() == "{"
            # A second "source_pins" object (duplicate key) that this commit adds,
            # holding the pin line. Every other check would pass; only the
            # duplicate-key refusal can stop it.
            lines[1:1] = [' "source_pins": {', '  "%s": "%s"' % (e["key"], e["pinned_sha256"]), ' },']
            wr(path, "\n".join(lines))
            sha = w.commit("duplicate key shadowing")
            n = [3]
            blob = run(["git", "-C", w.dir, "rev-parse", "%s:%s" % (sha, e["path"])]).stdout.strip()
            reg2 = copy.deepcopy(reg)
            t = [x for x in reg2 if x["fingerprint"] == e["fingerprint"]][0]
            t.update(commit=sha, line=n[0], file_blob=blob)
            t["fingerprint"] = "%s:%s:%s:%s" % (sha, t["path"], t["rule"], n[0])
            with tempfile.TemporaryDirectory() as td:
                rp, ip = os.path.join(td, "reg.json"), os.path.join(td, "ign")
                wr(rp, json.dumps({"schema": "synapsys.secretscan.allowances.v1", "allowances": reg2}))
                wr(ip, rd(IGN).replace(e["fingerprint"], t["fingerprint"]))
                p = verify("--registry", rp, "--ignore", ip, repo=w.dir)
                self.assertFails(p, "duplicate JSON key")


if __name__ == "__main__":
    unittest.main(verbosity=2)
