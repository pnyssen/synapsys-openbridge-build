import base64, hashlib, json, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import bridge  # noqa: E402  (also puts the four component dirs on sys.path)
import domain_router as dr
import steward_delegate as sd
import closedloop as cl
from goal_persistence import adapter
from goal_persistence.checker import check
from wm_retrieval.resolver import Resolver, TransportError
from wm_retrieval.closedloop_binding import ResolverSource

NOW = "2026-12-19T12:00:00Z"
TABLE = dr.load_table()
GRANT = sd.load_grant()
RAT = {"grant_id": GRANT["grant_id"], "grant_sha256": GRANT["_sha256"], "ratified_by": "Phil", "steward_message_id": "cmsg_test"}
ITEM = {"title": "D007 V20 native qualification", "slug": "D007_NATIVE", "domain": "D007", "use_handoff": True, "main_path": True,
        "since": "2026-12-17T08:30:00Z", "work_object": "WO-ODOO20-TRANSITION-001", "triggers": {"protected_effect": True, "release_claim": True}}
SRC = {"work_objects": [{"x_work_object_code": "WO-ODOO20-TRANSITION-001", "x_status": "active", "x_context_id": [0, "CTX-SS"],
                         "x_authority_state": "AUTH-PHIL-20261219", "x_expected_return_ref": "x"}],
       "contexts": {"CTX-SS": {"entitled_executors": ["claude-code"]}}, "funding": {"limit_usd": 5.0, "spent_usd": 0.0}}

def state_for(handoffs, present=None, consumed=None):
    src = dict(SRC, handoffs=handoffs, returns_present=present or {},
               queue_gate={"return_consumption": [{"expected_return": p, "sha256": s} for p, s in (consumed or {}).items()]})
    st, rep = adapter.build_state(src, NOW)
    return st, rep

def goal_findings(st):
    g = check(st, NOW)["goals"][0]
    return g, [f["code"] for f in g["findings"]]

def bound_return(hop, body=b"return body\n"):
    return ("packet: " + hop["expected_return"] + " sha256 " + hop["manifest_sha256"] + "\n").encode() + body

class RouterToGoalPersistence(unittest.TestCase):
    def setUp(self):
        self.plan = dr.plan(ITEM, TABLE)
        self.hand, self.undisp = bridge.handoffs_from_plan(self.plan, "2026-12-20T12:00:00Z")

    def test_only_published_handoff_hops_become_dependencies(self):
        self.assertTrue(self.hand, "published D007 handoff must produce a dependency")
        for h in self.hand:
            self.assertEqual(len(h["manifest_sha256"]), 64)
        stages = {u["stage"] for u in self.undisp}
        self.assertTrue({"S4_RELEASE", "S5_EXECUTE", "S6_ASSURE", "S7_CONSUME", "S8_ACCEPT"} <= stages)  # planned, not dispatched
        self.assertNotIn("S1_INTAKE", stages)  # satisfied by the published pointer: no second intake hop

    def test_dispatched_handoff_satisfies_invariant(self):
        st, _ = state_for(self.hand)
        g, codes = goal_findings(st)
        self.assertIn("EXTERNAL_DEPENDENCY", g["satisfied_by"])
        self.assertNotIn("UNVERIFIED_DEPENDENCY", codes)

    def test_planned_only_goal_is_a_violation_not_satisfied(self):
        st, _ = state_for([])  # nothing dispatched
        g, codes = goal_findings(st)
        self.assertNotIn("EXTERNAL_DEPENDENCY", g["satisfied_by"])
        self.assertIn("NO_NEXT_ACTION", codes)

    def test_bound_return_lands_then_consumes(self):
        hop = next(h for h in self.plan["hops"] if h.get("handoff_id"))
        body = bound_return(hop)
        read = lambda p: body if p == hop["expected_return"] else (_ for _ in ()).throw(dr.NotFound())
        present, held = bridge.returns_present(self.plan, read, {})
        self.assertEqual(present[hop["expected_return"]]["sha256"], hashlib.sha256(body).hexdigest())
        st, _ = state_for(self.hand, present)
        _, codes = goal_findings(st)
        self.assertIn("RETURN_LANDED_UNCONSUMED", codes)          # pathway: CONSUME_RETURN_EXACT_PATH
        st2, _ = state_for(self.hand, present, {hop["expected_return"]: present[hop["expected_return"]]["sha256"]})
        _, codes2 = goal_findings(st2)
        self.assertNotIn("RETURN_LANDED_UNCONSUMED", codes2)

    def test_unbound_or_foreign_return_never_presented_as_landed(self):
        hop = next(h for h in self.plan["hops"] if h.get("handoff_id"))
        for body in (b"no binding line at all\n",
                     ("packet: x sha256 " + "0" * 64 + "\nbody").encode()):
            present, held = bridge.returns_present(self.plan, lambda p, b=body: b, {})
            self.assertEqual(present, {})
            self.assertTrue(held and held[0]["status"] in ("UNBOUND", "BOUND_TO_OTHER"))

    def test_unreadable_is_unverified_not_absent(self):
        def boom(p): raise RuntimeError("connector 5xx")
        present, held = bridge.returns_present(self.plan, boom, {})
        self.assertEqual(present, {})
        self.assertTrue(all(h["status"] == "UNVERIFIED_NOT_RETRIEVED" for h in held))

class DelegateToEngine(unittest.TestCase):
    DATA = b"approved payload\n"
    def build(self, req, ratified=True):
        chain = []
        rec = sd.decide(req, GRANT, RAT if ratified else None, [], NOW, chain, {"decisions_today": 0})
        return chain, rec
    def engine(self):
        class C:
            t = 0
            def now(s): return s.t
            def sleep(s, n): s.t += n
        c = C(); j = cl.Journal(c)
        ref = cl.sha256(self.DATA)
        class Rd:
            def read_bytes(s, p): return {"content_base64": base64.b64encode(DelegateToEngine.DATA).decode(), "sha256": ref}
        res = Resolver({"sp_v2.read_bytes": Rd()}, "claude_code", sleep=lambda s: None)
        src = ResolverSource(res, cl.ConnectorError, cl.Boundary, {"source": "filing lane"}, {"p/x.txt": (len(self.DATA), ref)})
        class Ex:
            def __init__(s): s.state = cl.sha256(b"pre"); s.r = {}
            def observe(s, t): return s.state
            def apply(s, tx, t, r): s.state = r; s.r[tx] = {"tx": tx, "sha256": r}
            def return_for(s, tx): return s.r.get(tx)
            def rollback(s, t, pre): s.state = pre
        class Asr:
            def verdict(s, tx): return {"lane": "D009", "independent": True, "verdict": "PASS"}
        class Adv:
            def advance(s, wo, tx): pass
        e = cl.Engine(j, src, {"op": Ex()}, {"op": "D007 native runtime"}, Asr(), Adv(), c, registry={"D009": "id"})
        return e, j, ref
    BASE = {"domain": "D004", "summary": "approve in-CR reversible change", "decision_class": "DC4_CR_CHANGE", "reversible": True,
            "within_cr": "CHG-2026-815", "test_evidence": "tests 31/31", "touches": [], "recommend": "Approve"}
    def req(self, ref=None, **kw):
        return dict(self.BASE, target="loader", content_sha256=ref or cl.sha256(self.DATA), **kw)
    def dec(self, req, chain, rec, tx=None, grant=GRANT, rat=RAT):
        return bridge.engine_decision(rec, req, chain, grant, rat, tx)

    def test_in_grant_decision_drives_engine_to_accepted(self):
        e, j, ref = self.engine()
        req = self.req(ref)
        chain, rec = self.build(req)
        self.assertEqual(rec["outcome"], "DECIDED_ALLOW")
        tx = cl.Tx("T1", "WO-1", "loader", cl.sha256(b"pre"), ref, "p/x.txt", "op")
        kw = self.dec(req, chain, rec, tx)
        self.assertIsNotNone(kw)
        self.assertEqual(kw["scope"], {"target": "loader", "sha256": ref})
        e.record_decision(tx.id, **kw)
        self.assertEqual(e.run(tx), "ACCEPTED")
        d = j.of("T1", "DECISION")[0]
        self.assertTrue(d["actor"].startswith("AGENTIC_STEWARD:SDG-"))

    # ---- delegated-authority binding (defect closed): authorisation is bound to the exact transaction ----
    def test_defect_different_target_rejected(self):
        req = self.req(); chain, rec = self.build(req)
        other = dict(req, target="OTHER")  # substituted request: hash no longer the authorised one
        self.assertIsNone(self.dec(other, chain, rec))
        tx = cl.Tx("T", "WO", "OTHER", cl.sha256(b"pre"), req["content_sha256"], "p", "op")
        self.assertIsNone(self.dec(req, chain, rec, tx))  # right request, wrong Tx target

    def test_defect_different_content_digest_rejected(self):
        req = self.req(); chain, rec = self.build(req)
        self.assertIsNone(self.dec(dict(req, content_sha256="b" * 64), chain, rec))
        tx = cl.Tx("T", "WO", "loader", cl.sha256(b"pre"), "b" * 64, "p", "op")
        self.assertIsNone(self.dec(req, chain, rec, tx))  # right request, wrong Tx digest

    def test_defect_altered_original_request_rejected(self):
        req = self.req(); chain, rec = self.build(req)
        for k, v in (("summary", "different"), ("reversible", False), ("within_cr", "CHG-OTHER"), ("domain", "D007"), ("touches", ["credentials"])):
            self.assertIsNone(self.dec(dict(req, **{k: v}), chain, rec), k)

    def test_defect_correct_scope_accepted(self):
        req = self.req(); chain, rec = self.build(req)
        self.assertIsNotNone(self.dec(req, chain, rec))

    def test_scope_cannot_be_caller_supplied_and_missing_binding_fails_closed(self):
        req = self.req(); chain, rec = self.build(req)
        self.assertIsNone(self.dec({k: v for k, v in req.items() if k != "target"}, chain, rec))
        self.assertIsNone(self.dec(dict(req, content_sha256="short"), chain, rec))
        self.assertIsNone(self.dec(None, chain, rec))
        with self.assertRaises(TypeError):
            bridge.engine_decision(rec, {"target": "t", "sha256": "0" * 64}, chain)  # old 3-argument shape is gone

    def test_authorised_request_without_binding_fields_fails_closed(self):
        # the request WAS authorised (hash matches) but names no target/digest: nothing to bind to, so nothing is accepted
        for bad in ({k: v for k, v in self.req().items() if k != "target"}, self.req(content_sha256="short") if False else dict(self.req(), content_sha256="xyz"),
                    dict(self.req(), target=""), dict(self.req(), content_sha256="A" * 64)):
            chain, rec = self.build(bad)
            self.assertEqual(rec["outcome"], "DECIDED_ALLOW")
            self.assertIsNone(self.dec(bad, chain, rec))

    def test_record_domain_must_match_request_domain(self):
        req = self.req(); chain, rec = self.build(req)
        r2 = sd.append(chain, dict({k: v for k, v in rec.items() if k not in ("prev_sha256", "record_sha256")}, domain="D007"))
        self.assertIsNone(self.dec(req, chain, r2))

    def test_grant_and_ratified_sha_must_match_record(self):
        req = self.req(); chain, rec = self.build(req)
        self.assertIsNone(self.dec(req, chain, rec, grant=dict(GRANT, _sha256="0" * 64)))
        self.assertIsNone(self.dec(req, chain, rec, grant=dict(GRANT, grant_id="SDG-OTHER")))
        self.assertIsNone(self.dec(req, chain, rec, rat=dict(RAT, grant_sha256="0" * 64)))
        self.assertIsNone(self.dec(req, chain, rec, rat=dict(RAT, grant_id="SDG-OTHER")))
        self.assertIsNone(self.dec(req, chain, rec, rat=dict(RAT, ratified_by="AI")))
        self.assertIsNone(self.dec(req, chain, rec, rat=dict(RAT, steward_message_id="")))
        self.assertIsNone(self.dec(req, chain, rec, rat=None))

    def test_protected_effect_never_becomes_a_decision(self):
        e, j, ref = self.engine()
        req = self.req(ref, protected_effect=True)
        chain, rec = self.build(req)
        self.assertEqual(rec["outcome"], "ROUTE_D007")
        self.assertIsNone(self.dec(req, chain, rec))
        tx = cl.Tx("T2", "WO-1", "loader", cl.sha256(b"pre"), ref, "p/x.txt", "op")
        with self.assertRaises(cl.Boundary) as b:
            e.run(tx)
        self.assertEqual(b.exception.operation, "approval")

    def test_unratified_recommendation_is_not_a_decision(self):
        req = self.req(); chain, rec = self.build(req, ratified=False)
        self.assertEqual(rec["outcome"], "RECOMMEND_ONLY")
        self.assertIsNone(self.dec(req, chain, rec, rat=None))

    def test_record_not_in_chain_refused(self):
        req = self.req(); chain, rec = self.build(req)
        forged = dict(rec, summary="forged")  # same shape, not an entry of the verified chain
        self.assertIsNone(self.dec(req, chain, forged))

    def test_decide_outcome_without_decide_mode_refused(self):
        req = self.req(); chain, rec = self.build(req)
        r2 = sd.append(chain, dict({k: v for k, v in rec.items() if k not in ("prev_sha256", "record_sha256")}, mode="RECOMMEND_ONLY"))
        self.assertEqual(r2["outcome"], "DECIDED_ALLOW")
        self.assertIsNone(self.dec(req, chain, r2))

    def test_tampered_chain_refused(self):
        req = self.req(); chain, rec = self.build(req)
        chain[0]["reason"] = "tampered"
        self.assertIsNone(self.dec(req, chain, rec))

    def test_steward_only_tag_escalates(self):
        req = self.req(touches=["credentials"]); chain, rec = self.build(req)
        self.assertEqual(rec["outcome"], "ESCALATE_STEWARD")
        self.assertIsNone(self.dec(req, chain, rec))

if __name__ == "__main__":
    unittest.main()
