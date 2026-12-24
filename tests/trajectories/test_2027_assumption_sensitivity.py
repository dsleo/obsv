import copy
from pathlib import Path
import unittest

from scripts.trajectories.opinion_scenario import replay_run_record
from scripts.trajectories.scenario_sensitivity_2027 import apply_assumptions, load_path, template_for_path


class AssumptionSensitivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        path = root / "data/trajectories/runs/fr-2027-incomplete-diagnostic-2026-12-16/path-2027.json.gz"
        cls.record, cls.path_hash = load_path(path)

    def config(self):
        result = template_for_path(self.record, self.path_hash)
        event = result["availableEvents"][0]
        source, destination = event["activeRosterAfter"][:2]
        delta = {choice: 0.0 for choice in result["choices"]}
        delta[source], delta[destination] = -0.0001, 0.0001
        result["assumptions"] = [{"occurrenceId": event["occurrenceId"], "basis": "Illustrative analyst sensitivity for a fictional effect.", "delta": delta}]
        return result

    def test_explicit_scenario_replays_and_keeps_unavailable_visible(self):
        result = apply_assumptions(self.record, self.path_hash, self.config())
        self.assertEqual(result["status"], "incomplete_assumption_sensitivity")
        self.assertGreater(result["unavailableImpactCount"], 0)
        comparison = result["comparison"]
        selected, zero = comparison["selectedScenario"], comparison["zeroPersuasionScenario"]
        self.assertEqual(selected["comparisonInvariant"]["eventPathHash"], zero["comparisonInvariant"]["eventPathHash"])
        self.assertIn("assumed_aggregate_impact", [row["response"]["status"] for row in selected["eventTrace"]])
        assumed = next(row for row in selected["eventTrace"] if row["response"]["status"] == "assumed_aggregate_impact")
        contribution = next(row for row in comparison["eventImpactContributions"] if row["occurrenceId"] == assumed["occurrenceId"])
        self.assertIn("analyst_assumed", contribution["sourceType"])
        self.assertEqual(replay_run_record(selected)["recordHash"], selected["recordHash"])

    def test_unlisted_zero_is_explicit_and_never_acts_as_evidence(self):
        config = self.config(); config["assumeUnlistedZero"] = True
        result = apply_assumptions(self.record, self.path_hash, config)
        self.assertEqual(result["unavailableImpactCount"], 0)
        self.assertFalse(result["releaseReady"])

    def test_rejects_mismatched_paths_and_infeasible_changes(self):
        config = self.config()
        with self.assertRaisesRegex(ValueError, "match this frozen path"):
            apply_assumptions(self.record, "different", config)
        bad = copy.deepcopy(config)
        first = bad["assumptions"][0]["delta"]
        first[next(iter(first))] = 9
        with self.assertRaises(ValueError):
            apply_assumptions(self.record, self.path_hash, bad)


if __name__ == "__main__":
    unittest.main()
