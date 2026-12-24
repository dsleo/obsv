import random
import unittest
from dataclasses import replace
from unittest.mock import patch

from scripts.trajectories.event_priors import SampledEventParameters
from scripts.trajectories.event_threads import ThreadedCampaignState, start_thread
from scripts.trajectories.ontology import CampaignState, build_event
from scripts.trajectories.path_simulation import simulate_week_with_planned_events


class PathSimulationTests(unittest.TestCase):
    def test_planned_events_update_state_before_campaign_options_are_built(self):
        state = ThreadedCampaignState(CampaignState.initial({"ada": "active"}))
        plan_event = build_event(
            "context:institutional", actors=(), occurrence_id="planned-1", generation_key="planned-1",
            week_index=0,
            details={"context_id": "planned-fact", "summary": "Institutional calendar milestone"},
        )
        plan_event = replace(plan_event, adds=frozenset({"plan:decision-known"}))
        plan_root = start_thread(
            plan_event, thread_id=plan_event.subject_id, family="public_context", stage="reported",
        )
        candidate = build_event(
            "debate", actors=("ada",), occurrence_id="sampled-1", generation_key="sampled-1",
            week_index=0, details={"debate_id": "fixture-1"},
        )
        seen_states = []

        def valid_events(current, _week):
            seen_states.append(current)
            self.assertIn("plan:decision-known", current.facts)
            return (candidate,)

        with patch.object(SampledEventParameters, "sample_event_count", return_value=1):
            result = simulate_week_with_planned_events(
                state, (plan_root,), (0,), SampledEventParameters(1, {"debate": 1}),
                valid_events, lambda _state, _kind, options, _rng: options[0], random.Random(1),
                week_index=0,
            )

        self.assertEqual(len(seen_states), 1)
        self.assertEqual(result.planned.state.campaign.occurrence_ids, frozenset({"planned-1"}))
        self.assertEqual(result.sampled.state.occurrence_ids, frozenset({"planned-1", "sampled-1"}))
        self.assertEqual(result.state.thread(plan_root.thread_id).stage, "reported")

    def test_planned_events_rejects_campaign_dependent_events(self):
        state = ThreadedCampaignState(CampaignState.initial({"ada": "active", "benoit": "active"}))
        cases = (
            ("withdrawal", ("benoit",), (), {}, "ballot"),
            ("endorsement", ("benoit",), ("ada",), {}, "support"),
            ("debate", ("ada",), (), {"debate_id": "d1"}, "campaign_activity"),
        )
        for kind, actors, targets, details, family in cases:
            with self.subTest(event_type=kind):
                ev = build_event(
                    kind, actors=actors, targets=targets, details=details,
                    occurrence_id=f"occ-{kind}", generation_key=f"key-{kind}", week_index=0,
                )
                wrapped = start_thread(ev, thread_id=ev.subject_id or f"thread-{kind}", family=family, stage="reported")
                with self.assertRaisesRegex(ValueError, "must be sequentially sampled"):
                    simulate_week_with_planned_events(
                        state, (wrapped,), (0,), SampledEventParameters(0, {"debate": 1}),
                        lambda _s, _w: (), lambda _s, _k, opts, _r: opts[0], random.Random(1),
                        week_index=0,
                    )


if __name__ == "__main__":
    unittest.main()
