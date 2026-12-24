"""Exercise the complete prospective gate with synthetic, reproducible fixtures."""
import copy
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_build_impact_precompute import _batch
from scripts.trajectories.build_impact_precompute import build_precompute_artifact
from scripts.trajectories.event_threads import ThreadedCampaignState
from scripts.trajectories.ontology import CampaignState, build_event
from scripts.trajectories.opinion_baseline import from_registered_shares
from scripts.trajectories.opinion_scenario import PathInputEvent, adapt_typed_path, compare_scenarios
from scripts.trajectories.obsv_runtime import lookup_event_impacts
from scripts.trajectories.evaluate_opinion_impacts import evaluate_cases, _check_case_freeze
from scripts.trajectories.prospective_poll_preflight import REQUIRED_CODE_FILES, ROOT


class ProspectiveEvaluationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.root_patch = patch("scripts.trajectories.evaluate_opinion_impacts.ROOT", self.root)
        self.root_patch.start()
        batch = _batch()
        sample = batch["cases"][0]["samples"][0]
        sample["eventVector"] = dict(sample["controlVector"])
        sample["eventDestination"] = sample["controlDestination"]
        details = {"claim_id": "claim-1", "statement_kind": "claim"}
        binding = {"matchPolicy": "exact_event_context", "actors": ["candidate_a"], "targets": [],
                   "eventDetails": details, "weekIndex": 0, "eventDate": "2026-12-15", "subjectId": "claim-1",
                   "reviewer": "reviewer", "reviewedAt": "2026-12-10T12:00:00Z",
                   "rationale": "Scenario specifically identifies this actor."}
        batch["contextCases"] = [{**copy.deepcopy(batch["cases"][0]), "caseId": "context-1",
                                  "eventType": "statement", "intensity": "ordinary", "contextBinding": binding}]
        artifact = build_precompute_artifact(batch, bootstrap_replicates=10)
        artifact_file = self.write_json("impact.json", artifact)
        choices = artifact["metadata"]["choiceIds"]
        candidates = [c for c in choices if c not in {"abstention", "other"}]
        shares = {c: 1 / len(choices) for c in choices}
        baseline = from_registered_shares(shares, active_candidates=candidates,
            choice_universe_version=artifact["choiceUniverseVersion"], as_of="2026-12-14")
        state = ThreadedCampaignState(CampaignState.initial({c: "active" for c in candidates}))
        event = build_event("statement", actors=("candidate_a",), occurrence_id="event-1",
                            generation_key="key-1", week_index=0, details=details)
        path = adapt_typed_path(state, "path", [PathInputEvent(event, "campaign_dependent")],
                                event_dates={"event-1": "2026-12-15"})
        impacts = lookup_event_impacts(path, choices, precompute_artifact=artifact,
                                       choice_universe_version=artifact["choiceUniverseVersion"])
        self.assertEqual(impacts["event-1"].get("caseId"), "context-1", (impacts, path[0].to_dict(), binding))
        comparison = compare_scenarios(baseline, path, weeks=1, event_impacts=impacts)
        scenario_file = self.write_json("scenario.json", comparison)
        protocol_file = self.root / "protocol.md"; protocol_file.write_text("Frozen protocol for fixture")
        entries = []
        for name in sorted(REQUIRED_CODE_FILES):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / name).read_bytes())
            entries.append({"path": name, "sha256": self.digest(target)})
        code = self.write_json("code.json", {"schemaVersion": 1, "files": entries})
        poll = {"pollId": "base", "pollster": "p", "source": "source-base", "fieldStart": "2026-12-13",
                "fieldEnd": "2026-12-14", "choiceUniverseVersion": artifact["choiceUniverseVersion"],
                "shareBasis": "registered_voters", "shares": shares}
        follow = {**poll, "pollId": "follow", "source": "source-follow", "fieldStart": "2026-12-18", "fieldEnd": "2026-12-19"}
        def frozen_poll(p):
            return {**{k: p[k] for k in ("pollId", "pollster", "fieldStart", "fieldEnd", "choiceUniverseVersion", "shareBasis")},
                    "sourceReference": p["source"]}
        frozen_at = "2026-12-11T12:00:00Z"
        plan = {"schemaVersion": 1, "purpose": "prospective_held_out_poll_pair",
                "impactArtifact": {"path": "impact.json", "sha256": self.digest(artifact_file),
                                   "dataCutoff": "2026-12-10", "choiceUniverseVersion": artifact["choiceUniverseVersion"]},
                "impactFreeze": {"claimedFrozenAt": frozen_at, "independentReceiptReference": "impact receipt"},
                "protocolFreeze": {"path": "protocol.md", "sha256": self.digest(protocol_file), "claimedFrozenAt": frozen_at, "independentReceiptReference": "protocol receipt"},
                "codeManifest": {"path": "code.json", "sha256": self.digest(code), "claimedFrozenAt": frozen_at, "independentReceiptReference": "code receipt"},
                "baselinePoll": {**frozen_poll(poll), "claimedReleasedAt": "2026-12-14T20:00:00Z"},
                "scenarioFreeze": {"path": "scenario.json", "sha256": self.digest(scenario_file), "claimedFrozenAt": "2026-12-16T12:00:00Z", "independentReceiptReference": "scenario receipt"},
                "followupPoll": frozen_poll(follow)}
        self.case = {"caseId": "case", "campaignId": "campaign", "split": "held_out", "scenarioPredictionDate": "2026-12-16",
                     "baselinePoll": poll, "followupPoll": follow, "scenarioComparison": comparison, "freezeInventory": plan}

    def tearDown(self):
        self.root_patch.stop()
        self.temp.cleanup()

    def write_json(self, name, obj):
        path = self.root / name
        path.write_text(json.dumps(obj), encoding="utf-8")
        return path

    @staticmethod
    def digest(path):
        return sha256(path.read_bytes()).hexdigest()

    def blockers(self):
        return evaluate_cases([self.case])["cases"][0].get("blockers", [])

    def test_complete_replayed_case_scores_and_as_of_may_follow_fieldwork_start(self):
        result = evaluate_cases([self.case])
        self.assertEqual(result["status"], "descriptive_held_out_evaluation")
        self.assertEqual(result["scoredCaseCount"], 1)
        row = result["cases"][0]
        self.assertEqual(row["appliedEventTypes"], ["statement"])
        self.assertGreater(row["choiceDiagnosticsPercentagePoints"]["candidate_a"]["selectedError"], 0)
        self.assertGreater(row["maePercentagePoints"]["selectedImpact"], 0)
        self.assertAlmostEqual(row["maePercentagePoints"]["baselinePersistence"], 0)

    def test_ineligible_case_counts_are_visible_alongside_scores(self):
        blocked = copy.deepcopy(self.case)
        blocked["caseId"] = "blocked"
        blocked.pop("freezeInventory")
        result = evaluate_cases([self.case, blocked])
        self.assertEqual((result["caseCount"], result["scoredCaseCount"], result["ineligibleCaseCount"]), (2, 1, 1))
        self.assertEqual(result["blockerCounts"], {"prospective_freeze_inventory_required": 1})

    def test_reused_poll_pairs_are_counted_without_claiming_independence(self):
        repeated = copy.deepcopy(self.case)
        repeated["caseId"] = "second-scenario"
        result = evaluate_cases([self.case, repeated])
        self.assertEqual(result["scoredCaseCount"], 2)
        self.assertEqual(result["distinctPollPairCount"], 1)
        self.assertEqual(result["reusedPollPairCaseCount"], 1)

    def test_missing_inventory_and_mismatched_poll_are_rejected(self):
        plan = self.case.pop("freezeInventory")
        self.assertIn("prospective_freeze_inventory_required", self.blockers())
        self.case["freezeInventory"] = plan
        plan["followupPoll"]["sourceReference"] = "different source"
        self.assertIn("freeze_followupPoll_does_not_match_case", self.blockers())

    def test_scenario_must_be_the_frozen_record_and_time_must_match(self):
        self.write_json("scenario.json", {"different": True})
        self.case["freezeInventory"]["scenarioFreeze"]["sha256"] = self.digest(self.root / "scenario.json")
        self.assertIn("freeze_scenario_record_does_not_match_case", self.blockers())
        self.case["freezeInventory"]["scenarioFreeze"]["claimedFrozenAt"] = "2026-12-18T00:30:00Z"
        self.assertIn("freeze_scenario_not_frozen_before_followup_fieldwork", self.blockers())

    def test_scenario_freeze_date_must_equal_declared_prediction_date(self):
        self.case["freezeInventory"]["scenarioFreeze"]["claimedFrozenAt"] = "2026-12-17T12:00:00Z"
        self.assertIn("freeze_scenario_date_does_not_match_prediction_date", self.blockers())

    def test_impact_cannot_be_substituted_after_freeze(self):
        artifact = json.loads((self.root / "impact.json").read_text())
        artifact["cases"] = [c for c in artifact["cases"] if c["caseId"] != "context-1"]
        self.write_json("impact.json", artifact)
        self.case["freezeInventory"]["impactArtifact"]["sha256"] = self.digest(self.root / "impact.json")
        self.assertIn("freeze_applied_impact_does_not_match_artifact", self.blockers())

    def test_legacy_or_unavailable_input_cannot_hide_in_a_scored_path(self):
        for status in ("selected_obsv_mean", "assumed_aggregate_impact", "impact_unavailable"):
            with self.subTest(status=status):
                comparison = copy.deepcopy(self.case["scenarioComparison"])
                selected = comparison["selectedScenario"]
                selected["scenarioInputs"]["eventImpacts"]["event-1"]["status"] = status
                self.write_json("scenario.json", comparison)
                self.case["freezeInventory"]["scenarioFreeze"]["sha256"] = self.digest(self.root / "scenario.json")
                blockers = _check_case_freeze(self.case, comparison, selected, date(2026, 12, 16), [date(2026, 12, 15)])
                self.assertIn("freeze_non_hierarchical_or_missing_impact_input", blockers)

    def test_followup_or_scenario_timing_cannot_be_backdated_past_freeze(self):
        self.case["freezeInventory"]["scenarioFreeze"]["claimedFrozenAt"] = "2026-12-14T21:00:00Z"
        self.case["scenarioPredictionDate"] = "2026-12-14"
        self.assertIn("every_event_must_fall_after_baseline_and_before_followup_fieldwork", self.blockers())


if __name__ == "__main__":
    unittest.main()
