"""Generate Python->Node interop vectors from the real engine/acceptor (so Node verifies what Python signs)."""
import copy
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nce_acceptor import IndependentAcceptor
from nce_adapters import FakeAdapter
from nce_clock import FakeClock
from nce_crypto import Signer, Verifier, canonical_json, sha256_hex
from nce_engine import Engine
from nce_selector import Resource
from nce_store import Store

F = frozenset
clock = FakeClock(); st = Store(os.path.join(tempfile.mkdtemp(), "v.db"))
res = [Resource("r1", "nyssen", "act-r1", F({"build"}), F({"CTX-A"}), F({"run"}), "cfg", (1, 1, 1))]
sig = Signer("d009"); ver = Verifier(); ver.trust(sig.key_id, "D009_ACCEPTOR", sig.public_raw)
eng = Engine(st, clock, lambda: res, {"r1": FakeAdapter("r1", produce=lambda r: "café POSITIVE".encode())}, acceptor_verifier=ver)
eng.register_criteria("c1", {"expect": "POSITIVE"}); clock.advance(1)
jid, _ = eng.submit(context_id="CTX-A", goal_id="g", step_id="s", capability="build", state_revision="r", config_digest="cfg", criteria_id="c1")
eng.run_one("worker-1")
good = IndependentAcceptor("d009-acceptor", sig, st).review(jid, lambda raw, p: "ACCEPT")
row = st.one("SELECT * FROM jobs WHERE job_id=?", (jid,))
job = dict(job_id=jid, actor_id=row["actor_id"], claimed_by=row["claimed_by"], builder_ids=["builder"], receipt_sha=row["receipt_sha"], return_utf8=bytes(row["return_bytes"]).decode())
trust = {sig.key_id: {"role": "D009_ACCEPTOR", "pub": sig.public_raw.hex()}}


def mut(name, expect, fn, resign=True):
    m = copy.deepcopy(good); j = copy.deepcopy(job); fn(m, j)
    if resign:
        m["sig"] = sig.sign(m["body"])
    return dict(name=name, expect=expect, marker=m, job=j)


rogue = Signer("rogue")
cases = [
    mut("valid independent marker (non-ASCII return)", "OK", lambda m, j: None, False),
    mut("altered body, old signature", "BAD_SIGNATURE_OR_UNTRUSTED_ACCEPTOR", lambda m, j: m["body"].update(scope="widened"), False),
    mut("untrusted key", "BAD_SIGNATURE_OR_UNTRUSTED_ACCEPTOR", lambda m, j: (m.update(key_id=rogue.key_id), m["body"].update()), True),
    mut("acceptor is the producer actor", "INDEPENDENCE_VIOLATION", lambda m, j: m["body"].update(acceptor_id=j["actor_id"])),
    mut("acceptor is the builder", "INDEPENDENCE_VIOLATION", lambda m, j: m["body"].update(acceptor_id="builder")),
    mut("wrong receipt digest (wrong job)", "RECEIPT_DIGEST_MISMATCH", lambda m, j: m["body"].update(receipt_sha256="0" * 64)),
    mut("wrapper digest instead of raw", "RETURN_DIGEST_MISMATCH", lambda m, j: m["body"].update(return_raw_sha256=sha256_hex(canonical_json({"body": j["return_utf8"]})))),
    mut("non-ACCEPT verdict", "VERDICT_ABSTAIN", lambda m, j: m["body"].update(verdict="ABSTAIN")),
]
cases[2]["marker"]["sig"] = rogue.sign(cases[2]["marker"]["body"])
canon = [dict(name=n, value=v, expect=canonical_json(v).decode()) for n, v in
         (("sorted keys", {"b": 1, "a": [2, {"z": 1, "y": None}]}), ("non-ascii", {"k": "café ☃"}), ("bool/null", {"t": True, "n": None}))]
json.dump(dict(trust=trust, cases=cases, canon=canon), open(os.path.join(os.path.dirname(__file__), "vectors.json"), "w"), indent=1, sort_keys=True)
print("vectors:", len(cases), "cases,", len(canon), "canon")
