import unittest
import json
from pathlib import Path
from scripts.trajectories.summarize_actor_target_controls import average_by_persona, compare_contrasts, repeated_call_diagnostic


class ActorTargetControlTests(unittest.TestCase):
    def test_study_factorial_changes_only_actor_and_target_names(self):
        root = Path(__file__).resolve().parents[2]
        study = json.loads((root / "data/trajectories/impact-library/response-control-actor-target-v1.json").read_text())
        names = {"philippe": "Édouard Philippe", "melenchon": "Jean-Luc Mélenchon", "attal": "Gabriel Attal", "le-pen": "Marine Le Pen"}
        cells = [c for c in study["controls"] if c.get("comparisonGroup") == "debate-actor-target-2x2"]
        self.assertEqual(len({(c["actorChoice"], c["targetChoice"]) for c in cells}), 4)
        templates = {c["description"].replace(names[c["actorChoice"]], "ACTOR").replace(names[c["targetChoice"]], "TARGET") for c in cells}
        self.assertEqual(len(templates), 1)

    def test_matched_persona_comparison_preserves_paired_differences(self):
        left = [{"normalized": [{"personaId": "a", "ifNoEvent": {"x": .5, "y": .5}, "ifEvent": {"x": .6, "y": .4}}, {"personaId": "b", "ifNoEvent": {"x": .5, "y": .5}, "ifEvent": {"x": .5, "y": .5}}]}]
        right = [{"normalized": [{"personaId": "b", "ifNoEvent": {"x": .5, "y": .5}, "ifEvent": {"x": .6, "y": .4}}, {"personaId": "a", "ifNoEvent": {"x": .5, "y": .5}, "ifEvent": {"x": .5, "y": .5}}]}]
        result = compare_contrasts(average_by_persona(left), average_by_persona(right))
        self.assertAlmostEqual(result["meanPersonaContrastDifferenceTV"], .1)
        self.assertAlmostEqual(result["meanDifferenceByChoice"]["x"], 0)
        self.assertEqual(result["matchedPersonas"], 2)

    def test_missing_persona_or_repetition_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Matched samples differ"):
            compare_contrasts({"a": {"x": 1}}, {"b": {"x": 1}})
        with self.assertRaisesRegex(ValueError, "differs across repetitions"):
            average_by_persona([{"normalized": [{"personaId": "a", "ifNoEvent": {"x": 1}, "ifEvent": {"x": 1}}]}, {"normalized": []}])

    def test_repeat_diagnostic_separates_control_drift_and_contrast_change(self):
        left = {"normalized": [{"personaId": "a", "ifNoEvent": {"x": .5, "y": .5}, "ifEvent": {"x": .6, "y": .4}}]}
        right = {"normalized": [{"personaId": "a", "ifNoEvent": {"x": .4, "y": .6}, "ifEvent": {"x": .6, "y": .4}}]}
        result = repeated_call_diagnostic(left, right)
        self.assertAlmostEqual(result["noEventMeanPersonaTV"], .1)
        self.assertAlmostEqual(result["eventMeanPersonaTV"], 0)
        self.assertAlmostEqual(result["contrastMeanPersonaTV"], .1)


if __name__ == "__main__":
    unittest.main()
