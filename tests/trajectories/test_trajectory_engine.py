import unittest
import json
from pathlib import Path
import tempfile

from scripts.trajectories.event_priors import SampledEventParameters
from scripts.trajectories.simulate_pilot import run_pilot
from scripts.trajectories.trajectory_engine import simulate_one_path
from scripts.trajectories.occurrence_records import content_hash


class TrajectoryEngineTests(unittest.TestCase):
    def test_zero_event_path_is_a_fixed_point_in_both_persistence_scenarios(self):
        result = simulate_one_path(
            initial_shares={"a": 0.4, "b": 0.6},
            sampled_events=SampledEventParameters(0.0, {"debate": 1.0}),
            impact_vectors={"debate": ({"a": 0.02, "b": -0.02},)},
            weeks=3,
            seed=5,
        )
        for scenario in ("permanent", "week_only"):
            self.assertEqual(result[scenario][-1], {"a": 0.4, "b": 0.6})
        self.assertEqual(result["eventCount"], 0)

    def test_multiple_events_are_applied_sequentially_in_the_same_week(self):
        result = simulate_one_path(
            initial_shares={"a": 0.5, "b": 0.5},
            sampled_events=SampledEventParameters(4.0, {"debate": 1.0}),
            impact_vectors={"debate": ({"a": 0.01, "b": -0.01},)},
            weeks=1,
            seed=3,
        )
        self.assertGreater(result["eventCount"], 1)
        self.assertGreater(result["permanent"][-1]["a"], 0.5)
        self.assertGreater(result["week_only"][-1]["a"], 0.5)
        self.assertAlmostEqual(sum(result["permanent"][-1].values()), 1.0)
        self.assertAlmostEqual(sum(result["week_only"][-1].values()), 1.0)

    def test_week_only_effects_do_not_carry_to_the_following_week(self):
        result = simulate_one_path(
            initial_shares={"a": 0.5, "b": 0.5},
            sampled_events=SampledEventParameters(1.0, {"debate": 1.0}),
            impact_vectors={"debate": ({"a": 0.1, "b": -0.1},)},
            weeks=2,
            seed=2,
        )
        # This seed produces two events in week 1 and none in week 2.
        self.assertEqual(result["eventsByWeek"], [2, 0])
        self.assertAlmostEqual(result["week_only"][0]["a"], 0.7)
        self.assertAlmostEqual(result["week_only"][0]["b"], 0.3)
        self.assertEqual(result["week_only"][1], {"a": 0.5, "b": 0.5})
        self.assertAlmostEqual(result["permanent"][1]["a"], 0.7)
        self.assertAlmostEqual(result["permanent"][1]["b"], 0.3)

    def test_pilot_runner_joins_versioned_event_impact_and_baseline_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "data/generated/analyses").mkdir(parents=True)
            (root / "data/trajectories").mkdir(parents=True)
            snapshot = {
                "generatedAt": "2026-12-01T00:00:00Z",
                "dataHash": "snapshot-hash",
                "events": [{"id": "e1", "occurredAt": "2026-11-30T00:00:00Z"}],
            }
            event_rate = {
                "parameters": {
                    "schemaVersion": 3,
                    "campaignWeeks": 10,
                    "totalOccurrences": 1,
                    "eventTypeCounts": {"debate": 1},
                    "eventTypes": ["debate"],
                },
                "status": "pilot",
                "source": {"dataHash": "snapshot-hash"},
                "identity": {"groupingHash": "grouping-hash"},
            }
            policy = {"windowStart": "2026-09-01", "windowEnd": "2026-11-30"}
            event_rate["source"]["observationPolicyHash"] = content_hash(policy)
            impacts = {
                "status": "exploratory_not_calibrated",
                "source": {"contrastCount": 1, "snapshotDataHash": "snapshot-hash"},
                "identity": {"groupingHash": "grouping-hash"},
                "cells": {"debate": {"occurrenceImpactVectors": [
                    {"occurrenceId": "s1", "delta": {"a": 0.02, "b": -0.03, "abstention": 0.01}}
                ]}},
            }
            analysis = {
                "contrasts": {"global_1": {
                    "candidateLevels": {
                        "a": {"before": 0.4}, "b": {"before": 0.5}, "abstention": {"before": 0.1}
                    },
                    "evidenceGrade": "unvalidated_llm_directional_hypothesis",
                    "matchedCount": 10, "sampledCount": 4,
                }}
            }
            (root / "data/generated/snapshot.json").write_text(json.dumps(snapshot))
            (root / "data/trajectories/current-event-rate-pilot.json").write_text(json.dumps(event_rate))
            (root / "data/trajectories/obsv-impact-grid-exploratory.json").write_text(json.dumps(impacts))
            (root / "data/trajectories/feed-observation-policy.json").write_text(json.dumps(policy))
            (root / "data/generated/analyses/e1.json").write_text(json.dumps(analysis))

            result = run_pilot(path_count=2, weeks=2, seed=3, root=root)
            self.assertEqual(result["weeklySummary"]["no_effect"][-1]["shares"]["a"]["mean"], 0.4)
            self.assertFalse(result["forecastReady"])
            self.assertTrue(result["realismDiagnostics"]["allCategoryMeansIncreaseAbstention"])
            self.assertAlmostEqual(result["realismDiagnostics"]["expectedWeeklyDeltaBeforeClipping"]["abstention"], 0.0015)
            for field in ("source", "identity"):
                broken = json.loads(json.dumps(impacts))
                broken[field]["snapshotDataHash" if field == "source" else "groupingHash"] = "stale"
                (root / "data/trajectories/obsv-impact-grid-exploratory.json").write_text(json.dumps(broken))
                with self.assertRaises(ValueError):
                    run_pilot(path_count=1, weeks=1, root=root)
            (root / "data/trajectories/obsv-impact-grid-exploratory.json").write_text(json.dumps(impacts))
            policy["windowEnd"] = "2026-12-01"
            (root / "data/trajectories/feed-observation-policy.json").write_text(json.dumps(policy))
            with self.assertRaisesRegex(ValueError, "observation policy"):
                run_pilot(path_count=1, weeks=1, root=root)

        self.assertEqual(result["status"], "mechanics_demo_not_forecast")
        self.assertEqual(result["pathCount"], 2)
        self.assertEqual(result["weeks"], 2)
        self.assertEqual(len(result["pathFinals"]), 2)
        self.assertEqual(result["sources"]["baseline"]["eventId"], "e1")


if __name__ == "__main__":
    unittest.main()
