"""Dogfood: publish this package as a handoff to a real tree. usage: publish_self.py ROOT"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import handoff_relay as H
here = os.path.dirname(os.path.abspath(__file__)); files = {}
for f in ["handoff_relay.py", "return_landing.py", "sink_adapters.py", "run_mutants.py", "hop_count.py", "inventory.json", "README.md", "tests/test_relay.py",
          "evidence/tests_20261219.txt", "evidence/mutants_20261219.txt", "evidence/hop_count_20261219.txt", "evidence/tests_nonroot_20261219.txt"]:
    files[f.replace("/", "__")] = open(os.path.join(here, f), "rb").read()
brief = "Handoff relay candidate package. Verify with SHA256SUMS; run tests/test_relay.py (tests__test_relay.py flattened name) with python3 -I.\nNon-authorising; D007 releases; nothing installed.\n"
root = sys.argv[1]; gh = H.DirSink("github", root); ob = H.DirSink("outbox", "/tmp/relay_outbox")
r = H.publish("claude-relay", files, brief, "05_AI_RETURNS_HASHED/RETURN_D007_RELAY_RELEASE_REVIEW_20261219_v1.md", [gh], H.RouteStats(), ob)
print(json.dumps(r, indent=1)); print(json.dumps(H.resolve_latest("claude-relay", [gh]), indent=1))
