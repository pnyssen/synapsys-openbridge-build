"""Cross-implementation equivalence: the reference (Python) and an independently written Node implementation must agree on every
decision vector, and the vectors must be sharp enough that a one-rule defect in the Node implementation is detected."""
import json, os, shutil, subprocess, sys, tempfile, unittest
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H); C = ROOT + "/conformance"
NODE = shutil.which("node")
@unittest.skipUnless(NODE, "node not available")
class Eq(unittest.TestCase):
    def run_node(s, script):
        p = subprocess.run([NODE, script, C + "/vectors.json"], capture_output=True, text=True); s.assertEqual(p.returncode, 0, p.stderr); return json.loads(p.stdout)
    def vectors(s):
        with open(C + "/vectors.json") as f: return json.load(f)
    def test_node_and_python_agree_on_every_vector(s):
        v = s.vectors(); n = s.run_node(C + "/decide.mjs"); s.assertEqual(len(v), len(n))
        s.assertEqual([(c["name"], c["expected"]) for c in v], [(c["name"], x) for c, x in zip(v, n)])
    def test_vectors_regenerate_identically_from_the_reference_implementation(s):
        sys.path.insert(0, C); import make_vectors as M
        for c in s.vectors(): s.assertEqual(M.run(c), c["expected"], c["name"])
    def test_vectors_cover_every_decision_branch(s):
        got = {c["expected"][0].split(":")[0] for c in s.vectors()}
        s.assertTrue({"ADMITTED_OPERATIONAL", "REJECT_NO_AUTH_KEY", "REJECT_UNAUTHENTICATED", "REJECT_NO_TRUSTED_STATE", "REJECT_TOKEN_SCOPE_MISMATCH", "REJECT_WORK_OBJECT_UNKNOWN", "REJECT_WORK_OBJECT_NOT_ELIGIBLE",
                      "REJECT_WORK_OBJECT_CONTEXT_MISMATCH", "REJECT_ACTOR_NOT_ENTITLED", "REJECT_STALE_REVISION", "REJECT_REVISION_CONFLICT", "HELD_SPEND_UNKNOWN", "HELD_NEEDS_D007_RELEASE", "REJECT_NO_SCOPE", "HELD_BUDGET", "REJECT_NO_REVISION"} <= got, got)
    def test_a_one_rule_defect_in_the_second_implementation_is_detected(s):
        with open(C + "/decide.mjs") as fh: src = fh.read()
        d = tempfile.mkdtemp()
        try:
            for old, new in (("if (D.spend.state !== 'KNOWN') return 'HELD_SPEND_UNKNOWN';", ""), ("Number.isInteger(a) && [cx.steward_user, ...cx.members].filter((u) => u !== null).includes(a)", "[cx.steward_user, ...cx.members].includes(a)"), ("if (wo.context !== sc.context) return 'REJECT_WORK_OBJECT_CONTEXT_MISMATCH';", ""),
                             ("sc.state_revision !== ptr.revision ||", "")):
                s.assertIn(old, src)
                m = d + "/m.mjs"
                with open(m, "w") as f: f.write(src.replace(old, new, 1))
                v = s.vectors(); n = s.run_node(m); s.assertNotEqual([c["expected"] for c in v], n, old)
        finally: shutil.rmtree(d)
if __name__ == "__main__": unittest.main()
