import copy
import unittest
from unittest.mock import patch
from scripts.trajectories.evaluate_opinion_impacts import _evaluate_case


class EvaluationContextGateTests(unittest.TestCase):
    def setUp(self):
        poll = {"pollId": "base", "pollster": "p", "source": "source", "shareBasis": "registered_voters",
                "choiceUniverseVersion": "u", "fieldStart": "2026-12-20", "fieldEnd": "2026-12-21"}
        event = {"weekIndex": 0, "subjectId": None, "actors": ["a"], "targets": ["b"], "activeRosterBefore": ["a", "b"], "activeRosterAfter": ["a", "b"], "eventDate": "2026-12-22"}
        response = {"status": "selected_hierarchical_impact", "impactIntensity": "high", "dataCutoff": "2026-12-15"}
        selected = {"zeroPersuasionComparison": False, "comparisonInvariant": {"baselineHash": "b", "eventPathHash": "p"},
                    "baseline": {"activeCandidates": ["a", "b"], "metadata": {"asOf": "2026-12-20"}},
                    "eventPath": [event], "eventTrace": [{**event, "response": response}]}
        zero = {"zeroPersuasionComparison": True, "comparisonInvariant": selected["comparisonInvariant"]}
        self.case = {"caseId": "c", "campaignId": "campaign", "split": "held_out", "scenarioPredictionDate": "2026-12-23",
                     "baselinePoll": poll, "followupPoll": {**poll, "pollId": "follow", "fieldStart": "2026-12-25", "fieldEnd": "2026-12-26"},
                     "scenarioComparison": {"selectedScenario": selected, "zeroPersuasionScenario": zero}}

    def evaluate(self):
        with patch("scripts.trajectories.evaluate_opinion_impacts.replay_run_record", side_effect=lambda x: x):
            return _evaluate_case(self.case, tolerance=1e-8)

    def test_unavailable_path_cannot_be_scored(self):
        trace = self.case["scenarioComparison"]["selectedScenario"]["eventTrace"]
        trace.append({"response": {"status": "impact_unavailable"}})
        self.assertIn("unavailable_impacts_make_held_out_path_incomplete", self.evaluate()["blockers"])

    def test_comparators_cannot_use_different_valid_other_assumptions(self):
        self.case["scenarioComparison"]["zeroPersuasionScenario"]["validOtherFraction"] = 0.1
        self.assertIn("selected_and_zero_runs_use_different_valid_other_assumptions", self.evaluate()["blockers"])

    def test_old_unbound_hierarchical_record_cannot_be_scored(self):
        self.assertIn("impact_lacks_matching_reviewed_event_context", self.evaluate()["blockers"])

    def test_context_review_must_precede_baseline(self):
        response = self.case["scenarioComparison"]["selectedScenario"]["eventTrace"][0]["response"]
        response["contextBinding"] = {"weekIndex": 0, "eventDate": "2026-12-22", "subjectId": None, "matchPolicy": "exact_event_context", "actors": ["a"], "targets": ["b"], "eventDetails": {},
            "reviewer": "reviewer", "reviewedAt": "2026-12-20T08:00:00Z", "rationale": "Scenario specifically identifies both actors."}
        response["matchReviewedAt"] = "2026-12-20T08:00:00Z"
        response["matchReviewer"] = "reviewer"
        self.assertIn("impact_context_or_analogue_review_was_not_frozen_by_baseline_fieldwork_start", self.evaluate()["blockers"])

    def test_context_review_timestamp_cannot_be_substituted(self):
        response = self.case["scenarioComparison"]["selectedScenario"]["eventTrace"][0]["response"]
        response["contextBinding"] = {"weekIndex": 0, "eventDate": "2026-12-22", "subjectId": None, "matchPolicy": "exact_event_context", "actors": ["a"], "targets": ["b"], "eventDetails": {},
            "reviewer": "reviewer", "reviewedAt": "2026-12-20T08:00:00Z", "rationale": "Scenario specifically identifies both actors."}
        response["matchReviewedAt"] = "2026-12-14T08:00:00Z"
        response["matchReviewer"] = "reviewer"
        self.assertIn("impact_context_review_provenance_mismatch", self.evaluate()["blockers"])

    def test_context_review_is_checked_in_paris_time(self):
        response = self.case["scenarioComparison"]["selectedScenario"]["eventTrace"][0]["response"]
        response["contextBinding"] = {"weekIndex": 0, "eventDate": "2026-12-22", "subjectId": None,
            "matchPolicy": "exact_event_context", "actors": ["a"], "targets": ["b"], "eventDetails": {},
            "reviewer": "reviewer", "reviewedAt": "2026-12-19T23:30:00Z", "rationale": "Scenario specifically identifies both actors."}
        response["matchReviewedAt"] = "2026-12-19T23:30:00Z"
        response["matchReviewer"] = "reviewer"
        self.assertIn("impact_context_or_analogue_review_was_not_frozen_by_baseline_fieldwork_start", self.evaluate()["blockers"])

    def test_identity_control_alone_is_not_an_impact_score(self):
        self.case["scenarioComparison"]["selectedScenario"]["eventTrace"][0]["response"]["impactIntensity"] = "zero"
        self.assertIn("no_precomputed_ordinary_impact_was_applied", self.evaluate()["blockers"])

    def test_legacy_record_without_exact_or_reviewed_match_cannot_be_scored(self):
        response = self.case["scenarioComparison"]["selectedScenario"]["eventTrace"][0]["response"]
        response["status"] = "selected_obsv_case"
        self.assertIn("legacy_impact_lacks_reviewed_match", self.evaluate()["blockers"])

    def test_zero_intensity_legacy_control_is_not_a_scored_impact(self):
        event = self.case["scenarioComparison"]["selectedScenario"]["eventTrace"][0]
        event["impactIntensity"] = "zero"
        event["response"] = {"status": "selected_obsv_case", "dataCutoff": "2026-12-15"}
        self.assertIn("no_precomputed_ordinary_impact_was_applied", self.evaluate()["blockers"])


if __name__ == "__main__": unittest.main()
