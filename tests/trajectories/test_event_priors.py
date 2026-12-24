import random
import unittest

from scripts.trajectories.event_priors import (
    EventGenerationMode,
    EventParameterScope,
    EventOccurrence,
    EventRateModel,
    SampledEventParameters,
    estimate_event_rates,
)


class EventRateModelTests(unittest.TestCase):
    def test_rejects_rates_outside_supported_range_instead_of_underflowing(self):
        from scripts.trajectories.event_priors import _poisson
        for value in (1000, float("inf"), -1):
            with self.assertRaises(ValueError):
                SampledEventParameters(value, {"debate": 1})
            with self.assertRaises(ValueError):
                _poisson(value, random.Random(1))

    def test_pools_campaign_wide_rate_and_type_mix_without_phase_shrinkage(self):
        rows = [
            EventOccurrence("a", "early", "debate"),
            EventOccurrence("b", "early", "scandal"),
            EventOccurrence("c", "late", "debate"),
            EventOccurrence("c", "late", "debate"),  # duplicate occurrence
        ]
        model = estimate_event_rates(rows, campaign_weeks=12)
        self.assertEqual(model.total_occurrences, 3)
        self.assertEqual(model.campaign_weeks, 12)
        self.assertAlmostEqual(model.events_per_week, 3 / 12)
        self.assertAlmostEqual(model.event_type_probabilities["debate"], 2 / 3)
        self.assertAlmostEqual(model.event_type_probabilities["scandal"], 1 / 3)

    def test_stepwise_draw_allows_state_validity_to_change_between_events(self):
        sampled_parameters = SampledEventParameters(
            events_per_week=10,
            event_type_probabilities={"debate": 0.5, "endorsement": 0.5},
        )
        rng = random.Random(7)
        requested = sampled_parameters.sample_event_count(rng)
        self.assertGreaterEqual(requested, 2)
        # Debate is the only currently valid type, so the first draw must be debate.
        first = sampled_parameters.sample_event_type({"debate"}, rng)
        self.assertEqual(first, "debate")
        # Applying debate changes state; now only endorsement is valid.
        second = sampled_parameters.sample_event_type({"endorsement"}, rng)
        self.assertEqual(second, "endorsement")

    def test_zero_or_multiple_count_and_empty_valid_set(self):
        quiet = SampledEventParameters(
            events_per_week=0.0, event_type_probabilities={"debate": 1.0},
        )
        rng = random.Random(42)
        self.assertEqual(quiet.sample_event_count(rng), 0)
        self.assertIsNone(quiet.sample_event_type(set(), rng))
        busy = SampledEventParameters(
            events_per_week=100.0, event_type_probabilities={"debate": 0.5, "endorsement": 0.5},
        )
        self.assertGreater(busy.sample_event_count(random.Random(42)), 1)

    def test_json_round_trip_preserves_pooled_parameters(self):
        model = EventRateModel(
            campaign_weeks=8, total_occurrences=3,
            event_type_counts={"debate": 2, "scandal": 1},
            event_types=("debate", "scandal"),
        )
        restored = EventRateModel.from_dict(model.to_dict())
        self.assertEqual(restored.events_per_week, model.events_per_week)
        self.assertEqual(restored.event_type_probabilities, model.event_type_probabilities)
        sampled = restored.sample_parameters(random.Random(1))
        self.assertGreater(sampled.events_per_week, 0)
        self.assertAlmostEqual(sum(sampled.event_type_probabilities.values()), 1.0)
        self.assertIsNotNone(sampled.sample_event_type({"debate"}, random.Random(2)))
        self.assertEqual(restored.scope, EventParameterScope.MIXED_FEED)
        self.assertEqual(sampled.scope, EventParameterScope.MIXED_FEED)

    def test_campaign_parameter_fit_uses_only_source_coded_dependent_events(self):
        rows = [
            EventOccurrence("a", "week-1", "debate", EventGenerationMode.CAMPAIGN_DEPENDENT),
            EventOccurrence("b", "week-1", "withdrawal", EventGenerationMode.CAMPAIGN_DEPENDENT),
            EventOccurrence("c", "week-1", "statement", EventGenerationMode.PLANNED_SEQUENCE),
        ]
        model = estimate_event_rates(
            rows, campaign_weeks=4,
            event_types=("debate", "withdrawal"),
            scope=EventParameterScope.CAMPAIGN_DEPENDENT,
        )
        self.assertEqual(model.total_occurrences, 2)
        self.assertEqual(model.event_type_counts, {"debate": 1, "withdrawal": 1})
        restored = EventRateModel.from_dict(model.to_dict())
        self.assertEqual(restored.scope, EventParameterScope.CAMPAIGN_DEPENDENT)
        self.assertEqual(model.sample_parameters(random.Random(4)).scope,
                         EventParameterScope.CAMPAIGN_DEPENDENT)
        with self.assertRaisesRegex(ValueError, "requires generation_mode"):
            estimate_event_rates(
                [EventOccurrence("unknown", "week-1", "debate")], campaign_weeks=4,
                event_types=("debate",), scope=EventParameterScope.CAMPAIGN_DEPENDENT,
            )

    def test_planned_sequence_parameter_fit_uses_only_planned_rows(self):
        rows = [
            EventOccurrence("a", "week-1", "context:economy", EventGenerationMode.PLANNED_SEQUENCE),
            EventOccurrence("b", "week-1", "judicial_matter_opened", EventGenerationMode.PLANNED_SEQUENCE),
            EventOccurrence("c", "week-1", "withdrawal", EventGenerationMode.CAMPAIGN_DEPENDENT),
        ]
        model = estimate_event_rates(
            rows, campaign_weeks=5,
            event_types=("context:economy", "judicial_matter_opened"),
            scope=EventParameterScope.PLANNED_SEQUENCE,
        )
        self.assertEqual(model.scope, EventParameterScope.PLANNED_SEQUENCE)
        self.assertEqual(model.total_occurrences, 2)
        self.assertEqual(model.sample_parameters(random.Random(2)).scope, EventParameterScope.PLANNED_SEQUENCE)

    def test_legacy_rate_json_is_labeled_as_mixed_feed(self):
        legacy = {
            "schemaVersion": 3, "campaignWeeks": 2, "totalOccurrences": 1,
            "eventTypeCounts": {"debate": 1}, "eventTypes": ["debate"],
        }
        self.assertEqual(EventRateModel.from_dict(legacy).scope, EventParameterScope.MIXED_FEED)

    def test_posterior_parameter_draw_preserves_one_rate_and_mix_per_trajectory(self):
        rows = [EventOccurrence("a", "early", "debate")]
        model = estimate_event_rates(rows, campaign_weeks=10, event_types=("debate", "withdrawal"))
        first = model.sample_parameters(random.Random(9))
        second = model.sample_parameters(random.Random(9))
        self.assertEqual(first, second)
        self.assertGreater(first.events_per_week, 0)
        self.assertGreater(first.event_type_probabilities["withdrawal"], 0)
        self.assertAlmostEqual(sum(first.event_type_probabilities.values()), 1.0)

    def test_rejects_duplicate_id_with_conflicting_occurrence(self):
        rows = [EventOccurrence("same", "early", "debate"), EventOccurrence("same", "late", "scandal")]
        with self.assertRaises(ValueError):
            estimate_event_rates(rows, campaign_weeks=10)

    def test_sampled_parameters_validate_probability_simplex(self):
        with self.assertRaises(ValueError):
            SampledEventParameters(events_per_week=float("nan"), event_type_probabilities={"debate": 1})
        with self.assertRaises(ValueError):
            SampledEventParameters(events_per_week=1, event_type_probabilities={"debate": 0.8})


if __name__ == "__main__":
    unittest.main()
