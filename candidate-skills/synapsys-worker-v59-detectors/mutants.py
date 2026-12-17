"""Mutation check: each textual mutation of the detector must make the suite fail."""
import subprocess, sys, pathlib, shutil, tempfile
H = pathlib.Path(__file__).resolve().parent
M = [("age >= max_days" if False else "if age is None or age >= max_days", "if age is None or age > max_days"),
     ("> cap else", ">= cap else"),
     ("elif _ts(r[\"return_ref_observed_at\"]) > _ts(w[\"consumed_at\"])", "elif _ts(r[\"return_ref_observed_at\"]) < _ts(w[\"consumed_at\"])"),
     ("elif not r.get(\"return_ref\"):", "elif False:"),
     ("if r is None:", "if False:"),
     ("int(m.group(1)) != state[\"rev\"]", "int(m.group(1)) > state[\"rev\"]"),
     ("capsule.get(\"rev\") != state[\"rev\"]", "False"),
     ("!= state.get(\"sha256\")", "== state.get(\"sha256\")"),
     ("not next_state_exists", "next_state_exists"),
     ("bool(_V.fullmatch(lines[-1].strip()))", "True"),
     ("c[\"verdict_last\"] != \"PASS\" or", "False and"),
     ("if not w.get(\"consumed\"):", "if False:"),
     ("if rec and c[\"verdict_last\"] is None:", "if False:"),
     ("if rec and c[\"verdict_last\"] != rec:", "if False:")]
killed = 0
for a, b in M:
    src = (H / "worker_v59_detectors.py").read_text()
    assert src.count(a) == 1, a
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t); shutil.copytree(H / "tests", t / "tests"); (t / "worker_v59_detectors.py").write_text(src.replace(a, b))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", str(t / "tests")], capture_output=True, cwd=t)
        ok = r.returncode != 0; killed += ok; print("KILLED" if ok else "SURVIVED", a[:60])
print(f"{killed}/{len(M)} mutants killed"); sys.exit(0 if killed == len(M) else 1)
