import random
import unittest
from dataclasses import replace
from unittest.mock import patch

from scripts.trajectories.event_priors import (
    EventGenerationMode, EventParameterScope, EventOccurrence, SampledEventParameters, estimate_event_rates,
)
from scripts.trajectories.ontology import CampaignState, EventTemplate, EventType, InvalidEvent, build_event, withdraw
from scripts.trajectories.sequential_events import simulate_campaign_week


class SequentialEventTests(unittest.TestCase):
    def test_mixed_feed_parameters_cannot_drive_campaign_dependent_sampling(self):
        mixed = estimate_event_rates(
            [EventOccurrence("feed-1", "observed", "debate", EventGenerationMode.UNCLASSIFIED)],
            campaign_weeks=2,
        ).sample_parameters(random.Random(1))
        self.assertEqual(mixed.scope, EventParameterScope.MIXED_FEED)
        with self.assertRaisesRegex(ValueError, "requires campaign-dependent parameters"):
            simulate_campaign_week(
                CampaignState.initial({"alice": "active"}), mixed,
                lambda _state, _week: (), lambda *_: None, random.Random(2), week_index=0,
            )

    def test_unavailable_type_slots_are_thinned_not_inflated(self):
        state = CampaignState.initial({"alice": "active"})
        params = SampledEventParameters(1, {"withdrawal": 0.8, "debate": 0.2})
        def valid_events(current, week):
            key = f"debate-slot-{len(current.occurrence_ids)}"
            return (build_event("debate", actors=("alice",), occurrence_id=key, generation_key=key,
                                week_index=week, details={"debate_id": key}),)
        with patch.object(SampledEventParameters, "sample_event_count", return_value=200):
            thin = simulate_campaign_week(state, params, valid_events,
                                          lambda _s, _k, options, _r: options[0], random.Random(7), week_index=0)
        self.assertLess(len(thin.events), 70)
        self.assertGreater(len(thin.events), 10)

    def test_apply_then_recompute_valid_events_before_next_draw(self):
        state = CampaignState.initial({"alice": "active", "bob": "standby"})
        params = SampledEventParameters(10.0, {"withdrawal": 1.0})

        def valid_events(current):
            if current.status("alice") == "active":
                return (replace(withdraw("alice"), occurrence_id="alice-withdrawal",
                                generation_key="decision:withdraw:alice"),)
            return ()

        result = simulate_campaign_week(
            state, params, lambda current, _week: valid_events(current),
            lambda _state, _kind, options, _rng: options[0], random.Random(7), week_index=0,
        )
        self.assertGreater(result.requested_count, 1)
        self.assertEqual(len(result.events), 1)
        self.assertEqual(result.state.status("alice"), "withdrawn")

    def test_repeated_type_requires_distinct_generation_keys(self):
        state = CampaignState.initial({"alice": "active"})
        params = SampledEventParameters(10.0, {"debate": 1.0})

        def fresh_debate(current, week):
            key = f"debate-{len(current.occurrence_ids)}"
            return (build_event("debate", actors=("alice",), occurrence_id=key, generation_key=key,
                                week_index=week, details={"debate_id": key}),)

        result = simulate_campaign_week(
            state, params, fresh_debate, lambda _state, _kind, options, _rng: options[0], random.Random(3), week_index=0
        )
        self.assertEqual(len(result.events), result.requested_count)
        self.assertGreater(len(result.events), 1)
        self.assertEqual(len({event.generation_key for event in result.events}), len(result.events))

    def test_reoffered_occurrence_is_applied_only_once(self):
        state = CampaignState.initial({"alice": "active"})
        params = SampledEventParameters(10.0, {"debate": 1.0})
        debate = build_event("debate", actors=("alice",), occurrence_id="one", generation_key="one",
                             week_index=0, details={"debate_id": "fixture-one"})
        result = simulate_campaign_week(
            state, params, lambda _state, _week: (debate,), lambda _state, _kind, options, _rng: options[0],
            random.Random(3), week_index=0,
        )
        self.assertEqual(len(result.events), 1)
        self.assertEqual(result.state.occurrence_ids, frozenset({"one"}))

    def test_distinct_proposals_remain_options_for_instance_selection(self):
        state = CampaignState.initial({"alice": "active"})
        params = SampledEventParameters(1, {"proposal": 1.0})
        details = {
            "policy_area_id": "taxation", "instrument_id": "tax-rate",
            "measure_id": "corporate-rate", "scope_id": "national",
            "effective_period": "2028", "value": 18, "unit": "percent",
        }
        options = (
            build_event("proposal", actors=("alice",), week_index=4, occurrence_id="one",
                        generation_key="producer-a:slot-1", details=details),
            build_event("proposal", actors=("alice",), week_index=4, occurrence_id="two",
                        generation_key="producer-b:slot-7", details=dict(details, unit="Percent")),
        )
        with patch.object(SampledEventParameters, "sample_event_count", return_value=1):
            result = simulate_campaign_week(
                state, params, lambda _state, _week: options,
                lambda _state, _kind, choices, _rng: choices[1], random.Random(1), week_index=4,
            )
        self.assertEqual(len(result.events), 1)
        self.assertEqual(result.events[0].occurrence_id, "two")

    def test_alternative_proposal_values_are_not_intrinsic_contradictions(self):
        state = CampaignState.initial({"alice": "active"})
        params = SampledEventParameters(1, {"proposal": 1.0})
        details = {
            "policy_area_id": "taxation", "instrument_id": "tax-rate",
            "measure_id": "corporate-rate", "scope_id": "national",
            "effective_period": "2028", "value": 18, "unit": "percent",
        }
        options = (
            build_event("proposal", actors=("alice",), week_index=4, occurrence_id="one",
                        generation_key="producer-a:slot-1", details=details),
            build_event("proposal", actors=("alice",), week_index=4, occurrence_id="two",
                        generation_key="producer-b:slot-7", details=dict(details, value=20)),
        )
        with patch.object(SampledEventParameters, "sample_event_count", return_value=1):
            result = simulate_campaign_week(
                state, params, lambda _state, _week: options,
                lambda _state, _kind, choices, _rng: choices[1], random.Random(1), week_index=4,
            )
        self.assertEqual(dict(result.events[0].details)["value"], 20)

    def test_zero_event_week_is_identity(self):
        state = CampaignState.initial({"alice": "active"})
        params = SampledEventParameters(0.0, {"withdrawal": 1.0})
        result = simulate_campaign_week(
            state, params, lambda _state, _week: (), lambda _state, _kind, options, _rng: options[0],
            random.Random(1), week_index=0,
        )
        self.assertEqual(result.requested_count, 0)
        self.assertEqual(result.events, ())
        self.assertEqual(result.state, state)

    def test_legal_process_transitions_are_rejected_from_weekly_sampling(self):
        state = CampaignState.initial({"alice": "active"})
        params = SampledEventParameters(1.0, {"decision_issued": 1.0})
        with self.assertRaisesRegex(ValueError, "planned sequences"):
            simulate_campaign_week(
                state, params, lambda _s, _w: (), lambda _s, _k, opts, _r: opts[0],
                random.Random(1), week_index=0,
            )


if __name__ == "__main__":
    unittest.main()
