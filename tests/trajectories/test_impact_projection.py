import unittest

from scripts.trajectories.impact_projection import condition_paired_impact
from scripts.trajectories.opinion_transition import apply_aggregate_delta, scale_unmodeled_other_delta


class ImpactProjectionTests(unittest.TestCase):
    def setUp(self):
        self.control = {"a": .4, "b": .3, "inactive": .2, "abstention": .1, "other": 0.0}
        self.event = {"a": .42, "b": .27, "inactive": .21, "abstention": .1, "other": 0.0}
        self.shares = {"a": .35, "b": .35, "inactive": 0.0, "abstention": .1, "other": .2}
        self.active = set(self.shares) - {"inactive"}
        self.impact = {"controlVector": self.control, "eventVector": self.event,
                       "otherChoiceTreatment": "unmodeled_other_fixed_zero_test"}

    def test_conditions_arms_and_preserves_mass_and_other(self):
        delta, meta = condition_paired_impact(self.impact, self.shares, self.active)
        self.assertEqual(delta["inactive"], 0)
        self.assertEqual(delta["other"], 0)
        self.assertAlmostEqual(delta["a"], .42 / .79 - .4 / .8)
        self.assertAlmostEqual(sum(delta.values()), 0)
        self.assertEqual(meta["excludedChoices"], ["inactive"])
        scaled, factor = scale_unmodeled_other_delta(delta, self.shares, treatment=self.impact["otherChoiceTreatment"])
        result = apply_aggregate_delta(self.shares, scaled, self.active)
        self.assertAlmostEqual(factor, .8)
        self.assertEqual(result["shares"]["inactive"], 0)
        self.assertEqual(result["shares"]["other"], .2)

    def test_identity_and_feasibility_bound(self):
        identity = {**self.impact, "eventVector": self.control}
        delta, _ = condition_paired_impact(identity, self.shares, self.active)
        self.assertTrue(all(abs(v) < 1e-12 for v in delta.values()))
        shares = {**self.shares, "b": .001, "a": .699}
        delta, meta = condition_paired_impact(self.impact, shares, self.active)
        self.assertLess(meta["feasibilityScale"], 1)
        scaled, _ = scale_unmodeled_other_delta(delta, shares, treatment=self.impact["otherChoiceTreatment"])
        apply_aggregate_delta(shares, scaled, self.active)

    def test_mean_mode_and_invalid_inputs(self):
        paired = {"weight": 1, "controlVector": self.control, "eventVector": self.event}
        mean = {"pairedContrasts": [paired], "otherChoiceTreatment": self.impact["otherChoiceTreatment"]}
        direct, _ = condition_paired_impact(self.impact, self.shares, self.active)
        result, _ = condition_paired_impact(mean, self.shares, self.active)
        self.assertEqual(direct, result)
        with self.assertRaisesRegex(ValueError, "unmodeled-other"):
            condition_paired_impact({**self.impact, "otherChoiceTreatment": None}, self.shares, self.active)
        empty = dict.fromkeys(self.control, 0.0)
        empty["inactive"] = 1.0
        with self.assertRaisesRegex(ValueError, "no mass"):
            condition_paired_impact({**self.impact, "eventVector": empty}, self.shares, self.active)


if __name__ == "__main__":
    unittest.main()
