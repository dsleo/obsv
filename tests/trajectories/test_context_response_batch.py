import copy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.trajectories.build_context_response_batch import build, validate_independent_controls
from scripts.trajectories.build_impact_precompute import build_precompute_artifact
from scripts.trajectories.obsv_runtime import _validate_precompute_artifact, lookup_event_impacts
from scripts.trajectories.opinion_scenario import _adapted_event_from_dict
from scripts.trajectories.scenario_sensitivity_2027 import load_path
from scripts.trajectories.prepare_context_study import prepare

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "data/trajectories/impact-library/response-context-debate-2042-study-2026-12-16.json"
PATH = ROOT / "data/trajectories/runs/fr-2027-context-pilot-path-2026-12-16/path-2042.json.gz"


class ContextResponseBatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.study = json.loads(STUDY.read_text())
        self.study["sampleSize"] = 3
        self.study_path = self.root / "study.json"
        self.study_path.write_text(json.dumps(self.study, ensure_ascii=False))
        self.path_record, _ = load_path(PATH)
        choices = [key for key in self.path_record["baseline"]["shares"] if key != "other"]
        control = self.study["controls"][1]
        rows = []
        for i in range(3):
            without = {key: float(key == choices[i]) for key in choices}
            with_event = {key: float(key == choices[(i + 1) % len(choices)]) for key in choices}
            rows.append({"personaId": f"private-{i}", "ifNoEvent": without, "ifEvent": with_event})
        captures = [{"user": json.dumps({"evenement": {"titre": control["title"], "description": control["description"]}}), "rawResponses": copy.deepcopy(rows)}]
        self.records = [{"type": "study", "study": self.study, "createdAt": "2026-12-17T00:00:00Z", "sourceHashes": {}},
                        *[{"type": "call", "controlId": control["id"], "repetition": i, "captures": captures, "normalized": copy.deepcopy(rows)} for i in range(2)],
                        {"type": "complete", "completedAt": "2026-12-17T01:00:00Z"}]
        self.private_path = self.root / "private.jsonl"
        self.write_records()
        self.summary = {"studySha256": sha256(self.study_path.read_bytes()).hexdigest(), "privateRecordSha256": "fixture",
                        "resolvedModels": ["fixture"], "independentAA": [], "normalization": {}}

    def tearDown(self):
        self.temp.cleanup()

    def write_records(self):
        self.private_path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in self.records) + "\n")

    def build(self):
        with patch("scripts.trajectories.build_context_response_batch.summarize", return_value=self.summary), \
             patch("scripts.trajectories.build_context_response_batch.validate_independent_controls"):
            return build(self.private_path, self.study_path, PATH, "context-debate-2042")

    def test_collected_context_builds_only_exact_compatible_cell(self):
        batch = self.build()
        self.assertNotIn("private-", json.dumps(batch))
        artifact = build_precompute_artifact(batch, bootstrap_replicates=10)
        _validate_precompute_artifact(artifact)
        event = next(_adapted_event_from_dict(row) for row in self.path_record["eventPath"] if row["occurrenceId"] == self.study["controls"][1]["eventContext"]["occurrenceId"])
        resolved = lookup_event_impacts([event], tuple(self.path_record["baseline"]["shares"]), precompute_artifact=artifact,
                                        choice_universe_version=self.path_record["choiceUniverseVersion"])
        self.assertEqual(resolved[event.occurrence_id]["caseId"], "context-debate-2042")
        altered = replace(event, actors=tuple(reversed(event.actors)))
        unmatched = lookup_event_impacts([altered], tuple(self.path_record["baseline"]["shares"]), precompute_artifact=artifact,
                                         choice_universe_version=self.path_record["choiceUniverseVersion"])
        self.assertEqual(unmatched[event.occurrence_id]["status"], "impact_unavailable")
        self.assertFalse(artifact["coverage"]["runtimeReady"])

    def test_prompt_substitution_and_changed_study_are_rejected(self):
        self.records[1]["captures"][0]["user"] = json.dumps({"evenement": {"titre": "wrong", "description": "wrong"}})
        self.write_records()
        with self.assertRaisesRegex(ValueError, "captured event prompt"):
            self.build()
        self.study_path.write_text("{}")
        with self.assertRaisesRegex(ValueError, "frozen study"):
            self.build()

    def test_tampered_normalized_response_is_rejected(self):
        self.records[1]["normalized"][0]["ifEvent"]["philippe"] = 0.9
        self.write_records()
        with self.assertRaisesRegex(ValueError, "normalized response does not match"):
            self.build()

    def test_prepare_freezes_path_context_and_requires_explicit_review(self):
        event = self.study["controls"][1]["eventContext"]["occurrenceId"]
        narrative = "Hypothetical campaign event with explicitly named participants. " * 3
        study = prepare(PATH, event, narrative=narrative, reviewer="reviewer", rationale="The narrative was checked against the selected structured event.",
                        as_of="2026-12-16", target_choice="philippe", study_id="fixture", reviewed_at="2026-12-16T12:00:00Z")
        context = study["controls"][1]["eventContext"]
        self.assertEqual(context["occurrenceId"], event)
        self.assertIn(event, study["controls"][1]["description"])
        with self.assertRaisesRegex(ValueError, "named reviewer"):
            prepare(PATH, event, narrative=narrative, reviewer="", rationale="The narrative was checked against the selected structured event.",
                    as_of="2026-12-16", target_choice="philippe", study_id="fixture")

    def test_independent_controls_reject_copied_response_or_forged_summary(self):
        study = {"sampleSize": 1, "repetitions": 1, "controls": [{"id": "aa", "kind": "independent_aa"}]}
        def call(copy_number, response_id):
            return {"type": "call", "kind": "independent_aa", "controlId": "aa", "repetition": 0, "copy": copy_number,
                    "captures": [{"user": "prompt", "system": "system", "diagnostics": {"responseId": response_id}}],
                    "normalized": [{"personaId": "p", "ifNoEvent": {"a": 1.0}}]}
        records = [call(0, "one"), call(1, "two")]
        summary = {"independentAA": [{"controlId": "aa", "repetition": 0, "pairs": 1, "identicalPairs": 1, "meanTotalVariation": 0}]}
        validate_independent_controls(records, study, summary)
        records[1]["captures"][0]["diagnostics"]["responseId"] = "one"
        with self.assertRaisesRegex(ValueError, "distinct response IDs"):
            validate_independent_controls(records, study, summary)
        records[1]["captures"][0]["diagnostics"]["responseId"] = "two"
        summary["independentAA"][0]["identicalPairs"] = 0
        with self.assertRaisesRegex(ValueError, "summary does not match"):
            validate_independent_controls(records, study, summary)


if __name__ == "__main__":
    unittest.main()
