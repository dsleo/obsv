import unittest

from scripts.trajectories.opinion_baseline import (
    from_registered_shares,
    from_valid_vote_poll,
    valid_vote_view,
)


class OpinionBaselineTests(unittest.TestCase):
    def test_direct_registered_voter_vector_keeps_roster_and_provenance(self):
        baseline = from_registered_shares(
            {"ada": 0.4, "ben": 0.0, "abstention": 0.2, "other": 0.40000000001},
            active_candidates=("ada",), inactive_candidates=("ben",),
            choice_universe_version="fr-2027-v1", as_of="2026-12-10",
            source_dates=("2026-12-09",), provenance={"source": "fixture"},
            rounding_tolerance=1e-9,
        )
        self.assertAlmostEqual(sum(baseline.shares.values()), 1)
        self.assertEqual(baseline.shares["ben"], 0)
        self.assertEqual(baseline.metadata["provenance"], {"source": "fixture"})
        self.assertAlmostEqual(baseline.metadata["roundingAdjustmentToOther"], -1e-11)
        self.assertEqual(baseline.to_dict()["shareBasis"], "registered_voters")

    def test_direct_vector_rejects_missing_choices_and_nonzero_inactive(self):
        with self.assertRaisesRegex(ValueError, "complete"):
            from_registered_shares(
                {"ada": 0.5, "abstention": 0.2, "other": 0.3},
                active_candidates=("ada",), inactive_candidates=("ben",),
                choice_universe_version="v1", as_of="2026-12-10",
            )
        with self.assertRaisesRegex(ValueError, "inactive candidates"):
            from_registered_shares(
                {"ada": 0.4, "ben": 0.1, "abstention": 0.2, "other": 0.3},
                active_candidates=("ada",), inactive_candidates=("ben",),
                choice_universe_version="v1", as_of="2026-12-10",
            )

    def test_direct_vector_does_not_normalize_outside_declared_tolerance(self):
        with self.assertRaisesRegex(ValueError, "must sum to 1"):
            from_registered_shares(
                {"ada": 0.4, "abstention": 0.2, "other": 0.39},
                active_candidates=("ada",), choice_universe_version="v1",
                as_of="2026-12-10", rounding_tolerance=1e-10,
            )

    def test_poll_conversion_preserves_other_components_and_explicit_assumptions(self):
        baseline = from_valid_vote_poll(
            {"ada": 0.6, "ben": 0.3}, valid_other=0.1,
            registered_valid_intention=0.7, registered_abstention=0.2,
            active_candidates=("ada", "ben"), choice_universe_version="v1",
            as_of="2026-12-10", valid_other_meaning="undecided valid vote residual",
        )
        self.assertAlmostEqual(baseline.shares["ada"], 0.42)
        self.assertAlmostEqual(baseline.shares["ben"], 0.21)
        self.assertAlmostEqual(baseline.shares["abstention"], 0.2)
        self.assertAlmostEqual(baseline.shares["other"], 0.17)
        self.assertAlmostEqual(sum(baseline.shares.values()), 1)
        other_components = baseline.metadata["otherComponents"]
        self.assertAlmostEqual(other_components["validOther"], 0.07)
        self.assertAlmostEqual(other_components["nonValidIntention"], 0.1)

    def test_poll_requires_complete_valid_residual_and_turnout_inputs(self):
        common = dict(
            valid_other=0.1, registered_valid_intention=0.7,
            registered_abstention=0.2, active_candidates=("ada", "ben"),
            choice_universe_version="v1", as_of="2026-12-10",
            valid_other_meaning="undecided",
        )
        with self.assertRaisesRegex(ValueError, "complete"):
            from_valid_vote_poll({"ada": 0.9}, **common)
        with self.assertRaisesRegex(ValueError, "valid_other_meaning"):
            from_valid_vote_poll(
                {"ada": 0.6, "ben": 0.3}, **{**common, "valid_other_meaning": " "},
            )
        with self.assertRaisesRegex(ValueError, "must be <= 1"):
            from_valid_vote_poll(
                {"ada": 0.6, "ben": 0.3},
                **{**common, "registered_valid_intention": 0.81, "registered_abstention": 0.2},
            )

    def test_valid_vote_view_is_optional_and_uses_declared_other_fraction(self):
        baseline = from_registered_shares(
            {"ada": 0.4, "ben": 0.3, "abstention": 0.2, "other": 0.1},
            active_candidates=("ada", "ben"), choice_universe_version="v1",
            as_of="2026-12-10",
        )
        self.assertIsNone(valid_vote_view(baseline, valid_other_fraction=None))
        view = valid_vote_view(baseline, valid_other_fraction=0.5)
        self.assertAlmostEqual(view["ada"], 0.4 / 0.75)
        self.assertAlmostEqual(view["ben"], 0.3 / 0.75)

    def test_valid_vote_view_suppresses_zero_denominator(self):
        baseline = from_registered_shares(
            {"ada": 0.0, "abstention": 1.0, "other": 0.0},
            active_candidates=("ada",), choice_universe_version="v1",
            as_of="2026-12-10",
        )
        self.assertIsNone(valid_vote_view(baseline, valid_other_fraction=0))

    def test_field_date_absence_is_explicit_and_dates_use_calendar_format(self):
        baseline = from_valid_vote_poll(
            {"ada": 0.9}, valid_other=0.1,
            registered_valid_intention=0.7, registered_abstention=0.2,
            active_candidates=("ada",), choice_universe_version="v1",
            as_of="2026-12-10", valid_other_meaning="explicit test residual",
        )
        self.assertEqual(baseline.metadata["fieldDates"], [])
        self.assertEqual(baseline.metadata["fieldDatesStatus"], "unknown")
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            from_registered_shares(
                {"ada": 0.7, "abstention": 0.2, "other": 0.1},
                active_candidates=("ada",), choice_universe_version="v1",
                as_of="20261210",
            )
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            from_registered_shares(
                {"ada": 0.7, "abstention": 0.2, "other": 0.1},
                active_candidates=("ada",), choice_universe_version="v1",
                as_of="2026-12-10", field_dates=("20261210",),
            )


if __name__ == "__main__":
    unittest.main()
