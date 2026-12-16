"""Offline load measurement at 1/3/10 distinct requests (no provider calls, no spend)."""
import statistics
import tempfile
import threading
import time
import os

from nce_adapters import FakeAdapter
from nce_clock import SystemClock
from nce_crypto import Signer, Verifier
from nce_engine import Engine
from nce_acceptor import IndependentAcceptor
from nce_selector import Resource

CFG = "cfg-digest-v1"


def make_resources(n_slots_each=1, latency_cost=0):
    f = frozenset
    return [
        Resource("nyssen-1", "nyssen", "act-n1", f({"build"}), f({"CTX-A"}), f({"run"}), CFG, (0.9, 0.5, 0.6), latency_cost, 1.0, True, n_slots_each),
        Resource("synapsys-1", "synapsys", "act-s1", f({"build"}), f({"CTX-A"}), f({"run"}), CFG, (0.5, 0.9, 0.6), latency_cost, 1.0, True, n_slots_each),
        Resource("odoo-1", "odoo", "act-o1", f({"build"}), f({"CTX-A"}), f({"run"}), CFG, (0.4, 0.8, 0.4), latency_cost, 1.0, True, n_slots_each),
    ]


def run_load(n_requests, workers, slots_each=1, latency=0.02, max_queue=1000):
    d = tempfile.mkdtemp(prefix="nce_load_")
    from nce_store import Store
    st = Store(os.path.join(d, "l.db"))
    res = make_resources(slots_each)
    adapters = {r.resource_id: FakeAdapter(r.resource_id, latency=latency) for r in res}
    acc_signer = Signer("acc")
    ver = Verifier(); ver.trust(acc_signer.key_id, "INDEPENDENT_ACCEPTOR", acc_signer.public_raw)
    eng = Engine(st, SystemClock(), lambda: res, adapters, acceptor_verifier=ver, cfg=dict(max_queue=max_queue))
    crit = eng.register_criteria("c1", {"expect": "POSITIVE"})
    acc = IndependentAcceptor("independent-acceptor", acc_signer, st)
    t0 = time.perf_counter()
    for i in range(n_requests):
        eng.submit(context_id="CTX-A", goal_id=f"g{i}", step_id="s", capability="build", state_revision="r", config_digest=CFG, criteria_id="c1")
    stop = threading.Event()
    errs = []

    def worker(w):
        try:
            while not stop.is_set():
                out = eng.run_one(f"w{w}")
                if out.status == "IDLE":
                    return
                if out.status == "BUSY":
                    time.sleep(0.002)
        except Exception as e:  # pragma: no cover
            errs.append(repr(e))
    ts = [threading.Thread(target=worker, args=(w,)) for w in range(workers)]
    [t.start() for t in ts]; [t.join() for t in ts]
    for j in st.read("SELECT job_id FROM jobs WHERE state='AWAITING_ACCEPTANCE'"):
        m = acc.review(j["job_id"], lambda raw, p: "ACCEPT" if b"POSITIVE" in raw else "REJECT")
        eng.consume_acceptance(m)
    wall = time.perf_counter() - t0
    jobs = st.read("SELECT * FROM jobs")
    lat = sorted(j["accepted_at"] - j["created_at"] for j in jobs if j["accepted_at"])
    dup = sum(1 for a in adapters.values() for v in a.effects.values() if v > 1)
    total_eff = sum(sum(a.effects.values()) for a in adapters.values())
    p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else None
    return dict(requests=n_requests, workers=workers, slots_per_resource=slots_each, wall_s=round(wall, 4),
                throughput_per_s=round(n_requests / wall, 2), accepted=len(lat), effects=total_eff, duplicate_effects=dup,
                p50_s=round(statistics.median(lat), 4) if lat else None, p95_s=round(p95, 4) if p95 is not None else None,
                max_in_flight={k: a.max_in_flight for k, a in adapters.items()}, errors=errs,
                ledger_chain_ok=st.verify_chain()[0])
