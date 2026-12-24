import unittest

from scripts.trajectories.obsv_adapter import build_exploratory_grid


def analysis(event_id, mean_a, mean_b):
    return {
        "eventId": event_id,
        "contrasts": {
            "global_1": {
                "segmentId": "global_1",
                "matchedCount": 2000,
                "sampledCount": 96,
                "evidenceGrade": "unvalidated_llm_directional_hypothesis",
                "candidateEffect": {
                    "a": {"mean": mean_a, "lo": mean_a - 0.1, "hi": mean_a + 0.1},
                    "b": {"mean": mean_b, "lo": mean_b - 0.1, "hi": mean_b + 0.1},
                    "abstention": {"mean": 0.0, "lo": -0.1, "hi": 0.1},
                },
            },
            "segment_a": {"candidateEffect": {"a": {"mean": 999}, "b": {"mean": -999}}},
        },
    }


class ObsvAdapterTests(unittest.TestCase):
    def test_averages_explicit_occurrences_and_uses_global_vectors_only(self):
        snapshot = {
            "generatedAt": "2026-12-01T00:00:00Z",
            "dataHash": "hash",
            "events": [
                {"id": "e1", "storyId": "s1", "occurrenceId": "o1", "category": "debate", "occurredAt": "2026-01-01", "title": "A"},
                {"id": "e2", "storyId": "s1", "occurrenceId": "o1", "category": "debate", "occurredAt": "2026-01-01", "title": "B"},
                {"id": "e3", "storyId": "s2", "category": "debate", "occurredAt": "2026-01-03", "title": "C"},
                {"id": "e4", "storyId": "s3", "category": "judicial", "occurredAt": "2026-01-04", "title": "D"},
            ],
        }
        result = build_exploratory_grid(
            snapshot,
            [analysis("e1", 0.10, -0.10), analysis("e2", 0.30, -0.30),
             analysis("e3", -0.02, 0.02), analysis("e4", 0.04, -0.04)],
            bootstrap_replicates=50,
            seed=7,
        )
        cell = result["cells"]["debate"]
        self.assertEqual(cell["occurrenceCount"], 2)
        self.assertEqual(cell["sourceRowCount"], 3)
        self.assertAlmostEqual(cell["meanDelta"]["a"], 0.09)
        self.assertAlmostEqual(cell["meanDelta"]["b"], -0.09)
        self.assertEqual(len(cell["occurrenceImpactVectors"]), 2)
        self.assertTrue(all(abs(sum(row["delta"].values())) < 1e-10 for row in cell["occurrenceImpactVectors"]))
        self.assertEqual(cell["status"], "exploratory")
        self.assertEqual(result["cells"]["judicial"]["status"], "sparse_single_occurrence")
        self.assertIn("lo/hi intervals are not sampled", result["uncertaintyNote"])
        # A fake large segment effect must not enter the global grid.
        self.assertLess(abs(cell["meanDelta"]["a"]), 1)

    def test_rejects_non_zero_sum_global_candidate_vector(self):
        snapshot = {"events": [{"id": "e1", "storyId": "s1", "category": "debate", "occurredAt": "2026-01-01"}]}
        with self.assertRaises(ValueError):
            build_exploratory_grid(snapshot, [analysis("e1", 0.1, -0.05)], bootstrap_replicates=5)

    def test_rejects_inconsistent_candidate_universe_in_category(self):
        snapshot = {
            "events": [
                {"id": "e1", "storyId": "s1", "category": "debate", "occurredAt": "2026-01-01"},
                {"id": "e2", "storyId": "s2", "category": "debate", "occurredAt": "2026-01-01"},
            ]
        }
        second = analysis("e2", 0.1, -0.1)
        second["contrasts"]["global_1"]["candidateEffect"] = {
            "a": {"mean": 0.1}, "c": {"mean": -0.1}, "abstention": {"mean": 0.0}
        }
        with self.assertRaises(ValueError):
            build_exploratory_grid(
                snapshot, [analysis("e1", 0.1, -0.1), second], bootstrap_replicates=5
            )

    def test_excludes_story_shared_across_raw_categories(self):
        snapshot = {
            "events": [
                {"id": "e1", "storyId": "s1", "category": "context:security", "occurredAt": "2026-01-01"},
                {"id": "e2", "storyId": "s1", "category": "context:justice", "occurredAt": "2026-01-01"},
                {"id": "e3", "storyId": "s2", "category": "context:security", "occurredAt": "2026-01-01"},
            ]
        }
        result = build_exploratory_grid(
            snapshot,
            [analysis("e1", 0.2, -0.2), analysis("e2", 0.2, -0.2), analysis("e3", -0.1, 0.1)],
            bootstrap_replicates=5,
        )
        self.assertEqual(result["excludedIdentityEventIds"], ["e1", "e2"])
        self.assertEqual(result["identity"]["exclusions"][0]["reason"], "repeated_story_requires_occurrence_coding")
        self.assertEqual(result["cells"]["context:security"]["sourceRowCount"], 1)
        self.assertNotIn("context:justice", result["cells"])
        self.assertIn("temporal dependence is ignored", result["uncertaintyNote"])


if __name__ == "__main__":
    unittest.main()
