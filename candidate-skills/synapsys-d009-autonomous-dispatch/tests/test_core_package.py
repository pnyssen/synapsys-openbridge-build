import copy, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import d009_core_package as C
import make_core_packages as M

IDX = "a186ba6abe0ac5229a763588f0b7fcd05cfc76a91f82718e8858035c60584720"


class T(unittest.TestCase):
    def good(self):
        return M.task276(IDX)

    def bad(self, pkg, code):
        with self.assertRaises(ValueError) as cm:
            C.validate(pkg)
        self.assertTrue(str(cm.exception).startswith(code), str(cm.exception))

    def test_both_packages_valid_and_distinct_returns(self):
        a, b = self.good(), M.v6c()
        self.assertNotEqual(a["expected_return"], a["controller_expected_return"])
        self.assertIn("CHG-2026-767", a["controller_expected_return"])
        self.assertEqual(b["controller_expected_return"], "RETURN_PORTAL_ACCURACY_INVARIANT_V1")
        self.assertEqual(a["state_revision"], 56)
        self.assertEqual(b["state_revision"], 149)

    def test_lowercase_successor_name_refused(self):  # core regex is upper-case only
        p = self.good(); p["expected_return"] = "RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261214_v5"
        self.bad(p, "D009_EXPECTED_RETURN_MISMATCH")

    def test_root_level_evidence_refused(self):  # the v1.6 script sits at the folder root
        p = self.good(); p["evidence_package_path"] = "05_AI_RETURNS_HASHED/20261214_RET_GEN_claude-code-ss_v20_11_7_release_v1.6.sh"
        self.bad(p, "D009_PATH_IDENTITY_INVALID:EVIDENCE")

    def test_foreign_work_object_path_refused(self):
        p = self.good(); p["evidence_package_path"] = p["evidence_package_path"].replace("ARCHITECTURE", "OTHER")
        self.bad(p, "D009_PATH_IDENTITY_INVALID:EVIDENCE")

    def test_state_outside_state_control_refused(self):
        p = self.good(); p["state_register_path"] = p["evidence_package_path"]
        self.bad(p, "D009_PATH_IDENTITY_INVALID:STATE")

    def test_traversal_and_nonascii(self):
        p = self.good(); p["evidence_package_path"] += "/../x"
        self.bad(p, "D009_PATH_IDENTITY_INVALID:EVIDENCE")
        p = self.good(); p["evidence_package_path"] += "é"
        self.bad(p, "D009_PATH_NON_ASCII:EVIDENCE")

    def test_missing_field_and_marker(self):
        for k in C.REQUIRED:
            p = self.good(); del p[k]; self.bad(p, "D009_PACKAGE_FIELD_MISSING:" + k)
        p = self.good(); p["control_marker"] = "x"; self.bad(p, "D009_CONTROL_MARKER_MISMATCH")

    def test_revision_and_hash_shape(self):
        for v in (0, -1, "56", True, 56.5):
            p = self.good(); p["state_revision"] = v; self.bad(p, "D009_STATE_REVISION_INVALID")
        p = self.good(); p["state_sha256"] = "abc"; self.bad(p, "D009_STATE_SHA_INVALID")
        p = self.good(); p["evidence_package_sha256"] = "z" * 64; self.bad(p, "D009_EVIDENCE_SHA_INVALID")

    def test_prompt_must_carry_every_identity(self):
        for ident in ("WO-SYNAPSYS", "56", IDX, "ODOO_CHANGE_REQUEST_DECISION_CHG-2026-767",
                      "RETURN_D009_ARCH_FOUNDATION_ASSURANCE_OUTCOME_20261214_V5"):
            p = self.good(); p["prompt"] = p["prompt"].replace(ident, "REDACTED")
            with self.assertRaises(ValueError):
                C.validate(p)

    def test_short_prompt(self):
        p = self.good(); p["prompt"] = "x" * 499; self.bad(p, "D009_PROMPT_TOO_SHORT")

    def test_no_auth_material_in_any_form(self):
        for k in ("authorization", "x_api_key", "bearer_token", "headers", "credential", "password"):
            p = self.good(); p[k] = "x"; self.bad(p, "PACKAGE_CARRIES_AUTH_MATERIAL")
        p = self.good(); p["prompt"] += " Bearer abc123"; self.bad(p, "PACKAGE_CARRIES_AUTH_MATERIAL:value")
        p = self.good(); p["prompt"] += " sk-" + "A" * 24; self.bad(p, "PACKAGE_CARRIES_AUTH_MATERIAL:value")
        p = self.good(); p["extra"] = 1; self.bad(p, "PACKAGE_UNKNOWN_FIELD")

    def test_builder_verdict_in_prompt_refused(self):
        p = self.good(); p["prompt"] += " verdict: PASS"; self.bad(p, "PACKAGE_PROMPT_CARRIES_BUILDER_VERDICT")

    def test_generated_files_have_no_secret_shapes(self):
        import tempfile, json, subprocess
        d = tempfile.mkdtemp()
        subprocess.check_call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "make_core_packages.py"), d, IDX])
        for n in os.listdir(d):
            C.validate(json.load(open(os.path.join(d, n))))


if __name__ == "__main__":
    unittest.main()
