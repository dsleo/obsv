import json
import random
import unittest

from scripts.trajectories.effect_table import (
    ROLES, TABLE, apply_effects, build_table, role_delta, unknown_events)


def observation(actor, event_type="endorsement", intensity="ordinary"):
    return {"type": event_type, "intensity": intensity, "sources": ["run"],
            "roles": {"actor": actor, "target": 0.0, "rivals": -actor, "abstention": 0.0}}


def event(event_type="endorsement", intensity="ordinary", actors=("a",), targets=()):
    return {"type": event_type, "intensity": intensity, "actors": list(actors), "targets": list(targets)}


SHARES = {"a": 0.2, "b": 0.4, "gone": 0.0, "abstention": 0.3, "other": 0.1}


class EffectTableTest(unittest.TestCase):
    def setUp(self):
        self.table = build_table([observation(0.01)] * 20, [])

    def assert_simplex(self, shares):
        self.assertAlmostEqual(sum(shares.values()), 1.0)
        self.assertTrue(all(v >= 0 for v in shares.values()))

    def test_roles_sum_the_delta(self):
        roles = role_delta({"a": 0.1, "b": -0.04, "c": -0.03, "abstention": -0.03}, ["a"], ["b"])
        self.assertEqual(roles, {"actor": 0.1, "target": -0.04, "rivals": -0.03, "abstention": -0.03})

    def test_sparse_cells_are_shrunk_towards_zero(self):
        sparse = build_table([observation(0.01)], [])["cells"]["endorsement"]["ordinary"]
        dense = self.table["cells"]["endorsement"]["ordinary"]
        self.assertLess(sparse["mean"]["actor"], 0.0035)
        self.assertGreater(dense["mean"]["actor"], 0.009)
        self.assertEqual(sparse["rawMean"]["actor"], 0.01)

    def test_apply_moves_actor_keeps_simplex_and_withdrawn_zero(self):
        original = dict(SHARES)
        for seed in range(50):
            result = apply_effects(SHARES, [event(targets=["gone"])] * 30, self.table, random.Random(seed))
            self.assert_simplex(result)
            self.assertEqual(result["gone"], 0.0)
            self.assertEqual(result["other"], 0.1)
        self.assertEqual(SHARES, original)
        self.assertGreater(apply_effects(SHARES, [event()], self.table, None)["a"], SHARES["a"])

    def test_large_losses_never_go_negative(self):
        table = build_table([observation(-0.9)] * 50, [])
        table["maxShift"] = 1.0
        result = apply_effects(SHARES, [event()] * 3, table, None, gain=1)
        self.assert_simplex(result)

    def test_accumulation_is_capped(self):
        result = apply_effects(SHARES, [event()] * 500, self.table, None, gain=1)
        self.assert_simplex(result)
        self.assertAlmostEqual(max(abs(result[c] - SHARES[c]) for c in SHARES), self.table["maxShift"])

    def test_unknown_and_zero_intensity_have_no_effect(self):
        events = [event("debate"), event(intensity="extreme"), event(intensity="zero")]
        self.assertEqual(apply_effects(SHARES, events, self.table, random.Random(1)), SHARES)
        self.assertEqual(unknown_events(events, self.table), {"debate|ordinary": 1, "endorsement|extreme": 1})

    def test_missing_intensity_uses_the_type(self):
        self.assertNotEqual(apply_effects(SHARES, [event(intensity=None)], self.table, None), SHARES)

    def test_committed_table_is_balanced(self):
        table = json.loads(TABLE.read_text())
        self.assertFalse(table["releaseReady"])
        for levels in table["cells"].values():
            for cell in levels.values():
                self.assertAlmostEqual(sum(cell["mean"][r] for r in ROLES), 0.0)


if __name__ == "__main__":
    unittest.main()
