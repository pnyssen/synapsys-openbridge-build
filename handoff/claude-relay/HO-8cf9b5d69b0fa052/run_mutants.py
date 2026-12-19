"""Mutation check on disposable copies (never the sources). Each mutant must make at least one test fail."""
import os, shutil, subprocess, sys, tempfile, json
HERE = os.path.dirname(os.path.abspath(__file__))
M = [("no write-time verification (readback + folder verify)", "handoff_relay.py", ["    if back is None or back != b: raise SinkError", "    if not ok: raise SinkError(\"verify failed: \""], ["    if False: raise SinkError", "    if False: raise SinkError(\"verify failed: \""]),
     ("overwrite on conflict", "handoff_relay.py", "            raise Conflict(f\"{rel} exists with different bytes\")", "            pass"),
     ("no idempotent pointer", "handoff_relay.py", "if any(p[\"handoff_id\"] == hid for _, p in chain): return", "if False: return"),
     ("chain break ignored", "handoff_relay.py", "if p.get(\"prev_pointer_sha256\") != prev: probs.append(f\"pointer {seq} chain break\"); break", "pass"),
     ("secret check off", "handoff_relay.py", "        if m: raise SecretRefused", "        if False: raise SecretRefused"),
     ("failure weight not halved", "handoff_relay.py", "self.w[n] = round(self.weight(n) * 0.5, 6)", "self.w[n] = self.weight(n)"),
     ("resolver trusts lowest/first", "handoff_relay.py", "if top and (best is None or top[0] > best[0])", "if top and best is None"),
     ("unbound return accepted", "return_landing.py", "if bp is None: return dict(base, status=\"UNBOUND\"", "if False: return dict(base, status=\"UNBOUND\""),
     ("wrong packet hash accepted", "return_landing.py", "if bp[1] != handoff[\"manifest_sha256\"]:", "if False:"),
     ("duplicate consumed twice", "return_landing.py", "if key in consumed: return", "if False: return"),
     ("retrieval error read as pending", "return_landing.py", "        except Exception as e: errs.append", "        except Exception as e: continue; errs.append")]
res = []
for name, f, a, b in M:
    d = tempfile.mkdtemp(); shutil.copytree(HERE, d + "/c", ignore=shutil.ignore_patterns("__pycache__"))
    p = f"{d}/c/{f}"; s = open(p).read()
    for x, y in zip(a if isinstance(a, list) else [a], b if isinstance(b, list) else [b]): assert x in s, name; s = s.replace(x, y, 1)
    open(p, "w").write(s)
    r = subprocess.run([sys.executable, "-I", f"{d}/c/tests/test_relay.py"], capture_output=True, text=True, timeout=120)
    res.append({"mutant": name, "killed": r.returncode != 0}); shutil.rmtree(d, ignore_errors=True)
print(json.dumps(res, indent=1)); k = sum(x["killed"] for x in res); print(f"MUTANTS_KILLED {k}/{len(res)}"); sys.exit(0 if k == len(res) else 1)
