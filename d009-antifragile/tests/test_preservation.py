"""SUPPLEMENT04 consolidated delta, weakness 3: the mutation harness must preserve original source CONTENT, PERMISSIONS and applicable
metadata, verified INDEPENDENTLY (preservation_check.py shares no code with safe_mutate.py) after success, baseline failure,
contamination, interruption (SIGTERM, SIGINT) and SIGKILL + recovery."""
import json, os, shutil, signal, subprocess, sys, tempfile, time, unittest
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H)
PC = [sys.executable, "-I", ROOT + "/preservation_check.py"]; SM = [sys.executable, "-I", ROOT + "/safe_mutate.py"]
sys.path.insert(0, ROOT); import preservation_check as P

def w(p, s):
    with open(p, "w") as f: f.write(s)

SLOW = [sys.executable, "-I", "-c", "import sys,time\nt=open('m.py').read()\nsys.exit(0) if 'x + 1' in t else (time.sleep(40) or 1)"]
FAST = [sys.executable, "-I", "tests/t.py"]

class Pres(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(); s.src = s.d + "/src"; os.makedirs(s.src + "/tests"); os.makedirs(s.src + "/emptydir")
        w(s.src + "/m.py", "def f(x):\n    return x + 1\n"); w(s.src + "/tests/t.py", "import sys; sys.path.insert(0,'.')\nimport m\nassert m.f(1)==2\n")
        w(s.src + "/ro.txt", "readonly\n"); w(s.src + "/run.sh", "#!/bin/sh\n")
        for p, m in (("m.py", 0o664), ("tests/t.py", 0o640), ("ro.txt", 0o444), ("run.sh", 0o755)): os.chmod(s.src + "/" + p, m)
        os.chmod(s.src + "/tests", 0o750)
        for p in ("m.py", "tests/t.py", "ro.txt", "run.sh", "tests", "emptydir"): os.utime(s.src + "/" + p, ns=(1_700_000_000_000_000_000, 1_700_000_000_123_456_789))
        s.man = s.d + "/before.json"; subprocess.run(PC + ["snapshot", s.src, s.man], check=True); s.muts = s.d + "/mut.json"
        with open(s.muts, "w") as fh: json.dump([{"file": "m.py", "old": "x + 1", "new": "x + 2"}, {"file": "m.py", "old": "x + 1", "new": "x"}], fh)
    def tearDown(s):
        for dp, dn, fn in os.walk(s.d):
            for n in dn + fn: 
                try: os.chmod(os.path.join(dp, n), 0o777 if n in dn else 0o666)
                except OSError: pass
        shutil.rmtree(s.d, ignore_errors=True)
    def verify(s): return subprocess.run(PC + ["verify", s.src, s.man], capture_output=True, text=True)
    def assertPreserved(s):
        v = s.verify(); s.assertEqual((v.returncode, v.stdout.strip()), (0, "PRESERVED"), v.stdout)

    def test_successful_run_preserves_modes_owner_mtime_content_and_empty_dirs(s):
        p = subprocess.run(SM + [s.src, s.muts, "--"] + FAST, capture_output=True, text=True); s.assertEqual(p.returncode, 0, p.stdout + p.stderr); s.assertPreserved()
        s.assertEqual(oct(os.stat(s.src + "/m.py").st_mode & 0o777), "0o664")      # the original defect turned 664 into 644
        s.assertEqual(oct(os.stat(s.src + "/ro.txt").st_mode & 0o777), "0o444")
        s.assertEqual(os.stat(s.src + "/m.py").st_mtime_ns, 1_700_000_000_123_456_789)
    def test_baseline_failure_preserves_source(s):
        p = subprocess.run(SM + [s.src, s.muts, "--", sys.executable, "-c", "raise SystemExit(1)"], capture_output=True, text=True)
        s.assertEqual(p.returncode, 4); s.assertPreserved()
    def test_metadata_only_contamination_is_detected_and_restored(s):       # content-only hashing (previous harness) could not see this
        code = ("import os,sys\nt=open('m.py').read()\nif 'x + 1' in t: sys.exit(0)\nM=%r\nos.chmod(M,0o600); os.utime(M,ns=(5,5))\nsys.exit(1)\n" % (s.src + "/m.py"))
        p = subprocess.run(SM + [s.src, s.muts, "--", sys.executable, "-I", "-c", code], capture_output=True, text=True)
        s.assertEqual(p.returncode, 3, p.stdout); s.assertIn("SOURCE_CONTAMINATED_AND_RESTORED", p.stdout); s.assertPreserved()
    def test_extra_file_and_deleted_file_and_extra_dir_contamination_restored(s):
        code = ("import os,shutil,sys\nt=open('m.py').read()\nif 'x + 1' in t: sys.exit(0)\nS=%r\nos.chmod(S+'/m.py',0o644); open(S+'/stray','w').write('x')\nos.makedirs(S+'/newdir')\nos.chmod(S+'/ro.txt',0o644); os.remove(S+'/ro.txt')\nsys.exit(1)\n" % s.src)
        p = subprocess.run(SM + [s.src, s.muts, "--", sys.executable, "-I", "-c", code], capture_output=True, text=True)
        s.assertEqual(p.returncode, 3, p.stdout); s.assertPreserved(); s.assertFalse(os.path.exists(s.src + "/stray")); s.assertFalse(os.path.exists(s.src + "/newdir"))
    def _interrupt(s, sig):
        p = subprocess.Popen(SM + ["--work-root", s.d, s.src, s.muts, "--"] + SLOW, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        line = p.stderr.readline(); s.assertIn("RECOVERY_JOURNAL=", line); work = line.strip().split("=", 1)[1]
        time.sleep(1.5); p.send_signal(sig); out, err = p.communicate(timeout=30); return p.returncode, work, out
    def test_sigterm_mid_mutant_restores_and_exits_130(s):
        rc, work, out = s._interrupt(signal.SIGTERM); s.assertEqual(rc, 130, out); s.assertIn("INTERRUPTED", out); s.assertPreserved()
    def test_sigint_mid_mutant_restores_and_exits_130(s):
        rc, work, out = s._interrupt(signal.SIGINT); s.assertEqual(rc, 130, out); s.assertPreserved()
    def test_sigkill_leaves_source_protected_and_recover_restores_exactly(s):
        p = subprocess.Popen(SM + ["--work-root", s.d, s.src, s.muts, "--"] + SLOW, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        work = p.stderr.readline().strip().split("=", 1)[1]; time.sleep(1.5); p.kill(); p.communicate(timeout=30)
        v = s.verify(); s.assertEqual(v.returncode, 1, "SIGKILL must leave detectable damage (read-only protection not lifted)"); s.assertIn("mode", v.stdout)
        r = subprocess.run(SM + ["--recover", work], capture_output=True, text=True); s.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s.assertTrue(json.loads(r.stdout)["verified_equal_to_baseline"]); s.assertPreserved(); s.assertFalse(os.path.exists(work))
    def test_sigkill_after_content_damage_recover_restores_content(s):
        p = subprocess.Popen(SM + ["--work-root", s.d, s.src, s.muts, "--"] + SLOW, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        work = p.stderr.readline().strip().split("=", 1)[1]; time.sleep(1.5); p.kill(); p.communicate(timeout=30)
        os.chmod(s.src + "/m.py", 0o644); w(s.src + "/m.py", "CORRUPT\n"); w(s.src + "/stray", "x")
        r = subprocess.run(SM + ["--recover", work], capture_output=True, text=True); s.assertEqual(r.returncode, 0, r.stdout); s.assertPreserved()
    def test_recover_reports_failure_and_keeps_the_journal_when_it_cannot_restore(s):
        p = subprocess.Popen(SM + ["--work-root", s.d, s.src, s.muts, "--"] + SLOW, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        work = p.stderr.readline().strip().split("=", 1)[1]; time.sleep(1.5); p.kill(); p.communicate(timeout=30)
        os.chmod(s.src + "/m.py", 0o644); w(s.src + "/m.py", "CORRUPT\n"); os.remove(work + "/pristine/m.py")        # snapshot lost: restoration impossible
        r = subprocess.run(SM + ["--recover", work], capture_output=True, text=True); s.assertEqual(r.returncode, 1, r.stdout)
        s.assertFalse(json.loads(r.stdout)["verified_equal_to_baseline"]); s.assertTrue(os.path.exists(work + "/RECOVERY.json"))   # journal kept, damage not hidden
        s.assertEqual(s.verify().returncode, 1)
    def test_recover_does_not_claim_success_when_post_restore_state_still_differs(s):      # e.g. an unprivileged recover that cannot restore ownership
        p = subprocess.Popen(SM + ["--work-root", s.d, s.src, s.muts, "--"] + SLOW, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        work = p.stderr.readline().strip().split("=", 1)[1]; time.sleep(1.5); p.kill(); p.communicate(timeout=30)
        with open(work + "/RECOVERY.json") as fh: j = json.load(fh)
        j["baseline_meta"]["m.py"][2] = 12345                                              # owner we cannot give it back
        with open(work + "/RECOVERY.json", "w") as fh: json.dump(j, fh)
        import safe_mutate as S0; keep = S0._chown; S0._chown = lambda *a: None
        try: ok, rep = S0.recover(work)
        finally: S0._chown = keep
        s.assertFalse(ok); s.assertFalse(rep["verified_equal_to_baseline"]); s.assertTrue(os.path.exists(work + "/RECOVERY.json"))
    def test_independent_checker_flags_each_kind_of_change(s):
        for f, mut in (("m.py", lambda p: os.chmod(p, 0o600)), ("m.py", lambda p: os.utime(p, ns=(9, 9))), ("m.py", lambda p: w(p, "z")), ("emptydir", lambda p: os.chmod(p, 0o700))):
            subprocess.run(PC + ["snapshot", s.src, s.man], check=True)
            before = os.stat(s.src + "/" + f); mut(s.src + "/" + f); v = s.verify(); s.assertEqual(v.returncode, 1, (f, v.stdout))
            os.chmod(s.src + "/" + f, before.st_mode & 0o7777); os.utime(s.src + "/" + f, ns=(before.st_atime_ns, before.st_mtime_ns))
    def test_content_id_ignores_mtime_but_not_mode_or_content(s):
        a = P.content_id(s.src); os.utime(s.src + "/m.py", ns=(1, 1)); s.assertEqual(P.content_id(s.src), a)
        os.chmod(s.src + "/m.py", 0o600); s.assertNotEqual(P.content_id(s.src), a)
if __name__ == "__main__": unittest.main(verbosity=1)
