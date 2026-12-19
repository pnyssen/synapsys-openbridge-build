import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acceptance_tests as A


def _mk(fn):
    def t(self):
        fn()
    return t


class Acceptance(unittest.TestCase):
    pass


for tid, name, fn in A.ALL:
    setattr(Acceptance, "test_%s_%s" % (tid, name.lower().replace(" ", "_")), _mk(fn))

if __name__ == "__main__":
    unittest.main()
