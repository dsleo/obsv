import unittest

from scripts.trajectories.opinion_transition import (
    activate_candidate,
    apply_aggregate_delta,
    apply_transfer,
    apply_withdrawal,
    identity_matrix,
    mild_favorable_matrix,
    mild_unfavorable_matrix,
    neutral_withdrawal_row,
    validate_matrix,
)


class OpinionTransitionTests(unittest.TestCase):
    def setUp(self):
        self.choices = ("a", "b", "standby", "abstention", "other")
        self.active = ("a", "b", "abstention", "other")
        self.shares = {
            "a": 0.4, "b": 0.3, "standby": 0,
            "abstention": 0.2, "other": 0.1,
        }
        self.exposure = {key: 1.0 if key in self.active else 0.0 for key in self.choices}

    def test_identity_and_event_free_transition_preserve_every_share(self):
        result = apply_transfer(
            self.shares, identity_matrix(self.choices), self.exposure, self.active,
            choices=self.choices,
        )
        self.assertEqual(result.shares, self.shares)
        self.assertEqual(result.net_change, {key: 0.0 for key in self.choices})

    def test_population_aggregate_obsv_delta_conserves_shares_without_matrix(self):
        delta = {"a": 0.02, "b": -0.01, "standby": 0.0, "abstention": -0.01, "other": 0.0}
        result = apply_aggregate_delta(self.shares, delta, self.active, choices=self.choices)
        self.assertAlmostEqual(result["shares"]["a"], self.shares["a"] + 0.02)
        self.assertAlmostEqual(sum(result["shares"].values()), 1.0)
        self.assertEqual(result["netChange"], delta)

    def test_population_aggregate_delta_rejects_nonconservation_inactive_and_infeasible_changes(self):
        nonconserving = {"a": 0.02, "b": 0.0, "standby": 0.0, "abstention": 0.0, "other": 0.0}
        with self.assertRaisesRegex(ValueError, "conserve total share"):
            apply_aggregate_delta(self.shares, nonconserving, self.active, choices=self.choices)
        inactive = {"a": -0.01, "b": 0.0, "standby": 0.01, "abstention": 0.0, "other": 0.0}
        with self.assertRaisesRegex(ValueError, "inactive choice"):
            apply_aggregate_delta(self.shares, inactive, self.active, choices=self.choices)
        infeasible = {"a": -0.9, "b": 0.9, "standby": 0.0, "abstention": 0.0, "other": 0.0}
        with self.assertRaisesRegex(ValueError, "infeasible"):
            apply_aggregate_delta(self.shares, infeasible, self.active, choices=self.choices)

    def test_exposure_blends_identity_with_conditional_matrix_once(self):
        matrix = identity_matrix(self.choices)
        matrix["a"] = {key: 0.0 for key in self.choices}
        matrix["a"]["a"] = 0.5
        matrix["a"]["b"] = 0.5
        reach = dict(self.exposure, a=0.2)
        result = apply_transfer(self.shares, matrix, reach, self.active, choices=self.choices)
        self.assertAlmostEqual(result.shares["a"], 0.36)
        self.assertAlmostEqual(result.shares["b"], 0.34)
        self.assertAlmostEqual(result.shares["a"] + result.shares["b"]
                               + result.shares["abstention"] + result.shares["other"], 1)
        self.assertAlmostEqual(result.contributions["a"]["b"], 0.04)

    def test_mild_favorable_moves_one_percent_of_other_candidates_to_beneficiary(self):
        matrix = mild_favorable_matrix(self.choices, self.active, "a")
        result = apply_transfer(self.shares, matrix, self.exposure, self.active,
                                choices=self.choices, label="mild_favorable")
        self.assertAlmostEqual(result.shares["a"], 0.403)
        self.assertAlmostEqual(result.shares["b"], 0.297)
        self.assertEqual(result.shares["abstention"], self.shares["abstention"])
        self.assertEqual(result.shares["other"], self.shares["other"])

    def test_mild_unfavorable_uses_other_candidate_pre_event_weights(self):
        matrix = mild_unfavorable_matrix(self.choices, self.active, "a", self.shares)
        result = apply_transfer(self.shares, matrix, self.exposure, self.active,
                                choices=self.choices)
        self.assertAlmostEqual(result.shares["a"], 0.396)
        self.assertAlmostEqual(result.shares["b"], 0.304)
        self.assertEqual(result.shares["abstention"], self.shares["abstention"])

    def test_default_withdrawal_row_includes_abstention_and_other(self):
        row = neutral_withdrawal_row(self.shares, self.choices, self.active, "a")
        self.assertAlmostEqual(row["b"], 0.5)
        self.assertAlmostEqual(row["abstention"], 1 / 3)
        self.assertAlmostEqual(row["other"], 1 / 6)
        result = apply_withdrawal(self.shares, "a", self.active, choices=self.choices)
        self.assertEqual(result.shares["a"], 0)
        self.assertAlmostEqual(result.shares["b"], 0.5)
        self.assertEqual(result.active_choices, frozenset({"b", "abstention", "other"}))
        self.assertAlmostEqual(sum(result.shares.values()), 1)
        self.assertEqual(result.label, "neutral_proportional_default")

    def test_custom_withdrawal_row_is_applied_once_and_must_be_eligible(self):
        row = {key: 0.0 for key in self.choices}
        row.update({"b": 0.25, "abstention": 0.5, "other": 0.25})
        result = apply_withdrawal(self.shares, "a", self.active, row=row, choices=self.choices)
        self.assertAlmostEqual(result.shares["b"], 0.4)
        self.assertAlmostEqual(result.shares["abstention"], 0.4)
        self.assertAlmostEqual(result.shares["other"], 0.2)
        bad = dict(row, a=0.01, b=0.24)
        with self.assertRaisesRegex(ValueError, "ineligible destination"):
            apply_withdrawal(self.shares, "a", self.active, row=bad, choices=self.choices)

    def test_activation_does_not_invent_candidate_support(self):
        result = activate_candidate(self.shares, "standby", self.active, choices=self.choices)
        self.assertEqual(result.shares, self.shares)
        self.assertIn("standby", result.active_choices)
        self.assertEqual(result.net_change, {key: 0.0 for key in self.choices})

    def test_invalid_rows_and_inactive_destinations_are_rejected(self):
        matrix = identity_matrix(self.choices)
        matrix["a"]["b"] = 0.2
        with self.assertRaisesRegex(ValueError, "sum to 1"):
            validate_matrix(matrix, self.choices, self.active)
        matrix = identity_matrix(self.choices)
        matrix["a"]["standby"] = 0.01
        matrix["a"]["a"] = 0.99
        with self.assertRaisesRegex(ValueError, "inactive destination"):
            validate_matrix(matrix, self.choices, self.active)

    def test_invalid_shares_and_missing_reach_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "sum to 1"):
            apply_transfer(dict(self.shares, a=0.41), identity_matrix(self.choices),
                           self.exposure, self.active, choices=self.choices)
        with self.assertRaisesRegex(ValueError, "every choice"):
            apply_transfer(self.shares, identity_matrix(self.choices), {}, self.active,
                           choices=self.choices)


if __name__ == "__main__":
    unittest.main()
