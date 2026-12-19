"""The fixture runtime keeps its own guards, independent of the checker (defence in depth).
Each test blinds the checker (returns no findings) and proves the runtime still refuses."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from goal_persistence import fixtures as fx, sim  # noqa: E402
from goal_persistence.canon import parse_ts  # noqa: E402
from goal_persistence.checker import check  # noqa: E402

T0 = parse_ts(fx.NOW)
BLIND = {"goals": [], "recovery": [], "suppressed": []}


def mk(st):
    p = os.path.join(tempfile.mkdtemp(prefix="gp-l-"), "s.json")
    sim.Store(p).put(st)
    return p


class RuntimeOwnGuards(unittest.TestCase):
    def run_blind(self, st):
        p = mk(st)
        with mock.patch.object(sim, "check", return_value=BLIND):
            sim.run_scheduled(sim.Store(p), T0, {})
        return sim.Store(p).get()

    def test_release_guard(self):
        st = fx.base_state(); st["goals"].append(fx.goal("G1"))
        st["actions"].append(fx.action("A1", "G1", release_required=True))
        self.assertEqual(self.run_blind(st)["effect_log"], [])

    def test_boundary_guard(self):
        st = fx.base_state(); st["goals"].append(fx.goal("G1"))
        st["actions"].append(fx.action("A1", "G1"))
        st["boundaries"].append({"id": "B", "goal": "G1", "affected_actions": ["A1"]})
        self.assertEqual(self.run_blind(st)["effect_log"], [])

    def test_entitlement_guard(self):
        st = fx.base_state(); st["goals"].append(fx.goal("G1", ctx="CTX-AV"))
        st["actions"].append(fx.action("A1", "G1", executor="codex-t1"))
        self.assertEqual(self.run_blind(st)["effect_log"], [])

    def test_prerequisite_order(self):
        st = fx.base_state(); st["goals"].append(fx.goal("G1"))
        st["actions"] += [fx.action("A1", "G1", due=fx.NOW[:-1].replace("06:00:00", "07:00:00") + "Z"),
                          fx.action("A2", "G1", prereqs=["A1"])]
        e = self.run_blind(st)
        self.assertEqual(e["effect_log"], [])

    def test_shared_effect_key_never_double_applies(self):
        st = fx.base_state(); st["goals"] += [fx.goal("G1"), fx.goal("G2", ctx="CTX-PW")]
        st["actions"] += [fx.action("A1", "G1", idempotency_key="K"), fx.action("A2", "G2", idempotency_key="K")]
        e = self.run_blind(st)
        keys = [x["key"] for x in e["effect_log"]]
        self.assertEqual(len(keys), len(set(keys)))

    def test_failed_prereq_is_violation(self):
        st = fx.base_state(); st["goals"].append(fx.goal("G1"))
        st["actions"] += [fx.action("A1", "G1", status="failed"), fx.action("A2", "G1", prereqs=["A1"])]
        self.assertEqual(check(st, fx.NOW)["goals"][0]["state"], "VIOLATION")


if __name__ == "__main__":
    unittest.main()
