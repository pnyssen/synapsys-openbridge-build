import hashlib, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import return_intake as ri
E = ri.load()

def body(t, header=None, secs=None, extra=""):
    e = E[t]
    secs = e["required_sections"] if secs is None else secs
    s = (header or e["packet_line"]) + "\n\n"
    for x in secs: s += "## %s\nVerdict: ACCEPT. Evidence: read and ran the listed checks. Residual: none named.\n\n" % x
    return (s + extra + "padding " * 80)

class T(unittest.TestCase):
    def run_one(self, t, text, name=None, claim="auto"):
        d = tempfile.mkdtemp(); p = os.path.join(d, name or E[t]["return_name"])
        open(p, "w").write(text); b = open(p, "rb").read()
        c = hashlib.sha256(b).hexdigest() if claim == "auto" else claim
        return ri.check(t, p, c)[0]
    def test_match_all(self):
        for t in E: self.assertEqual(self.run_one(t, body(t)), "MATCH")
    def test_wrong_hash_claim(self):
        for t in E: self.assertEqual(self.run_one(t, body(t), claim="0" * 64), "MISMATCH")
    def test_missing_hash_claim(self):
        self.assertEqual(self.run_one("T1", body("T1"), claim=""), "MISMATCH")
    def test_wrong_name(self):
        self.assertEqual(self.run_one("T1", body("T1"), name="RETURN_X.md"), "MISMATCH")
    def test_cross_transfer_name(self):
        self.assertEqual(self.run_one("T1", body("T1"), name=E["T2"]["return_name"]), "MISMATCH")
    def test_wrong_packet_hash(self):
        h = E["T1"]["packet_line"][:-4] + "dead"
        self.assertEqual(self.run_one("T1", body("T1", header=h)), "MISMATCH")
    def test_header_not_first_line(self):
        self.assertEqual(self.run_one("T3", "preamble\n" + body("T3")), "MISMATCH")
    def test_other_transfers_header(self):
        self.assertEqual(self.run_one("T1", body("T1", header=E["T2"]["packet_line"])), "MISMATCH")
    def test_missing_section(self):
        self.assertEqual(self.run_one("T3", body("T3", secs=["A01", "A02", "A03", "A04", "A05"])), "MISMATCH")
    def test_section_without_verdict(self):
        t = body("T3").replace("Verdict: ACCEPT.", "Looks fine.", 1)
        self.assertEqual(self.run_one("T3", t), "MISMATCH")
    def test_empty_file(self):
        self.assertEqual(self.run_one("T2", ""), "MISMATCH")
    def test_too_small(self):
        self.assertEqual(self.run_one("T2", E["T2"]["packet_line"] + "\n"), "MISMATCH")
    def test_small_but_complete_still_rejected(self):
        t = body("T1").replace("padding " * 80, "")
        self.assertLess(len(t), 500)
        self.assertEqual(self.run_one("T1", t), "MISMATCH")
    def test_unreadable(self):
        self.assertEqual(ri.check("T1", "/nonexistent/x", "0" * 64)[0], "MISMATCH")
    def test_unknown_transfer(self):
        self.assertEqual(ri.check("T9", "/x", "0" * 64)[0], "MISMATCH")
    def test_binary(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, E["T1"]["return_name"]); open(p, "wb").write(b"\xff\xfe" * 400)
        self.assertEqual(ri.check("T1", p, hashlib.sha256(open(p, "rb").read()).hexdigest())[0], "MISMATCH")
    def test_crlf_header_ok(self):
        t = body("T1").replace("\n", "\r\n", 1)
        self.assertEqual(self.run_one("T1", t), "MATCH")
    def test_registry_packet_hashes_wellformed(self):
        for t, e in E.items():
            self.assertRegex(e["packet_line"], r"^packet: \S+ sha256 [0-9a-f]{64}$")
            self.assertRegex(e["commit"], r"^[0-9a-f]{40}$")
if __name__ == "__main__": unittest.main()
