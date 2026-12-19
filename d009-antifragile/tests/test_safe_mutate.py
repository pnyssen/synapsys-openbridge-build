"""Preventive correction for the mutation-harness incident (earlier ad hoc harness restored the wrong file and left mutated
source in the candidate), hardened after D009 SUPPLEMENT04: contamination fixtures work for unprivileged users (they chmod
before writing, like a real owner-level corruption), the unmutated copy must pass first, and only a test-failure exit code is
credited as a kill (exit 127 / timeouts / missing runner are INFRA_ERROR)."""
import json, os, shutil, subprocess, sys, tempfile, unittest
H=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(H); sys.path.insert(0,ROOT)
import safe_mutate as S

def w(p,s,m="w"):
    with open(p,m) as f: f.write(s)

def evil(src, body):
    """Test command: passes on the unmutated copy (contains 'x + 1'); on a mutant it runs `body` against the real SOURCE then fails."""
    code=("import os,sys,time\nt=open('m.py').read()\nif 'x + 1' in t: sys.exit(0)\nM=%r\nos.chmod(M,0o644) if os.path.exists(M) else None\n%s\nsys.exit(1)\n"%(src+"/m.py",body))
    return [sys.executable,"-I","-c",code]

class T(unittest.TestCase):
    def setUp(s):
        s.d=tempfile.mkdtemp(); s.src=s.d+"/src"; os.makedirs(s.src+"/tests")
        w(s.src+"/m.py","def f(x):\n    return x + 1\n")
        w(s.src+"/tests/t.py","import sys; sys.path.insert(0,'.')\nimport m\nassert m.f(1)==2\n")
        s.base=S.tree_hashes(s.src); s.cmd=[sys.executable,"-I","tests/t.py"]
    def tearDown(s):
        S._set_readonly(s.src,False); shutil.rmtree(s.d,ignore_errors=True)
    def mut(s,old="x + 1",new="x + 2",f="m.py"): return {"file":f,"old":old,"new":new}

    def test_clean_run_leaves_source_byte_identical_and_cleans_copies(s):
        before=set(os.listdir(tempfile.gettempdir()))
        r=S.run(s.src,[s.mut(),s.mut("x + 1","x")],s.cmd)
        s.assertEqual((r["killed"],r["survived"],r["invalid"],r["infra"]),(2,0,0,0)); s.assertTrue(r["source_unchanged"]); s.assertFalse(r["contaminated"])
        s.assertEqual(r["baseline_tree_id"],r["final_tree_id"]); s.assertEqual(S.tree_hashes(s.src),s.base)
        s.assertEqual([x for x in set(os.listdir(tempfile.gettempdir()))-before if x.startswith("safemut_")],[])
    def test_survivor_reported_not_hidden(s):
        w(s.src+"/tests/t.py","print('weak test')\n")
        r=S.run(s.src,[s.mut()],s.cmd); s.assertEqual((r["killed"],r["survived"]),(0,1))
    def test_invalid_mutations_never_count_as_killed(s):
        r=S.run(s.src,[s.mut("not there","x"),s.mut("x + 1","x + 1"),s.mut("x","y")],s.cmd)   # not found, no-op, ambiguous
        s.assertEqual([m["status"].split(":")[0] for m in r["mutants"]],["INVALID"]*3); s.assertEqual(r["killed"],0)
    def test_incident_reproduction_test_command_edits_source_is_detected_restored_and_flagged(s):
        r=S.run(s.src,[s.mut()],evil(s.src,"open(M,'w').write('def f(x):\\n    return 999\\n')"))
        s.assertTrue(r["contaminated"]); s.assertIn("SOURCE_CONTAMINATED_AND_RESTORED",r["mutants"][0]["status"])
        s.assertEqual(r["mutants"][0]["contamination"],["m.py"]); s.assertEqual(S.tree_hashes(s.src),s.base); s.assertTrue(r["source_unchanged"])
    def test_extra_file_dropped_into_source_is_detected_and_removed(s):
        r=S.run(s.src,[s.mut()],evil(s.src,"open(%r,'w').write('x')"%(s.src+"/stray.txt")))
        s.assertTrue(r["contaminated"]); s.assertFalse(os.path.exists(s.src+"/stray.txt")); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_deleted_source_file_is_restored(s):
        r=S.run(s.src,[s.mut()],evil(s.src,"os.remove(M)")); s.assertTrue(r["contaminated"]); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_timeout_after_source_edit_is_infra_error_still_restored_and_flagged(s):
        r=S.run(s.src,[s.mut()],evil(s.src,"open(M,'a').write('#'); time.sleep(30)"),timeout=2)
        s.assertTrue(r["mutants"][0]["status"].startswith("INFRA_ERROR: timeout")); s.assertTrue(r["contaminated"]); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_mutant_n_never_sees_mutant_n_minus_1(s):
        chk=[sys.executable,"-I","-c","import sys; sys.exit(1 if 'x + 7' in open('m.py').read() else 0)"]
        r=S.run(s.src,[s.mut("x + 1","x + 7"),s.mut("return","return  ")],chk)
        s.assertEqual([m["status"] for m in r["mutants"]],["KILLED","SURVIVED"]); s.assertEqual(S.tree_hashes(s.src),s.base)
    @unittest.skipIf(os.geteuid()==0,"root bypasses file permissions; restoration tests above are the control for root")
    def test_source_is_read_only_during_run_for_non_root(s):
        chk=[sys.executable,"-I","-c","import sys\nif 'x + 1' in open('m.py').read(): sys.exit(0)\ntry: open(%r,'w').write('junk')\nexcept PermissionError: sys.exit(1)\nsys.exit(0)"%(s.src+"/m.py")]
        r=S.run(s.src,[s.mut()],chk); s.assertEqual(r["mutants"][0]["status"],"KILLED"); s.assertFalse(r["contaminated"]); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_permissions_restored_after_run(s):
        S.run(s.src,[s.mut()],s.cmd); w(s.src+"/m.py","def f(x):\n    return x + 1\n")
    def test_d009_runner_exit_127_on_mutant_is_infra_error_not_killed(s):
        cmd=["sh","-c","grep -q 'x + 1' m.py || exit 127"]
        r=S.run(s.src,[s.mut()],cmd); s.assertTrue(r["mutants"][0]["status"].startswith("INFRA_ERROR")); s.assertEqual((r["killed"],r["infra"]),(0,1))
    def test_missing_runner_fails_baseline_and_runs_no_mutants(s):
        r=S.run(s.src,[s.mut()],["definitely-not-a-command-xyz"]); s.assertIn("runner not found",r["baseline_failed"]); s.assertEqual(r["mutants"],[]); s.assertTrue(r["source_unchanged"])
    def test_failing_unmutated_baseline_aborts_with_no_credit(s):
        w(s.src+"/tests/t.py","import sys; sys.exit(1)\n")
        r=S.run(s.src,[s.mut()],s.cmd); s.assertTrue(r["baseline_failed"]); s.assertEqual(r["mutants"],[]); s.assertEqual(r["killed"],0)
    def test_custom_fail_codes_are_honoured(s):
        cmd=["sh","-c","grep -q 'x + 1' m.py || exit 7"]
        s.assertEqual(S.run(s.src,[s.mut()],cmd,fail_codes=(7,))["mutants"][0]["status"],"KILLED")
        s.assertTrue(S.run(s.src,[s.mut()],cmd)["mutants"][0]["status"].startswith("INFRA_ERROR"))
    def test_cli_exit_codes_and_report(s):
        mf=s.d+"/mut.json"; w(mf,json.dumps([s.mut()])); rep=s.d+"/r.json"; py=[sys.executable,"-I",ROOT+"/safe_mutate.py"]
        p=subprocess.run(py+[s.src,mf,"--report",rep,"--"]+s.cmd,capture_output=True); s.assertEqual(p.returncode,0,p.stdout+p.stderr)
        with open(rep) as f: s.assertTrue(json.load(f)["source_unchanged"])
        p=subprocess.run(py+[s.src,mf,"--"]+evil(s.src,"open(M,'a').write('#')"),capture_output=True); s.assertEqual(p.returncode,3)
        p=subprocess.run(py+[s.src,mf,"--",sys.executable,"-c","pass"],capture_output=True); s.assertEqual(p.returncode,1)
        p=subprocess.run(py+[s.src,mf,"--","sh","-c","grep -q 'x + 1' m.py || exit 127"],capture_output=True); s.assertEqual(p.returncode,1)
        p=subprocess.run(py+[s.src,mf,"--","definitely-not-a-command-xyz"],capture_output=True); s.assertEqual(p.returncode,4)
        s.assertEqual(S.tree_hashes(s.src),s.base)
if __name__=="__main__": unittest.main(verbosity=1)
