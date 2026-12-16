import json
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.join(os.path.dirname(__file__), "..", "interop")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_python_signed_markers_verify_identically_in_node():
    subprocess.run([sys.executable, os.path.join(HERE, "make_vectors.py")], check=True)   # fresh keys each run
    r = subprocess.run(["node", os.path.join(HERE, "verify_marker.cjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ALL 11 PASSED" in r.stdout
