"""Statistical, chronology and state-integration checks for Option 1."""
import json
import math
from pathlib import Path
import random
import unittest
from unittest.mock import patch

from scripts.trajectories.event_priors import EventParameterScope, EventRateModel, SampledEventParameters
from scripts.trajectories.event_threads import ThreadedCampaignState, apply_threaded_event, start_thread
from scripts.trajectories.historical_count_fit import _predictive_pmf, _read_weekly, SCOPES
from scripts.trajectories.historical_sparse_count_comparison import _rollout, STREAMS
from scripts.trajectories.ontology import CampaignState, build_event
from scripts.trajectories.scheduled_sequences import LegalStageTransitions, simulate_exogenous_schedule
from scripts.trajectories.sparse_count_model import (
    CountPosterior, RateComponent, fit_count_model, fit_prefix, weekly_features,
)


class SparseCountModelTests(unittest.TestCase):
    def test_memoryless_case_matches_existing_gamma_poisson_prediction(self):
        observations = [0, 1, 0, 2, 1]
        fit = fit_count_model(observations, [{}] * 5, model="baseline")
        expected = _predictive_pmf(4.5, 5, limit=512)
        actual = fit.predictive_pmf({})
        self.assertAlmostEqual(sum(actual), 1.)
        self.assertAlmostEqual(fit.predictive_mean({}), .9)
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, places=14)

    def test_finite_prior_integrates_rate_uncertainty_at_each_slope(self):
        # Two observations at x=0,1. Integrate lambda analytically by hand.
        fit = fit_count_model([0, 2], [{"calendar": 0}, {"calendar": 1}],
                              model="calendar_only", prior_sd=.5, slope_grid=(-.5, 0, .5))
        masses = [math.exp(2*b) * (1 + math.exp(b)) ** -2.5 * math.exp(-b*b/.5)
                  for b in (-.5, 0, .5)]
        expected_zero = sum(weight * ((1 + math.exp(b)) / (1 + 2 * math.exp(b))) ** 2.5
                            for b, weight in zip((-.5, 0, .5), masses)) / sum(masses)
        self.assertAlmostEqual(fit.predictive_pmf({"calendar": 1})[0], expected_zero)
        self.assertAlmostEqual(sum(c.probability for c in fit.components), 1.)

    def test_features_and_training_do_not_read_future_targets(self):
        own = [0, 1, 0, 2, 1, 0, 1, 2, 3, 0]
        other = [2, 0, 1, 1, 1, 0, 0, 2, 1, 0]
        original = fit_prefix(own, other, 8)
        prediction = weekly_features(own, other, 8)
        changed_own = own[:8] + [900, 900]
        changed_other = other[:8] + [800, 800]
        self.assertEqual(original, fit_prefix(changed_own, changed_other, 8))
        self.assertEqual(prediction, weekly_features(changed_own, changed_other, 8))
        self.assertEqual(original.observations, 7)
        self.assertEqual(original.total_events, sum(own[1:8]))
        self.assertAlmostEqual(prediction["recent_own"], math.log1p(1.))
        self.assertAlmostEqual(prediction["previous_other"], math.log1p(2))

    def test_history_can_learn_a_repeated_predictive_signal(self):
        features = [{"calendar": 0, "recent_own": x, "previous_other": 0}
                    for _ in range(20) for x in (0, 1)]
        fit = fit_count_model([0, 6] * 20, features)
        low = fit.predictive_mean(features[0])
        high = fit.predictive_mean(features[1])
        self.assertGreater(high, low * 1.8)
        self.assertGreater(fit.summary()["slopes"]["recent_own"]["probabilityPositive"], .95)

    def test_zero_counts_still_have_a_proper_non_degenerate_posterior(self):
        fit = fit_count_model([0] * 7, [{}] * 7, model="baseline")
        pmf = fit.predictive_pmf({})
        self.assertGreater(pmf[0], .9)
        self.assertGreater(pmf[1], 0)
        self.assertAlmostEqual(sum(pmf), 1)

    def test_posterior_prediction_is_not_a_poisson_at_the_mean_rate(self):
        fit = fit_count_model([0, 0], [{}, {}], model="baseline")
        mean = fit.predictive_mean({})
        self.assertGreater(fit.predictive_pmf({})[0], math.exp(-mean))

    def test_invalid_inputs_and_truncated_predictive_support_fail_explicitly(self):
        for bad in ([True], [-1], [1.5]):
            with self.assertRaises(ValueError):
                fit_count_model(bad, [{}], model="baseline")
        with self.assertRaises(ValueError):
            fit_count_model([], [], model="baseline")
        with self.assertRaises(ValueError):
            fit_prefix([1, 2], [1, 2], 1)
        with self.assertRaises(ValueError):
            weekly_features([0] * 21, [0] * 21, 20)
        with self.assertRaisesRegex(ValueError, "truncates"):
            fit_count_model([6, 6], [{}, {}], model="baseline").predictive_pmf({}, limit=2)


class DynamicConstrainedGenerationTests(unittest.TestCase):
    def test_week_offset_preserves_legal_participants_and_stage_across_calls(self):
        initial = ThreadedCampaignState(CampaignState.initial({"candidate_1": "active"}))
        root = start_thread(build_event("judicial_matter_opened", actors=("candidate_1",),
            details={"matter_id": "case-1"}, occurrence_id="root", generation_key="root", week_index=7),
            thread_id="case-1", family="legal_process", stage="opened",
            participants=("candidate_1",), available_from_week=7)
        state = apply_threaded_event(initial, root, week_index=7)
        rates = SampledEventParameters(0, {"context:economy": 1}, EventParameterScope.PLANNED_SEQUENCE)
        legal = LegalStageTransitions(opened_to_investigation=1, investigation_to_charge=1,
            charged_to_decision=1, evidence="test", basis="Forced legal stage transitions")
        for week, expected in ((8, "investigation_opened"), (9, "charge_issued"), (10, "decision_issued")):
            schedule = simulate_exogenous_schedule(state, rates, legal, random.Random(week),
                weeks=1, start_week=week, path_id="dynamic-test")
            self.assertEqual(set(schedule.by_week), {week})
            due, = schedule.events_for_week(week)
            self.assertEqual(str(due.event.event_type), expected)
            self.assertEqual(due.event.actors, ("candidate_1",))
            self.assertEqual(due.event.week_index, week)
            state = apply_threaded_event(state, due, week_index=week)

    def test_draw_once_per_path_recompute_means_and_preserve_request_accounting(self):
        _, scope_data, _ = _read_weekly()
        posteriors = {name: CountPosterior(("calendar", "recent_own", "previous_other"),
            (RateComponent((.25, .1, -.1), 1, 8, 2),), 7, 7, .35) for name in STREAMS}
        types = {name: EventRateModel(8, 0, {}, tuple(scope_data[name]["types"]),
            SCOPES[name]["scope"], .5) for name in STREAMS}
        profile_path = Path(__file__).resolve().parents[2] / "data/trajectories/historical/events/benchmark/france-2017-20-week-fitted-parameters.json"
        legal = json.loads(profile_path.read_text())["demoConfiguration"]["legalTransitions"]
        prefix = {name: [1] * 8 for name in STREAMS}
        called = []
        sample = CountPosterior.sample_parameters

        def capture(model, rng):
            called.append(id(model))
            return sample(model, rng)

        with patch.object(CountPosterior, "sample_parameters", new=capture):
            path = _rollout(posteriors, types, legal, prefix, seed=19, end_week=12)
        self.assertEqual(sorted(called), sorted(map(id, posteriors.values())))
        self.assertEqual(prefix, {name: [1] * 8 for name in STREAMS})
        replay_history = {k: list(v) for k, v in prefix.items()}
        for row in path["weekly"]:
            for name, other in (STREAMS, STREAMS[::-1]):
                draw = path["parameterDraws"][name]
                features = weekly_features(replay_history[name], replay_history[other], row["weekIndex"])
                expected_mean = draw["baselineRate"] * math.exp(sum(
                    b * features[k] for k, b in draw["coefficients"].items()))
                self.assertAlmostEqual(row["arrivalMeans"][name], expected_mean)
            diagnostic = row["campaignSampling"]
            self.assertEqual(diagnostic["requested"], diagnostic["emitted"] +
                             diagnostic["unavailableType"] + diagnostic["exhaustedSlots"])
            replay_history[STREAMS[0]].append(diagnostic["emitted"])
            replay_history[STREAMS[1]].append(row["plannedArrivals"])
            for event in row["events"]:
                self.assertEqual(event["week"], row["weekIndex"])
                self.assertTrue(all(actor.startswith("candidate_")
                                    for actor in (*event["actors"], *event["targets"])))
        self.assertEqual(path, _rollout(posteriors, types, legal, prefix, seed=19, end_week=12))


if __name__ == "__main__":
    unittest.main()
