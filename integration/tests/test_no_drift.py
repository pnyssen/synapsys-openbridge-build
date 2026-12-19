"""Drift guards for the one intentional duplicate: wm-retrieval vendors closed-loop/closedloop.py so its seat bundle is
self-contained. The copy must stay byte-identical to the engine of record; any divergence fails here, not in production."""
import hashlib, os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
H = lambda *p: hashlib.sha256(open(os.path.join(ROOT, *p), "rb").read()).hexdigest()

class Drift(unittest.TestCase):
    def test_vendored_engine_identical(self):
        self.assertEqual(H("closed-loop", "closedloop.py"), H("wm-retrieval", "tests", "vendor", "closedloop.py"))
    def test_engine_pin(self):
        self.assertEqual(H("closed-loop", "closedloop.py"), "0bdc18474e9583c54de4b8ad9b8d2876198520e48d08b39fdf4538c40d1fb7e0")
if __name__ == "__main__":
    unittest.main()
