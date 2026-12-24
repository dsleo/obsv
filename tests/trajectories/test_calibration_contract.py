"""Regressions for the historical-calibration audit's executable contracts."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.trajectories.campaign_options import campaign_options
from scripts.trajectories.event_demo import _valid_events, run_demo, load_configuration
from scripts.trajectories.event_priors import SampledEventParameters
from scripts.trajectories.historical_parameter_fit import build_report, _legal_transition_fit, START, END
from scripts.trajectories.historical_selection import select_occurrences
from scripts.trajectories.ontology import CampaignState, apply_event, build_event
from scripts.trajectories.sequential_events import simulate_campaign_week
from scripts.trajectories import calibrate_france_2017 as runner
from scripts.trajectories import historical_count_fit as count_fit

EVENTS = runner.EVENTS


class CampaignOptionContractTests(unittest.TestCase):
    def test_both_withdrawal_directions_and_every_offered_option_is_applicable(self):
        state = CampaignState.initial({"ada": "active", "benoit": "active", "chloe": "standby"})
        options = _valid_events(state, 0)
        interviews = [event for event in options if str(event.event_type) == "campaign_interview"]
        self.assertEqual(len(interviews), 1)
        self.assertEqual(interviews[0].actors, ("ada", "benoit"))
        after_interview = apply_event(state, interviews[0])
        after_withdrawal = apply_event(after_interview, build_event(
            "withdrawal", actors=("ada",), occurrence_id="withdraw-after-interview",
            generation_key="withdraw-after-interview", week_index=0,
        ))
        self.assertFalse(any(str(event.event_type) == "campaign_interview"
                             for event in _valid_events(after_withdrawal, 0)))
        pairs = {(e.actors, e.targets) for e in options if str(e.event_type) == "withdrawal_with_endorsement"}
        self.assertEqual(pairs, {(("ada",), ("benoit",)), (("benoit",), ("ada",))})
        for event in options:
            apply_event(state, event)
        endorsed = apply_event(state, build_event("endorsement", actors=("ada",), targets=("benoit",),
            occurrence_id="prior", generation_key="prior", week_index=0))
        for event in _valid_events(endorsed, 1):
            self.assertFalse(str(event.event_type) == "withdrawal_with_endorsement" and event.actors == ("ada",))
            apply_event(endorsed, event)

    def test_previously_crashing_seed_paths_complete_with_request_partition(self):
        profile = load_configuration()["campaignDependent"]
        params = SampledEventParameters(profile["eventsPerWeek"], profile["eventTypeProbabilities"])
        for seed in (8, 20, 45, 47, 49):
            state = CampaignState.initial({"ada": "active", "benoit": "active", "chloe": "standby"})
            rng = random.Random(seed)
            for week in range(20):
                outcome = simulate_campaign_week(state, params, _valid_events,
                    lambda _s, _k, choices, r: r.choice(list(choices)), rng, week_index=week)
                state = outcome.state
                self.assertEqual(outcome.requested_count, len(outcome.events) +
                    outcome.unavailable_type_count + outcome.exhausted_slots)

    def test_unavailable_request_slots_are_recorded_without_renormalization(self):
        state = CampaignState.initial({"ada": "active"})
        params = SampledEventParameters(1, {"withdrawal": 1})
        debate = build_event("debate", actors=("ada",), details={"debate_id": "fixture"},
            occurrence_id="debate", generation_key="debate", week_index=0)
        with patch.object(SampledEventParameters, "sample_event_count", return_value=4):
            result = simulate_campaign_week(state, params, lambda _s, _w: [debate],
                lambda *_: self.fail("Unavailable type must not select another type"), random.Random(1), week_index=0)
        self.assertEqual(result.unavailable_type_count, 4)
        self.assertEqual(result.events, ())

    def test_profile_is_loaded_per_call_and_explicit_injection_wins(self):
        profile = json.loads((EVENTS / "benchmark/france-2017-20-week-fitted-parameters.json").read_text())
        profile["demoConfiguration"]["campaignDependent"]["eventsPerWeek"] = 0
        self.assertTrue(all(w["requestedCampaignEvents"] == 0 for w in run_demo(profile, parameter_mode="point")["weeksTrace"]))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "profile.json"
            path.write_text(json.dumps(profile))
            self.assertEqual(load_configuration(path=path)["campaignDependent"]["eventsPerWeek"], 0)
            profile["demoConfiguration"]["campaignDependent"]["eventsPerWeek"] = 3
            path.write_text(json.dumps(profile))
            self.assertEqual(load_configuration(path=path)["campaignDependent"]["eventsPerWeek"], 3)

    def test_imports_do_not_read_generated_profile(self):
        probe = '''from pathlib import Path
original = Path.read_text
def read(self, *args, **kwargs):
    if self.name == "france-2017-20-week-fitted-parameters.json":
        raise FileNotFoundError("missing generated output")
    return original(self, *args, **kwargs)
Path.read_text = read
import scripts.trajectories.calibrate_france_2017
'''
        child = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, cwd=runner.ROOT)
        self.assertEqual(child.returncode, 0, child.stderr)


class HistoricalSelectionContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.events = Path(self.temp.name)
        (self.events / "annotations").mkdir()
        (self.events / "annotations/actors.json").symlink_to(EVENTS / "annotations/actors.json")
        self.payload = json.loads((EVENTS / "annotations/occurrences.json").read_text())

    def save(self):
        (self.events / "annotations/occurrences.json").write_text(json.dumps(self.payload))

    def test_exclusion_changes_rate_and_unreviewed_is_also_excluded(self):
        target = next(r for r in self.payload["occurrences"] if r["occurrenceId"].endswith(":valls-primary-entry"))
        for status in ("excluded", "unreviewed"):
            target["review"]["status"] = status
            self.save()
            report = build_report(events=self.events, output=self.events / "profile.json")
            self.assertEqual(report["observation"]["campaignDependentAnnotations"], 19)
            self.assertEqual(report["demoConfiguration"]["campaignDependent"]["eventsPerWeek"], .975)
            self.assertNotIn(target["occurrenceId"], report["selectedOccurrenceIds"])

    def test_unknown_type_and_duplicate_id_are_rejected(self):
        row = next(r for r in self.payload["occurrences"] if r["occurrenceId"].endswith(":valls-primary-entry"))
        row["mapping"]["eventType"] = "invented"
        self.save()
        with self.assertRaisesRegex(ValueError, "Unknown event type|Observed semantics"):
            select_occurrences(self.events, "fr-presidential-2017", START, END)
        self.payload["occurrences"].append(deepcopy(row))
        self.save()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            select_occurrences(self.events, "fr-presidential-2017", START, END)

    def test_validated_counts_refuse_pending_reviews_and_accept_verified_zero_panel(self):
        self.save()
        with self.assertRaisesRegex(ValueError, "independent occurrence review"):
            select_occurrences(self.events, "fr-presidential-2017", START, END, mode="validated_counts")
        self.payload["occurrences"] = []
        self.save()
        day = date(2017, 1, 1)
        panel = [{"campaignId": "test", "date": day.isoformat(), "completeObservedTotal": 0,
            "panelComplete": True, "independentStatus": "accepted", "sourceReceipts": ["archive:receipt"],
            "policyId": "frozen-policy", "coderId": "one", "secondCoderId": "two", "reviewedZero": True}]
        self.assertEqual(select_occurrences(self.events, "test", day, day, mode="validated_counts", panel=panel), [])
        panel[0]["reviewedZero"] = False
        with self.assertRaisesRegex(ValueError, "Unverified daily"):
            select_occurrences(self.events, "test", day, day, mode="validated_counts", panel=panel)

    def test_same_week_legal_transitions_are_rejected_instead_of_silently_skipped(self):
        rows = [deepcopy(r) for r in self.payload["occurrences"] if r["mapping"].get("threadId") == "fillon-employment-case"]
        rows[1]["occurred"]["startDate"] = rows[0]["occurred"]["startDate"]
        with self.assertRaisesRegex(ValueError, "Unsupported weekly legal transition"):
            _legal_transition_fit(rows)

    def test_deterministic_score_agrees_with_known_poisson_distribution(self):
        self.assertAlmostEqual(count_fit._cdf_crps([1.], 0), 0)
        self.assertAlmostEqual(count_fit._cdf_crps([1.], 3), 3)
        self.assertAlmostEqual(count_fit._cdf_crps([1., 0, 0, 0], 3), 3)
        self.assertAlmostEqual(sum(count_fit._predictive_pmf(20.5, 19)), 1.)
        old = count_fit._cdf_crps(count_fit._poisson_pmf(2), 0)
        self.assertGreater(old, 1.2)
        self.assertLess(old, 1.25)


class CalibrationRunnerContractTests(unittest.TestCase):
    def test_clean_build_changed_input_and_freshness_check(self):
        with tempfile.TemporaryDirectory() as d:
            events = Path(d) / "events"
            for name in runner.INPUTS:
                path = events / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if name == "annotations/occurrences.json":
                    payload = json.loads((EVENTS / name).read_text())
                    next(r for r in payload["occurrences"] if r["occurrenceId"].endswith(":valls-primary-entry"))["review"]["status"] = "excluded"
                    path.write_text(json.dumps(payload))
                else:
                    path.symlink_to(EVENTS / name)
            out = events / "benchmark"
            self.assertFalse((out / "france-2017-20-week-fitted-parameters.json").exists())
            with patch.object(count_fit, "REPLICATES_PER_HOLDOUT", 8), patch.object(count_fit, "FULL_PATH_REPLICATES", 8):
                manifest = runner.run_calibration(events, emission_replicates=2)
            self.assertEqual(len(manifest["selectedOccurrenceIds"]), 48)
            profile = json.loads((out / "france-2017-20-week-fitted-parameters.json").read_text())
            path_report = json.loads((out / "historical-2017-20-week-generator-likelihood.json").read_text())
            self.assertEqual(profile["demoConfiguration"]["campaignDependent"]["eventsPerWeek"], .975)
            self.assertEqual(path_report["fittedDemo"]["campaignDependent"]["eventsPerWeek"], .975)
            self.assertEqual(runner.check_calibration(events), manifest)
            artifact = out / "france-2017-20-week-fitted-parameters.json"
            original = artifact.read_text()
            artifact.write_text(original + " ")
            with self.assertRaisesRegex(ValueError, "Stale calibration output"):
                runner.check_calibration(events)
            artifact.write_text(original)
            (events / "annotations/occurrences.json").write_text(json.dumps({"occurrences": []}))
            with self.assertRaisesRegex(ValueError, "Stale calibration inputs"):
                runner.check_calibration(events)


if __name__ == "__main__":
    unittest.main()
