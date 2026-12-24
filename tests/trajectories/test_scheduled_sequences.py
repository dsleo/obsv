import random
import unittest

from scripts.trajectories.event_priors import EventParameterScope, SampledEventParameters
from scripts.trajectories.event_threads import (
    ThreadedCampaignState, apply_threaded_event, start_thread,
)
from scripts.trajectories.ontology import (
    CampaignState, CandidateStatus, build_event, generated_occurrence_id, generation_key_for_slot,
)
from scripts.trajectories.path_simulation import simulate_week_with_planned_events
from scripts.trajectories.scheduled_sequences import (
    LegalStageTransitions, simulate_exogenous_schedule,
)


class ScheduledSequenceTests(unittest.TestCase):
    def setUp(self):
        self.initial = ThreadedCampaignState(CampaignState.initial({
            "ada": "active", "benoit": "active", "chloe": "standby",
        }))
        self.transitions = LegalStageTransitions(
            opened_to_investigation=0.4,
            opened_to_decision=0.3,
            investigation_to_decision=0.5,
            decision_to_appeal=0.4,
            evidence="test",
            basis="Unit test fixture",
        )

    def test_new_legal_cases_can_open_and_evolve_from_zero_initial_cases(self):
        exo = SampledEventParameters(
            events_per_week=0.8,
            event_type_probabilities={"judicial_matter_opened": 0.6, "context:economy": 0.4},
            scope=EventParameterScope.PLANNED_SEQUENCE,
        )
        schedule = simulate_exogenous_schedule(
            self.initial, exo, self.transitions, random.Random(5),
            weeks=20, path_id="horizon-test",
            select_legal_actor=lambda state, rng: rng.choice(sorted(state.candidates)),
        )
        self.assertGreater(len(schedule.opened_threads), 0)
        # Replay the full 20-week horizon alongside campaign-dependent draws (incl. withdrawals).
        state = self.initial
        camp = SampledEventParameters(
            events_per_week=1.0,
            event_type_probabilities={"campaign_visit": 0.8, "withdrawal": 0.2},
            scope=EventParameterScope.CAMPAIGN_DEPENDENT,
        )
        rng = random.Random(11)

        def valid_events(current, week):
            opts = []
            for c in sorted(current.candidates):
                if current.status(c) != CandidateStatus.ACTIVE:
                    continue
                for kind, det in (("campaign_visit", {"visit_id": f"v-{c}-{week}", "location_id": "paris"}),
                                  ("withdrawal", {})):
                    key = generation_key_for_slot(path_id="horizon-test", week_index=week, slot=f"{kind}:{c}")
                    opts.append(build_event(kind, actors=(c,), details=det,
                                            occurrence_id=generated_occurrence_id(key),
                                            generation_key=key, week_index=week))
            return opts

        for week in range(20):
            due = schedule.events_for_week(week)
            res = simulate_week_with_planned_events(
                state, due, (week,) * len(due), camp, valid_events,
                lambda _s, _k, opts, r: r.choice(list(opts)), rng, week_index=week,
            )
            state = res.state
        # At least one newly opened case advanced beyond 'opened'.
        self.assertTrue(any(
            state.thread(tid).stage in {"investigation", "decision", "appeal"}
            for tid in schedule.opened_threads
        ))

    def test_seeded_open_case_at_week_zero_evolves_across_horizon(self):
        root_key = generation_key_for_slot(path_id="seeded", week_index=0, slot="seed:case-0")
        root = start_thread(
            build_event("judicial_matter_opened", actors=("ada",),
                        occurrence_id=generated_occurrence_id(root_key),
                        generation_key=root_key, week_index=0, details={"matter_id": "case-0"}),
            thread_id="case-0", family="legal_process", stage="opened",
            participants=("ada",), available_from_week=0,
        )
        seeded_state = apply_threaded_event(self.initial, root, week_index=0)
        exo = SampledEventParameters(
            events_per_week=0.0,
            event_type_probabilities={"context:economy": 1.0},
            scope=EventParameterScope.PLANNED_SEQUENCE,
        )
        always_advance = LegalStageTransitions(
            opened_to_investigation=1.0,
            opened_to_decision=0.0,
            investigation_to_decision=1.0,
            decision_to_appeal=1.0,
            evidence="test",
            basis="Deterministic stage progression fixture",
        )
        schedule = simulate_exogenous_schedule(
            seeded_state, exo, always_advance, random.Random(1),
            weeks=5, path_id="seeded",
        )
        self.assertEqual([str(e.event.event_type) for e in schedule.events_for_week(1)], ["investigation_opened"])
        self.assertEqual([str(e.event.event_type) for e in schedule.events_for_week(2)], ["decision_issued"])
        self.assertEqual([str(e.event.event_type) for e in schedule.events_for_week(3)], ["appeal_filed"])
        self.assertEqual(schedule.events_for_week(4), ())

    def test_validation_guards_scope_types_hazards_and_actor_selector(self):
        with self.assertRaisesRegex(ValueError, "cannot exceed 1"):
            LegalStageTransitions(opened_to_investigation=0.6, opened_to_decision=0.5)
        with self.assertRaisesRegex(ValueError, "cannot exceed 1"):
            LegalStageTransitions(investigation_to_charge=0.6, investigation_to_decision=0.5)

        wrong_scope = SampledEventParameters(1.0, {"context:economy": 1.0}, EventParameterScope.CAMPAIGN_DEPENDENT)
        with self.assertRaisesRegex(ValueError, "planned_sequence scope"):
            simulate_exogenous_schedule(self.initial, wrong_scope, self.transitions, random.Random(1),
                                        weeks=4, path_id="bad-scope")

        for bad_type in ("withdrawal", "charge_issued", "decision_issued", "disqualification_permitted"):
            bad = SampledEventParameters(1.0, {bad_type: 1.0}, EventParameterScope.PLANNED_SEQUENCE)
            with self.assertRaisesRegex(ValueError, "exogenous arrivals"):
                simulate_exogenous_schedule(self.initial, bad, self.transitions, random.Random(1),
                                            weeks=4, path_id="bad-type")

        missing_selector = SampledEventParameters(
            1.0, {"judicial_matter_opened": 1.0}, EventParameterScope.PLANNED_SEQUENCE,
        )
        with self.assertRaisesRegex(ValueError, "select_legal_actor"):
            simulate_exogenous_schedule(self.initial, missing_selector, self.transitions, random.Random(1),
                                        weeks=4, path_id="no-selector")

    def test_charge_can_be_simulated_and_replayed_within_an_existing_case(self):
        root = start_thread(
            build_event("judicial_matter_opened", actors=("ada",), occurrence_id="opened",
                        generation_key="opened", week_index=0, details={"matter_id": "case"}),
            thread_id="case", family="legal_process", stage="opened", participants=("ada",),
        )
        state = apply_threaded_event(self.initial, root, week_index=0)
        exo = SampledEventParameters(0.0, {"context:economy": 1.0}, EventParameterScope.PLANNED_SEQUENCE)
        transitions = LegalStageTransitions(opened_to_investigation=1.0, investigation_to_charge=1.0,
                                            charged_to_decision=1.0, decision_to_appeal=1.0)
        schedule = simulate_exogenous_schedule(state, exo, transitions, random.Random(1), weeks=5, path_id="charge")
        kinds = []
        for week in range(1, 5):
            for due in schedule.events_for_week(week):
                kinds.append(str(due.event.event_type))
                state = apply_threaded_event(state, due, week_index=week)
        self.assertEqual(kinds, ["investigation_opened", "charge_issued", "decision_issued", "appeal_filed"])
        self.assertEqual(state.thread("case").stage, "appeal")
        self.assertEqual(state.campaign.facts, self.initial.campaign.facts)


if __name__ == "__main__":
    unittest.main()
