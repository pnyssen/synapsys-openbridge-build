import copy
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from goal_persistence import fixtures as fx  # noqa: E402
from goal_persistence.canon import fmt_ts, parse_ts, sha256_obj  # noqa: E402
from goal_persistence.checker import check, dumps_candidate  # noqa: E402
from goal_persistence.gate import operational_status, TEN  # noqa: E402
from goal_persistence.handoff import emit_candidate, worker_intake  # noqa: E402

T0 = parse_ts(fx.NOW)


def one(st):
    return check(st, fx.NOW)["goals"][0]


def codes(st):
    return [f["code"] for f in one(st)["findings"]]


def base_goal_state(**ga):
    st = fx.base_state()
    st["goals"].append(fx.goal("G1", **ga))
    return st


class Classification(unittest.TestCase):
    def test_executing(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1", status="running", lease_heartbeat_at=fmt_ts(T0 - 60)))
        self.assertEqual(one(st)["state"], "EXECUTING")

    def test_stalled_running_is_violation_with_resume(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1", status="running", lease_heartbeat_at=fmt_ts(T0 - 5000)))
        g = one(st)
        self.assertEqual(g["state"], "VIOLATION")
        self.assertIn("STALLED_EXECUTION", codes(st))
        self.assertEqual(check(st, fx.NOW)["recovery"][0]["pathway"], "RESUME_FROM_CHECKPOINT")

    def test_scheduled(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1"))
        self.assertEqual(one(st)["state"], "SCHEDULED")

    def test_scheduled_untriggered_or_disabled(self):
        for tr in (None, {"id": "t", "enabled": False, "verified": True}, {"id": "t", "enabled": True, "verified": False}):
            st = base_goal_state()
            a = fx.action("A1", "G1")
            if tr is None:
                a.pop("trigger")
            else:
                a["trigger"] = tr
            st["actions"].append(a)
            self.assertEqual(one(st)["state"], "VIOLATION")
            self.assertIn("UNBOUND_SCHEDULE", codes(st))

    def test_scheduled_overdue(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1", due=fmt_ts(T0 - 10000)))
        self.assertIn("MISSED_SCHEDULE", codes(st))
        self.assertEqual(one(st)["state"], "VIOLATION")

    def test_external_dependency_verified(self):
        st = base_goal_state()
        st["dependencies"].append({"id": "D1", "goal": "G1", "owner": "d009", "expected_path": "RETURNS/x.md",
                                   "status": "open", "dispatch_receipt": {"path": "h/m.json", "sha256": "a" * 64},
                                   "due_at": fmt_ts(T0 + 600)})
        self.assertEqual(one(st)["state"], "EXTERNAL_DEPENDENCY")

    def test_dependency_unverified_claim_is_violation(self):
        for rc in (None, {"path": "h/m.json"}, {"path": "h/m.json", "sha256": "short"}):
            st = base_goal_state()
            d = {"id": "D1", "goal": "G1", "owner": "d009", "expected_path": "RETURNS/x.md", "status": "open",
                 "due_at": fmt_ts(T0 + 600)}
            if rc:
                d["dispatch_receipt"] = rc
            st["dependencies"].append(d)
            self.assertEqual(one(st)["state"], "VIOLATION")
            self.assertIn("UNVERIFIED_DEPENDENCY", codes(st))

    def test_orphan_goal(self):
        st = base_goal_state()
        self.assertEqual(one(st)["state"], "VIOLATION")
        self.assertIn("NO_NEXT_ACTION", codes(st))
        self.assertEqual(check(st, fx.NOW)["recovery"][0]["pathway"], "RECONSIDER_GOAL")

    def test_all_done_goal_without_completion_is_orphan(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1", status="done"))
        self.assertIn("NO_NEXT_ACTION", codes(st))

    def test_boundary_satisfies_only_when_attributable(self):
        b = {"id": "B", "goal": "G1", "effect": "e", "owner": "D007", "intervention": "i", "expected_result": "r",
             "restart_condition": "c", "authority_ref": "AUTH", "affected_actions": ["A1"]}
        for missing in ("effect", "owner", "intervention", "expected_result", "restart_condition",
                                    "authority_ref", "affected_actions"):
            st = base_goal_state()
            st["actions"].append(fx.action("A1", "G1", release_required=True))
            bb = copy.deepcopy(b)
            bb[missing] = [] if missing == "affected_actions" else ""
            st["boundaries"].append(bb)
            self.assertEqual(one(st)["state"], "VIOLATION", missing)
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1", release_required=True))
        st["boundaries"].append(b)
        self.assertEqual(one(st)["state"], "AUTHORITY_BOUNDARY")

    def test_boundary_naming_nonexistent_work_is_not_a_satisfier(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1", status="done"))
        st["boundaries"].append({"id": "B", "goal": "G1", "effect": "e", "owner": "o", "intervention": "i",
                                 "expected_result": "r", "restart_condition": "c", "authority_ref": "AUTH",
                                 "affected_actions": ["A404"]})
        self.assertEqual(one(st)["state"], "VIOLATION")
        self.assertIn("UNATTRIBUTABLE_BOUNDARY", codes(st))

    def test_inactive_goal_not_checked(self):
        st = base_goal_state(status="paused")
        self.assertEqual(one(st)["state"], "NOT_ACTIVE")
        self.assertTrue(check(st, fx.NOW)["summary"]["invariant_holds"])

    def test_unentitled_executor_not_a_satisfier(self):
        st = base_goal_state(ctx="CTX-AV")
        st["actions"].append(fx.action("A1", "G1", executor="codex-t1"))
        self.assertEqual(one(st)["state"], "VIOLATION")
        self.assertIn("CONTEXT_RIGHTS_VIOLATION", codes(st))

    def test_prereq_chain_waits_without_violation(self):
        st = base_goal_state()
        st["actions"] += [fx.action("A1", "G1"), fx.action("A2", "G1", prereqs=["A1"])]
        self.assertEqual(one(st)["state"], "SCHEDULED")

    def test_stale_state_flagged_unverified(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1"))
        c = check(st, fmt_ts(T0 + 99999))
        self.assertIn("STATE_STALE_UNVERIFIED", [f["code"] for f in c["goals"][0]["findings"]])

    def test_summary_counts(self):
        st = base_goal_state()
        st["goals"].append(fx.goal("G2"))
        st["actions"].append(fx.action("A1", "G1"))
        s = check(st, fx.NOW)["summary"]
        self.assertEqual((s["active_incomplete"], s["violations"], s["invariant_holds"]), (2, 1, False))


class Idempotency(unittest.TestCase):
    def test_deterministic_bytes(self):
        st = base_goal_state()
        a, b = dumps_candidate(check(st, fx.NOW)), dumps_candidate(check(copy.deepcopy(st), fx.NOW))
        self.assertEqual(a, b)

    def test_ledger_suppresses_reissue(self):
        st = base_goal_state()
        c = check(st, fx.NOW)
        key = c["recovery"][0]["idempotency_key"]
        st["recovery_ledger"].append({"key": key, "issued_at": fx.NOW, "pathway": "RECONSIDER_GOAL"})
        c2 = check(st, fx.NOW)
        self.assertEqual(c2["recovery"], [])
        self.assertEqual(c2["suppressed"][0]["idempotency_key"], key)

    def test_state_change_gives_new_key(self):
        st = base_goal_state()
        k1 = check(st, fx.NOW)["recovery"][0]["idempotency_key"]
        st["actions"].append(fx.action("A0", "G1", status="done"))
        k2 = check(st, fx.NOW)["recovery"][0]["idempotency_key"]
        self.assertNotEqual(k1, k2)

    def test_checker_does_not_mutate_input(self):
        st = base_goal_state()
        before = sha256_obj(st)
        check(st, fx.NOW)
        self.assertEqual(before, sha256_obj(st))

    def test_protected_recovery_marked_and_never_self_granted(self):
        st = base_goal_state()
        st["actions"].append(fx.action("A1", "G1", release_required=True))
        r = check(st, fx.NOW)["recovery"][0]
        self.assertTrue(r["protected_effect"])
        self.assertEqual(r["pathway"], "REQUEST_D007_RELEASE")


class WorkerHandoff(unittest.TestCase):
    def setUp(self):
        self.st = base_goal_state()
        self.st["actions"].append(fx.action("A1", "G1"))
        self.d = tempfile.mkdtemp(prefix="gp-out-")

    def test_emit_create_only_and_content_addressed(self):
        p, sha, created = emit_candidate(self.st, self.d, fx.NOW)
        p2, sha2, created2 = emit_candidate(self.st, self.d, fx.NOW)
        self.assertEqual((p, sha, True, False), (p2, sha2, created, created2))
        with open(p, "ab") as fh:
            fh.write(b" ")
        with self.assertRaises(FileExistsError):
            emit_candidate(self.st, self.d, fx.NOW)

    def test_intake_paths(self):
        p, sha, _ = emit_candidate(self.st, self.d, fx.NOW)
        self.assertEqual(worker_intake(p, sha, fx.NOW, held_state=self.st)["decision"], "CONSIDER")
        self.assertEqual(worker_intake(p, "0" * 64, fx.NOW)["reason"], "SHA_MISMATCH")
        self.assertEqual(worker_intake(p, sha, fmt_ts(T0 + 99999))["reason"], "EXPIRED")
        changed = copy.deepcopy(self.st)
        changed["actions"][0]["status"] = "done"
        self.assertEqual(worker_intake(p, sha, fx.NOW, held_state=changed)["reason"], "INPUT_STATE_CHANGED")
        self.assertEqual(worker_intake(p, sha, fx.NOW, consumed_candidates={sha})["reason"], "ALREADY_CONSUMED")
        self.assertEqual(worker_intake(os.path.join(self.d, "nope.json"), sha, fx.NOW)["reason"][:10], "UNREADABLE")

    def test_authority_claim_rejected(self):
        p, sha, _ = emit_candidate(self.st, self.d, fx.NOW)
        c = json.load(open(p))
        c["authority"] = "AUTHORISED"
        raw = (json.dumps(c, sort_keys=True) + "\n").encode()
        q = os.path.join(self.d, "forged.json")
        open(q, "wb").write(raw)
        import hashlib
        self.assertEqual(worker_intake(q, hashlib.sha256(raw).hexdigest(), fx.NOW)["reason"], "AUTHORITY_CLAIM")

    def test_candidate_declares_no_writes(self):
        p, _, _ = emit_candidate(self.st, self.d, fx.NOW)
        c = json.load(open(p))
        self.assertTrue(c["writes"].startswith("none"))


class OperationalGate(unittest.TestCase):
    def offline_all(self):
        return {t: {"offline_fixture": "PASS", "native_observed": {"status": "NOT_RUN"}} for t in TEN}

    def test_offline_never_operational(self):
        r = operational_status(self.offline_all(), "REL-1", "RET-1")
        self.assertFalse(r["operational"])
        self.assertEqual(len(r["offline_only"]), 10)

    def test_native_needs_receipt_fields_and_release_and_d009(self):
        res = {t: {"offline_fixture": "PASS", "native_observed": {"status": "PASS", "runtime_version": "v",
               "execution_id": "e", "readback_sha256": "h", "state_identity": "s"}} for t in TEN}
        self.assertTrue(operational_status(res, "REL", "RET")["operational"])
        self.assertFalse(operational_status(res, None, "RET")["operational"])
        self.assertFalse(operational_status(res, "REL", None)["operational"])
        res["AT05"]["native_observed"].pop("execution_id")
        self.assertFalse(operational_status(res, "REL", "RET")["operational"])
        res["AT05"]["native_observed"]["execution_id"] = "e"
        del res["AT09"]
        self.assertFalse(operational_status(res, "REL", "RET")["operational"])


if __name__ == "__main__":
    unittest.main()
