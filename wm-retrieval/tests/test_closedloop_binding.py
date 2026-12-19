import hashlib, os, pathlib, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, os.path.join(HERE, "vendor"))
import closedloop as cl
from wm_retrieval.resolver import Resolver, TransportError
from wm_retrieval.closedloop_binding import ResolverSource, journal_events
from test_wm_retrieval import Fake, resp, DATA
PIN = "0bdc18474e9583c54de4b8ad9b8d2876198520e48d08b39fdf4538c40d1fb7e0"

class Clock:
    def __init__(s): s.t = 0
    def now(s): return s.t
    def sleep(s, n): s.t += n
class Exec:
    def __init__(s): s.state = cl.sha256(b"pre"); s.rets = {}
    def observe(s, t): return s.state
    def apply(s, tx, t, ref): s.state = ref; s.rets[tx] = {"tx": tx, "sha256": ref}
    def return_for(s, tx): return s.rets.get(tx)
    def rollback(s, t, pre): s.state = pre
class Assure:
    def verdict(s, tx): return {"lane": "D009", "independent": True, "verdict": "PASS"}
class Adv:
    def advance(s, wo, tx): pass

def engine(sp_fake, clock=None):
    clock = clock or Clock(); j = cl.Journal(clock)
    res = Resolver({"sp_v2.read_bytes": sp_fake}, "claude_code", sleep=lambda s: None)
    ref = cl.sha256(DATA)
    src = ResolverSource(res, cl.ConnectorError, cl.Boundary, {"source": "filing lane"}, {"p/x.txt": (len(DATA), ref)})
    e = cl.Engine(j, src, {"op": Exec()}, {"op": "D007 native runtime"}, Assure(), Adv(), clock, registry={"D009": "id"})
    t = cl.Tx("T1", "WO-1", "loader", cl.sha256(b"pre"), ref, "p/x.txt", "op")
    e.record_decision(t.id, "Phil", "approve", "chat:1", {"target": "loader", "sha256": ref})
    return e, j, t

class Binding(unittest.TestCase):
    def test_pinned_engine_unchanged(self):
        self.assertEqual(hashlib.sha256(pathlib.Path(HERE, "vendor", "closedloop.py").read_bytes()).hexdigest(), PIN)
    def test_transient_recovered_inside_resolver_engine_sees_no_retry(self):
        e, j, t = engine(Fake([TransportError("session terminated"), resp()]))
        e.run(t)
        self.assertTrue(j.has("T1", "SOURCE_VERIFIED")); self.assertFalse(j.has("T1", "CONNECTOR_RETRY"))
    def test_unrecoverable_transient_becomes_engine_connector_retry_then_boundary(self):
        e, j, t = engine(Fake([TransportError("session terminated")] * 500))
        with self.assertRaises(cl.Boundary): e.run(t)
        self.assertTrue(j.has("T1", "CONNECTOR_RETRY"))
        evs = journal_events(j, "T1"); self.assertTrue(any(x["failure_mechanism"].startswith("BOUNDARY") for x in evs))
    def test_confirmed_absence_is_boundary_owned_by_filing_lane(self):
        e, j, t = engine(Fake([TransportError("404 not found")] * 20, listing=[{"name": "other"}]))
        with self.assertRaises(cl.Boundary) as c: e.run(t)
        self.assertIn("filing lane", str(c.exception)); self.assertFalse(j.has("T1", "CONNECTOR_RETRY"))
    def test_wrong_bytes_never_reach_source_verified(self):
        e, j, t = engine(Fake([resp(b"tampered")] * 20))
        with self.assertRaises(cl.Boundary) as c: e.run(t)
        self.assertFalse(j.has("T1", "SOURCE_VERIFIED")); self.assertFalse(j.has("T1", "CONNECTOR_RETRY"))
        self.assertIn("refile", str(c.exception))
    def test_journal_retry_maps_to_event(self):
        c = Clock(); j = cl.Journal(c); j.append("T9", "CONNECTOR_RETRY", label="retrieval", attempt=1, error="session terminated")
        ev = journal_events(j, "T9")[0]; self.assertEqual(ev["failure_class"], "SESSION_TERMINATED"); self.assertEqual(ev["actual_result"], "RECOVERED")
if __name__ == "__main__": unittest.main()
