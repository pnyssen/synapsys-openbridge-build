"""Run all suites. Usage: python3 -I run_tests.py   (works from any copy of the package)"""
import os
import sys
import unittest

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
tests = os.path.join(here, "tests")
sys.path.insert(0, tests)
suite = unittest.defaultTestLoader.discover(tests, pattern="test_*.py", top_level_dir=tests)
res = unittest.TextTestRunner(verbosity=1 if "-v" not in sys.argv else 2).run(suite)
sys.exit(0 if res.wasSuccessful() else 1)
