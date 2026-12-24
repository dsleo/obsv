"""Posterior predictive paths must retain parameter uncertainty across weeks."""
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts.trajectories import event_demo as demo
from scripts.trajectories.event_priors import EventRateModel, EventParameterScope, SampledEventParameters


class PosteriorPathSamplingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads(demo.PARAMETER_PROFILE_PATH.read_text())

    def test_profile_recovers_both_gamma_and_dirichlet_posteriors(self):
        campaign = EventRateModel.from_fitted_profile(self.profile, "campaign_dependent")
        planned = EventRateModel.from_fitted_profile(self.profile, "planned_sequence")
        self.assertEqual(campaign.rate_posterior, {"shape": 20.5, "rate": 20., "scale": .05})
        self.assertEqual(planned.rate_posterior, {"shape": 27.5, "rate": 20., "scale": .05})
        campaign_mix = self.profile["rateAndTypeProfiles"]["campaign_dependent"]["typeMix"]
        observed = campaign_mix["observedAnnotationCounts"]
        alpha = campaign_mix["selectedConcentrationPerType"]
        self.assertEqual(campaign.type_posterior_concentrations["endorsement"], observed["endorsement"] + alpha)
        self.assertEqual(campaign.type_posterior_concentrations["withdrawal"], observed["withdrawal"] + alpha)
        self.assertEqual(sum(campaign.type_posterior_concentrations.values()), sum(observed.values()) + len(observed) * alpha)
        self.assertEqual(planned.type_posterior_concentrations["context:institutional"], 10)
        self.assertEqual(sum(planned.type_posterior_concentrations.values()), 39)

    def test_default_draws_once_per_stream_and_holds_parameters_for_entire_path(self):
        sampled = {}
        original = EventRateModel.sample_parameters

        def draw(model, rng):
            result = original(model, rng)
            sampled[model.scope] = result
            return result

        with patch.object(EventRateModel, "sample_parameters", autospec=True, side_effect=draw) as sampling, \
             patch.object(demo, "simulate_exogenous_schedule", wraps=demo.simulate_exogenous_schedule) as schedule, \
             patch.object(demo, "simulate_week_with_planned_events", wraps=demo.simulate_week_with_planned_events) as week:
            result = demo.run_demo(self.profile, weeks=8)
        self.assertEqual(result["parameterMode"], "posterior")
        self.assertEqual(sampling.call_count, 2)
        self.assertEqual(set(sampled), {EventParameterScope.CAMPAIGN_DEPENDENT, EventParameterScope.PLANNED_SEQUENCE})
        self.assertEqual(schedule.call_count, 1)
        self.assertIs(schedule.call_args.args[1], sampled[EventParameterScope.PLANNED_SEQUENCE])
        self.assertEqual(week.call_count, 8)
        for call in week.call_args_list:
            self.assertIs(call.args[3], sampled[EventParameterScope.CAMPAIGN_DEPENDENT])
        for key, scope in (("campaignDependent", EventParameterScope.CAMPAIGN_DEPENDENT),
                          ("exogenous", EventParameterScope.PLANNED_SEQUENCE)):
            self.assertEqual(result["parameters"][key]["eventsPerWeek"], sampled[scope].events_per_week)
            self.assertEqual(result["parameters"][key]["eventTypeProbabilities"], dict(sampled[scope].event_type_probabilities))

    def test_same_seed_reproduces_path_and_new_seeds_vary_rates_and_types(self):
        first = demo.run_demo(self.profile, seed=7)
        self.assertEqual(first, demo.run_demo(self.profile, seed=7))
        second = demo.run_demo(self.profile, seed=8)
        for key in ("campaignDependent", "exogenous"):
            self.assertNotEqual(first["parameters"][key]["eventsPerWeek"], second["parameters"][key]["eventsPerWeek"])
            self.assertNotEqual(first["parameters"][key]["eventTypeProbabilities"], second["parameters"][key]["eventTypeProbabilities"])

    def test_explicit_point_mode_retains_mean_configuration_without_posterior_draws(self):
        with patch.object(EventRateModel, "sample_parameters", side_effect=AssertionError("Unexpected posterior draw")):
            result = demo.run_demo(self.profile, parameter_mode="point")
        self.assertEqual(result["parameterMode"], "point")
        self.assertEqual(result["parameters"]["campaignDependent"]["eventsPerWeek"], 1.025)
        self.assertEqual(result["parameters"]["exogenous"]["eventsPerWeek"], 1.375)

    def test_mean_only_configuration_needs_explicit_point_mode(self):
        configuration = self.profile["demoConfiguration"]
        with self.assertRaisesRegex(ValueError, "full fitted profile"):
            demo.run_demo(configuration)
        self.assertEqual(demo.run_demo(configuration, parameter_mode="point")["parameterMode"], "point")

    def test_posterior_rate_and_total_request_variance_match_hierarchical_model(self):
        # 20 weeks: mean = 20 * 1.025 = 20.5, variance = 20.5 + 400 * .05125 = 41.
        # Keeping the rate fixed at its mean would give variance 20.5 instead.
        model = EventRateModel(20., 20, {"statement": 20}, ("statement",),
                               EventParameterScope.CAMPAIGN_DEPENDENT, 10.)
        rng = random.Random(20261209)
        rates, totals = [], []
        for _ in range(12_000):
            params = model.sample_parameters(rng)
            rates.append(params.events_per_week)
            totals.append(SampledEventParameters(20 * params.events_per_week, {"statement": 1.}).sample_event_count(rng))
        self.assertAlmostEqual(statistics.mean(rates), 1.025, delta=.01)
        self.assertAlmostEqual(statistics.pvariance(rates), .05125, delta=.004)
        self.assertAlmostEqual(statistics.mean(totals), 20.5, delta=.3)
        self.assertAlmostEqual(statistics.pvariance(totals), 41., delta=3.)

    def test_cli_exposes_default_and_explicit_comparison_mode(self):
        root = Path(__file__).resolve().parents[2]
        for mode in ("posterior", "point"):
            command = [sys.executable, "-m", "scripts.trajectories.event_demo", "--json", "--weeks", "2"]
            if mode == "point":
                command += ["--parameter-mode", mode]
            child = subprocess.run(command, cwd=root, text=True, capture_output=True)
            self.assertEqual(child.returncode, 0, child.stderr)
            output = json.loads(child.stdout)
            self.assertEqual(output["parameterMode"], mode)
            self.assertEqual(output["weeks"], 2)


if __name__ == "__main__":
    unittest.main()
