"""Preventive correction for the mutation-harness incident: an earlier harness restored the wrong file after a mutant and
left mutated source in the candidate. These tests include a faithful reproduction of that hazard (a test command that
edits the SOURCE directory) and require detection, restoration and a non-zero exit."""
import json, os, shutil, subprocess, sys, tempfile, unittest
H=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(H); sys.path.insert(0,ROOT)
import safe_mutate as S

def w(p,s,m="w"):
    with open(p,m) as f: f.write(s)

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
        s.assertEqual((r["killed"],r["survived"],r["invalid"]),(2,0,0)); s.assertTrue(r["source_unchanged"]); s.assertFalse(r["contaminated"])
        s.assertEqual(r["baseline_tree_id"],r["final_tree_id"]); s.assertEqual(S.tree_hashes(s.src),s.base)
        s.assertEqual([x for x in set(os.listdir(tempfile.gettempdir()))-before if x.startswith("safemut_")],[])
    def test_survivor_reported_not_hidden(s):
        w(s.src+"/tests/t.py","print('weak test')\n"); s.base=S.tree_hashes(s.src)
        r=S.run(s.src,[s.mut()],s.cmd); s.assertEqual((r["killed"],r["survived"]),(0,1))
    def test_invalid_mutations_never_count_as_killed(s):
        r=S.run(s.src,[s.mut("not there","x"),s.mut("x + 1","x + 1"),s.mut("x","y")],s.cmd)   # not found, no-op, ambiguous
        s.assertEqual([m["status"].split(":")[0] for m in r["mutants"]],["INVALID"]*3); s.assertEqual(r["killed"],0)
    def test_incident_reproduction_test_command_edits_source_is_detected_restored_and_flagged(s):
        evil=[sys.executable,"-I","-c","open(%r,'w').write('def f(x):\\n    return 999\\n'); raise SystemExit(1)"%(s.src+"/m.py")]
        r=S.run(s.src,[s.mut()],evil)
        s.assertTrue(r["contaminated"]); s.assertIn("SOURCE_CONTAMINATED_AND_RESTORED",r["mutants"][0]["status"])
        s.assertEqual(r["mutants"][0]["contamination"],["m.py"]); s.assertEqual(S.tree_hashes(s.src),s.base); s.assertTrue(r["source_unchanged"])
    def test_extra_file_dropped_into_source_is_detected_and_removed(s):
        evil=[sys.executable,"-I","-c","open(%r,'w').write('x')"%(s.src+"/stray.txt")]
        r=S.run(s.src,[s.mut()],evil); s.assertTrue(r["contaminated"]); s.assertFalse(os.path.exists(s.src+"/stray.txt")); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_deleted_source_file_is_restored(s):
        evil=[sys.executable,"-I","-c","import os; os.remove(%r)"%(s.src+"/m.py")]
        r=S.run(s.src,[s.mut()],evil); s.assertTrue(r["contaminated"]); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_mutant_n_never_sees_mutant_n_minus_1(s):
        # exit 0 only if this copy has NO trace of the first mutation; mutant 2 must SURVIVE, so a leak would turn it into KILLED
        chk=[sys.executable,"-I","-c","import sys; sys.exit(1 if 'x + 7' in open('m.py').read() else 0)"]
        r=S.run(s.src,[s.mut("x + 1","x + 7"),s.mut("return","return  ")],chk)
        s.assertEqual([m["status"] for m in r["mutants"]],["KILLED","SURVIVED"]); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_timeout_after_source_edit_still_restores_and_flags(s):
        evil=[sys.executable,"-I","-c","import time; open(%r,'a').write('#'); time.sleep(30)"%(s.src+"/m.py")]
        with s.assertRaises(subprocess.TimeoutExpired): S.run(s.src,[s.mut()],evil,timeout=1)
        s.assertEqual(S.tree_hashes(s.src),s.base)                      # finally-block restoration
    @unittest.skipIf(os.geteuid()==0,"root bypasses file permissions; restoration test above is the control")
    def test_source_is_read_only_during_run_for_non_root(s):
        evil=[sys.executable,"-I","-c","open(%r,'w').write('junk')"%(s.src+"/m.py")]
        r=S.run(s.src,[s.mut()],evil); s.assertFalse(r["contaminated"]); s.assertEqual(S.tree_hashes(s.src),s.base)
    def test_permissions_restored_after_run(s):
        S.run(s.src,[s.mut()],s.cmd); s.assertTrue(os.access(s.src+"/m.py",os.W_OK) or os.geteuid()==0)
        pass
    def test_cli_exit_codes_and_report(s):
        mf=s.d+"/mut.json"; w(mf,json.dumps([s.mut()])); rep=s.d+"/r.json"
        p=subprocess.run([sys.executable,"-I",ROOT+"/safe_mutate.py",s.src,mf,"--report",rep,"--"]+s.cmd,capture_output=True)
        s.assertEqual(p.returncode,0,p.stdout+p.stderr); s.assertTrue(json.loads(open(rep).read())["source_unchanged"])
        evil=[sys.executable,"-I","-c","open(%r,'a').write('#')"%(s.src+"/m.py")]
        p=subprocess.run([sys.executable,"-I",ROOT+"/safe_mutate.py",s.src,mf,"--"]+evil,capture_output=True); s.assertEqual(p.returncode,3)
        p=subprocess.run([sys.executable,"-I",ROOT+"/safe_mutate.py",s.src,mf,"--",sys.executable,"-c","pass"],capture_output=True); s.assertEqual(p.returncode,1)  # survivor
if __name__=="__main__": unittest.main(verbosity=1)
