import unittest

from scripts.trajectories.transition import (
    EventImpact,
    OpinionParameters,
    OpinionState,
    OpinionDiagnostics,
    ShareBounds,
    advance_week,
    change_active_lineup,
    withdraw_candidate,
)


def open_bounds(*choices):
    return ShareBounds(
        floors={choice: 0.0 for choice in choices},
        ceilings={choice: 1.0 for choice in choices},
    )


class OpinionTransitionTests(unittest.TestCase):
    def test_bound_corrections_are_visible_without_changing_the_result(self):
        state = OpinionState.from_shares({"a": 0.9, "b": 0.1})
        impacts = (EventImpact({"a": 0.3, "b": -0.3}, persistence=1),)
        diagnostics = OpinionDiagnostics()
        transfer = {"a": {"b": 1}, "b": {"a": 1}}
        expected = advance_week(state, impacts, OpinionParameters(1, 0), open_bounds("a", "b"), transfer)
        actual = advance_week(state, impacts, OpinionParameters(1, 0), open_bounds("a", "b"), transfer,
                              diagnostics=diagnostics)
        self.assertEqual(actual, expected)
        self.assertEqual(diagnostics.base_corrections, 1)
        self.assertAlmostEqual(diagnostics.max_component_correction, 0.2)

    def test_no_event_zero_buzz_is_exact_fixed_point(self):
        state = OpinionState.from_shares({"a": 0.4, "b": 0.6})
        bounds = open_bounds("a", "b")
        result = advance_week(state, (), OpinionParameters(scale=0.3, decay_rate=0.5), bounds)
        self.assertEqual(result.base_shares, state.base_shares)
        self.assertEqual(result.buzz_shares, state.buzz_shares)
        self.assertEqual(result.registered_shares(bounds), state.registered_shares(bounds))

    def test_zero_sum_candidate_shift_preserves_simplex_and_splits_base_buzz(self):
        state = OpinionState.from_shares({"a": 0.5, "b": 0.5})
        bounds = open_bounds("a", "b")
        impact = EventImpact({"a": 0.02, "b": -0.02}, persistence=0.25)
        result = advance_week(state, (impact,), OpinionParameters(scale=2.0, decay_rate=0.0), bounds)
        self.assertAlmostEqual(sum(result.base_shares.values()), 1.0)
        self.assertAlmostEqual(sum(result.buzz_shares.values()), 0.0)
        self.assertAlmostEqual(result.base_shares["a"], 0.51)
        self.assertAlmostEqual(result.buzz_shares["a"], 0.03)
        self.assertAlmostEqual(sum(result.registered_shares(bounds).values()), 1.0)

    def test_withdrawal_routes_base_and_buzz_using_transfer_row(self):
        state = OpinionState.from_shares({"a": 0.3, "b": 0.4, "c": 0.3})
        state = OpinionState(state.choices, state.base, (0.03, -0.01, -0.02), state.active)
        result = withdraw_candidate(
            state, "a", {"a": {"b": 0.25, "c": 0.75}},
        )
        self.assertNotIn("a", result.active)
        self.assertEqual(result.base_shares["a"], 0.0)
        self.assertEqual(result.buzz_shares["a"], 0.0)
        self.assertAlmostEqual(result.base_shares["b"], 0.475)
        self.assertAlmostEqual(result.base_shares["c"], 0.525)
        self.assertAlmostEqual(result.buzz_shares["b"], -0.0025)
        self.assertAlmostEqual(result.buzz_shares["c"], 0.0025)

    def test_simultaneous_withdrawal_and_activation_routes_to_new_substitute(self):
        state = OpinionState.from_shares(
            {"a": 0.4, "b": 0.6, "standby": 0.0}, active={"a", "b"}
        )
        state = OpinionState(state.choices, state.base, (0.02, -0.02, 0.0), state.active)
        result = change_active_lineup(
            state,
            {"b", "standby"},
            {"a": {"b": 0.25, "standby": 0.75}},
            open_bounds("a", "b", "standby"),
        )
        self.assertNotIn("a", result.active)
        self.assertIn("standby", result.active)
        self.assertAlmostEqual(result.base_shares["a"], 0.0)
        self.assertAlmostEqual(result.base_shares["b"], 0.7)
        self.assertAlmostEqual(result.base_shares["standby"], 0.3)
        self.assertAlmostEqual(result.buzz_shares["a"], 0.0)
        self.assertAlmostEqual(result.buzz_shares["b"], -0.015)
        self.assertAlmostEqual(result.buzz_shares["standby"], 0.015)
        self.assertAlmostEqual(sum(result.registered_shares(open_bounds("a", "b", "standby")).values()), 1.0)

    def test_bound_clipping_routes_excess_through_transfer_matrix(self):
        state = OpinionState.from_shares({"a": 0.6, "b": 0.4})
        bounds = ShareBounds(floors={"a": 0.0, "b": 0.0}, ceilings={"a": 0.65, "b": 1.0})
        result = advance_week(
            state,
            (EventImpact({"a": 0.1, "b": -0.1}, persistence=1.0),),
            OpinionParameters(scale=1.0, decay_rate=0.0),
            bounds,
            transfer_matrix={"a": {"b": 1.0}},
        )
        shares = result.registered_shares(bounds, {"a": {"b": 1.0}})
        self.assertAlmostEqual(shares["a"], 0.65)
        self.assertAlmostEqual(shares["b"], 0.35)
        self.assertAlmostEqual(result.base_shares["a"], 0.65)
        self.assertAlmostEqual(sum(shares.values()), 1.0)

    def test_rejects_non_zero_sum_event_impact(self):
        state = OpinionState.from_shares({"a": 0.5, "b": 0.5})
        with self.assertRaises(ValueError):
            advance_week(
                state,
                (EventImpact({"a": 0.02, "b": 0.01}, persistence=0.5),),
                OpinionParameters(scale=1.0, decay_rate=0.1),
                open_bounds("a", "b"),
            )


if __name__ == "__main__":
    unittest.main()
