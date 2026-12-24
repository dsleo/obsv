import copy
import unittest

from scripts.trajectories.build_impact_precompute import build_precompute_artifact
from scripts.trajectories.monotonic_response import _bounded_isotonic
from scripts.trajectories.obsv_runtime import _validate_precompute_artifact
from tests.trajectories.test_build_impact_precompute import _batch


def matched_batch():
    batch = _batch()
    choices = batch["metadata"]["choiceIds"]
    batch["metadata"]["seeds"] = [0, 1]
    core = batch["cases"][0]
    batch["cases"] = []
    baseline = {key: (0.5 if key in choices[:2] else 0.0) for key in choices}
    for level, amount in zip(("ordinary", "high", "extreme"), (0.01, 0.04, 0.02)):
        case = copy.deepcopy(core)
        case.update(caseId=f"statement-{level}-illustrative-v1", comparisonGroup="statement",
                    intensityDimension="public_awareness", matchedStimulusCore="Fixed hypothetical event",
                    stimulusEffectiveDate="2027-02-01")
        event = dict(baseline)
        event[choices[0]] += amount
        event[choices[1]] -= amount
        sample = {"sampleUnitId": "p1", "seed": 0, "weight": 1, "inputBaseline": baseline,
                  "controlVector": baseline, "eventVector": event,
                  "repetitionSamples": [{"seed": seed, "controlVector": baseline, "eventVector": event}
                                        for seed in (0, 1)]}
        case["samples"] = [sample]
        case["segmentEstimates"] = [{"segmentId": "age_18_24", "name": "18–24",
                                     "filter": {"all": ["age.18_24"], "any": [], "none": []},
                                     "matchedCount": 10, "samples": [copy.deepcopy(sample)]}]
        batch["cases"].append(case)
    return batch


class MonotonicResponseTests(unittest.TestCase):
    def test_bounded_fit_and_zero_direction(self):
        self.assertEqual(_bounded_isotonic([0.0, 0.04, 0.02], [0, 1, 1]), [0, 0.03, 0.03])
        fit = _bounded_isotonic([0.04, 0.0, 0.02], [1, 0, 1])
        self.assertEqual(fit, [0, 0, 0.02])

    def test_optional_adjustment_retains_raw_and_segment_results(self):
        batch = matched_batch()
        raw = build_precompute_artifact(batch, bootstrap_replicates=10)
        adjusted = build_precompute_artifact(batch, bootstrap_replicates=10, monotonic=True)
        _validate_precompute_artifact(adjusted)
        self.assertNotEqual(raw["artifactVersion"], adjusted["artifactVersion"])
        rows = {r["intensity"]: r for r in adjusted["cases"] if r.get("eventType") == "statement"}
        self.assertAlmostEqual(rows["high"]["monotonicAdjustment"]["constrainedMagnitude"], 0.03)
        self.assertAlmostEqual(rows["extreme"]["monotonicAdjustment"]["constrainedMagnitude"], 0.03)
        self.assertAlmostEqual(rows["high"]["monotonicAdjustment"]["rawMagnitude"], 0.04)
        self.assertIn("rawMeanDelta", rows["high"])
        self.assertIn("rawPairedContrasts", rows["high"])
        self.assertAlmostEqual(rows["high"]["segmentEstimates"][0]["monotonicAdjustment"]["constrainedMagnitude"], 0.03)
        self.assertEqual(len(rows["high"]["repetitionDiagnostics"]["runMeanDeltas"]), 2)
        self.assertIn("matchedControlDiagnostics", rows["high"])
        for row in rows["high"]["pairedContrasts"]:
            self.assertAlmostEqual(sum(row["eventVector"].values()), 1)
            self.assertTrue(all(0 <= v <= 1 for v in row["eventVector"].values()))

    def test_rejects_mismatched_inputs_and_corrupt_repetitions(self):
        batch = matched_batch()
        batch["cases"][1]["matchedStimulusCore"] = "Different event"
        with self.assertRaisesRegex(ValueError, "unmatched stimulus"):
            build_precompute_artifact(batch, bootstrap_replicates=10)
        batch = matched_batch()
        batch["cases"][1]["samples"][0]["repetitionSamples"].pop()
        with self.assertRaisesRegex(ValueError, "every declared repetition"):
            build_precompute_artifact(batch, bootstrap_replicates=10)
        batch = matched_batch()
        batch["cases"][1]["samples"][0]["sampleUnitId"] = "different"
        with self.assertRaisesRegex(ValueError, "persona samples differ"):
            build_precompute_artifact(batch, bootstrap_replicates=10, monotonic=True)

    def test_runtime_rejects_nonmonotonic_adjusted_segment(self):
        artifact = build_precompute_artifact(matched_batch(), bootstrap_replicates=10, monotonic=True)
        high = next(row for row in artifact["cases"] if row["eventType"] == "statement" and row["intensity"] == "high")
        segment = high["segmentEstimates"][0]
        segment["meanDelta"] = {key: value * 2 for key, value in segment["meanDelta"].items()}
        for pair in segment["pairedContrasts"]:
            pair["delta"] = {key: value * 2 for key, value in pair["delta"].items()}
            pair["eventVector"] = {key: pair["controlVector"][key] + pair["delta"][key] for key in pair["delta"]}
        with self.assertRaisesRegex(ValueError, "nonmonotonic"):
            _validate_precompute_artifact(artifact)

    def test_runtime_rejects_segment_mean_disconnected_from_pairs(self):
        artifact = build_precompute_artifact(matched_batch(), bootstrap_replicates=10)
        high = next(row for row in artifact["cases"] if row["eventType"] == "statement" and row["intensity"] == "high")
        segment = high["segmentEstimates"][0]
        segment["meanDelta"] = {key: value * 2 for key, value in segment["meanDelta"].items()}
        with self.assertRaisesRegex(ValueError, "segment meanDelta does not match"):
            _validate_precompute_artifact(artifact)

    def test_matched_levels_cannot_mix_reviewed_actor_contexts(self):
        batch = matched_batch()
        for index, cell in enumerate(batch["cases"]):
            cell["contextBinding"] = {"weekIndex": 0, "eventDate": None, "subjectId": None, "matchPolicy": "exact_event_context", "actors": ["a" if index != 1 else "b"],
                "targets": [], "eventDetails": {}, "reviewer": "reviewer", "reviewedAt": "2026-01-01T00:00:00Z",
                "rationale": "Scenario specifically identifies its actor."}
        with self.assertRaisesRegex(ValueError, "unmatched stimulus"):
            build_precompute_artifact(batch, bootstrap_replicates=10, monotonic=True)


if __name__ == "__main__":
    unittest.main()
