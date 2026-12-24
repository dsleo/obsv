import copy
from dataclasses import replace
import unittest

from scripts.trajectories.event_demo import run_demo
from scripts.trajectories.event_threads import ThreadedCampaignState
from scripts.trajectories.ontology import CampaignState, build_event
from scripts.trajectories.opinion_baseline import from_registered_shares
from scripts.trajectories.opinion_scenario import (
    PathInputEvent, adapt_typed_path, compare_scenarios,
    reconstruct_generated_demo_path, replay_run_record, run_scenario,
)
from scripts.trajectories.scenario_demo import run_scenario_demo
from scripts.trajectories.obsv_runtime import lookup_event_impacts


class OpinionScenarioTests(unittest.TestCase):
    def setUp(self):
        self.baseline = from_registered_shares(
            {"ada": 0.4, "ben": 0.3, "chloe": 0.0, "abstention": 0.1, "other": 0.2},
            active_candidates=("ada", "ben"), inactive_candidates=("chloe",),
            choice_universe_version="fixture-v1", as_of="2026-12-10",
            provenance={"source": "deterministic test fixture"},
        )

    def test_generated_demo_is_adapted_without_mutating_event_trace(self):
        generated = run_demo(seed=7, weeks=4, parameter_mode="point")
        original_trace = generated["weeksTrace"]
        initial = ThreadedCampaignState(CampaignState.initial({
            "ada": "active", "benoit": "active", "chloe": "standby",
        }))
        path = reconstruct_generated_demo_path(initial, generated)
        self.assertEqual(generated["weeksTrace"], original_trace)
        self.assertEqual(
            len(path),
            sum(len(week["planned"]) + len(week["sampled"]) for week in original_trace),
        )
        self.assertTrue(all(event.event_date is None for event in path))
        self.assertTrue(all(event.impact_intensity == "ordinary" for event in path))
        self.assertTrue(all(event.impact_intensity_basis == "default_ordinary" for event in path))
        self.assertTrue(all(event.to_dict()["impactIntensity"] == "ordinary" for event in path))
        for week in original_trace:
            adapted = [event for event in path if event.week_index == week["week"]]
            self.assertEqual([event.order for event in adapted], list(range(len(adapted))))
            if adapted:
                self.assertEqual(list(adapted[-1].active_after), week["activeCandidates"])

    def test_supplied_withdrawal_routes_share_once_and_event_free_week_is_fixed(self):
        initial = ThreadedCampaignState(CampaignState.initial({"ada": "active", "ben": "active"}))
        withdrawal = build_event(
            "withdrawal", actors=("ben",), occurrence_id="withdraw-1", generation_key="key-1",
            week_index=1,
        )
        path = adapt_typed_path(initial, "supplied-one", [PathInputEvent(withdrawal, "campaign_dependent")])
        result = run_scenario(self.baseline, path, weeks=3, path_id="supplied-one")
        self.assertAlmostEqual(result["weekly"][0]["sharesAfter"]["ada"], 0.4)
        self.assertAlmostEqual(result["weekly"][1]["sharesAfter"]["ben"], 0.0)
        self.assertAlmostEqual(sum(result["weekly"][1]["sharesAfter"].values()), 1.0)
        self.assertEqual(result["weekly"][1]["activeCandidates"], ["ada"])
        self.assertEqual(result["weekly"][2]["sharesAfter"], result["weekly"][1]["sharesAfter"])
        self.assertEqual(result["eventTrace"][0]["response"]["status"], "structural_transfer_only")
        replayed = replay_run_record(result)
        self.assertEqual(replayed["recordHash"], result["recordHash"])

    def test_same_path_comparison_applies_aggregate_obsv_impact(self):
        initial = ThreadedCampaignState(CampaignState.initial({"ada": "active", "ben": "active"}))
        debate = build_event(
            "statement", actors=("ada",), occurrence_id="statement-1", generation_key="key-2",
            week_index=0,
            details={"claim_id": "statement-1", "statement_kind": "claim"},
        )
        path = adapt_typed_path(initial, "same-path", [PathInputEvent(debate, "campaign_dependent")])
        comparison = compare_scenarios(
            self.baseline, path, weeks=1,
            event_impacts={"statement-1": {
                "status": "selected_obsv_case", "eventType": "statement",
                "category": "statement", "basis": "synthetic unit test impact",
                "matchKind": "reviewed_analogue", "matchReviewer": "reviewer",
                "matchReviewedAt": "2026-12-01T00:00:00Z", "matchRationale": "Explicitly reviewed fictional test event.",
                "evidenceGrade": "unvalidated_llm_directional_hypothesis",
                "delta": {"ada": 0.003, "ben": -0.003, "chloe": 0.0,
                          "abstention": 0.0, "other": 0.0},
            }},
        )
        self.assertEqual(
            comparison["selectedScenario"]["comparisonInvariant"]["eventPathHash"],
            comparison["zeroPersuasionScenario"]["comparisonInvariant"]["eventPathHash"],
        )
        self.assertAlmostEqual(comparison["weeklyDifferences"][0]["registeredVoterPercentagePoints"]["ada"], 0.3)
        self.assertAlmostEqual(comparison["weeklyDifferences"][0]["registeredVoterPercentagePoints"]["ben"], -0.3)
        self.assertEqual(
            replay_run_record(comparison["selectedScenario"])["recordHash"],
            comparison["selectedScenario"]["recordHash"],
        )
        self.assertEqual(comparison["selectedScenario"]["eventTrace"][0]["response"]["status"],
                         "selected_obsv_case")
        self.assertAlmostEqual(comparison["eventImpactContributions"][0]["deltaShareByChoice"]["ada"], 0.003)

    def test_obsv_lookup_accepts_reviewed_override_and_checks_candidate_universe(self):
        initial = ThreadedCampaignState(CampaignState.initial({"ada": "active", "ben": "active"}))
        statement = build_event(
            "statement", actors=("ada",), occurrence_id="obsv-1", generation_key="obsv-key",
            week_index=0, details={"claim_id": "obsv-1", "statement_kind": "claim"},
        )
        path = adapt_typed_path(initial, "obsv-path", [PathInputEvent(statement, "campaign_dependent")])
        case = {"caseId": "case-1", "eventId": "source-1", "sourceOccurrenceId": "source-1",
                "rawCategory": "statement", "title": "Reviewed source case", "occurredAt": "2026-01-01",
                "model": "fixture", "methodVersion": "fixture-v1", "evidenceGrade": "fixture",
                "matchedCount": 1, "sampledCount": 1,
                "choiceIds": ["abstention", "ada", "ben", "chloe"],
                "delta": {"ada": 0.003, "ben": -0.003, "chloe": 0.0, "abstention": 0.0}}
        catalog = {"schemaVersion": 1, "status": "exploratory_occurrence_cases_not_calibrated",
                   "matchPolicy": "exact_identity_or_explicit_reviewed_override_only",
                   "catalogVersion": "fixture-catalog", "source": {"artifactSha256": "grid-hash",
                   "dataCutoff": "2026-01-01T00:00:00Z"}, "cases": [case]}
        matches = {"obsv-1": {"caseId": "case-1", "matchKind": "reviewed_analogue",
                   "reviewer": "reviewer-1", "reviewedAt": "2026-01-02T00:00:00Z",
                   "rationale": "Same event category and comparable campaign statement context."}}
        lookup = lookup_event_impacts(path, tuple(self.baseline.shares), catalog=catalog,
                                      matches=matches, catalog_sha256="catalog-hash")
        result = run_scenario(self.baseline, path, weeks=1, event_impacts=lookup)
        self.assertEqual(result["eventTrace"][0]["response"]["status"], "selected_obsv_case")
        self.assertAlmostEqual(result["weekly"][0]["sharesAfter"]["ada"], 0.403)
        self.assertEqual(replay_run_record(result)["recordHash"], result["recordHash"])

        incompatible = lookup_event_impacts(
            path, ("ada", "ben", "abstention", "other"), catalog=catalog,
            matches=matches,
        )
        self.assertEqual(incompatible["obsv-1"]["status"], "impact_unavailable")
        self.assertIn("candidate universe", incompatible["obsv-1"]["reason"])

    def test_current_obsv_artifact_flows_through_a_matching_path_and_replays(self):
        from scripts.trajectories.obsv_runtime import load_catalog

        from scripts.trajectories.obsv_runtime import load_catalog

        catalog, catalog_hash = load_catalog()
        case = next(row for row in catalog["cases"] if row["rawCategory"] == "statement")
        candidates = tuple(choice for choice in case["choiceIds"] if choice != "abstention")
        initial = ThreadedCampaignState(CampaignState.initial({candidate: "active" for candidate in candidates}))
        shares = {candidate: 0.85 / len(candidates) for candidate in candidates}
        shares.update({"abstention": 0.05, "other": 0.10})
        baseline = from_registered_shares(
            shares,
            active_candidates=candidates,
            choice_universe_version="obsv-current-grid-fixture",
            as_of="2026-12-12",
            provenance={"kind": "synthetic_compatibility_fixture"},
        )
        statement = build_event(
            "statement", actors=(candidates[0],), occurrence_id=case["eventId"], generation_key="real-grid-key",
            week_index=0, details={"claim_id": case["eventId"], "statement_kind": "claim"},
        )
        path = adapt_typed_path(initial, "current-grid-path", [PathInputEvent(statement, "campaign_dependent")])
        result = run_scenario(baseline, path, weeks=1)
        event = result["eventTrace"][0]
        self.assertEqual(event["response"]["status"], "selected_obsv_case")
        self.assertEqual(event["response"]["category"], "statement")
        self.assertEqual(event["response"]["sourceCaseId"], case["caseId"])
        self.assertEqual(event["response"]["sourceCatalogVersion"], catalog["catalogVersion"])
        self.assertEqual(event["response"]["sourceCatalogSha256"], catalog_hash)
        self.assertAlmostEqual(sum(result["weekly"][0]["sharesAfter"].values()), 1.0)
        self.assertEqual(replay_run_record(result)["recordHash"], result["recordHash"])

    def test_generated_path_event_resolves_exact_ontology_type_and_intensity_cell(self):
        candidate_ids = ("philippe", "le-pen")
        initial = ThreadedCampaignState(CampaignState.initial({name: "active" for name in candidate_ids}))
        proposal = build_event(
            "proposal", actors=("philippe",), occurrence_id="generated-proposal",
            generation_key="generated-proposal-key", week_index=0,
            details={"policy_area_id": "education", "summary": "Education investment plan"},
        )
        choices = ["abstention", "philippe", "le-pen", "other"]
        case_choices = ["abstention", "philippe", "le-pen"]
        zero_delta = {"abstention": 0.0, "philippe": 0.0, "le-pen": 0.0}
        cases = [
            {"caseId": "philippe-education", "eventId": "source-a", "sourceOccurrenceId": "source-a",
             "rawCategory": "proposal", "title": "Edouard Philippe présente son programme pour l'éducation",
             "choiceIds": case_choices, "delta": zero_delta},
            {"caseId": "lepen-education", "eventId": "source-b", "sourceOccurrenceId": "source-b",
             "rawCategory": "proposal", "title": "Marine Le Pen présente son programme pour l'éducation",
             "choiceIds": case_choices, "delta": zero_delta},
        ]
        catalog = {"schemaVersion": 1, "status": "exploratory_occurrence_cases_not_calibrated",
                   "matchPolicy": "exact_identity_or_explicit_reviewed_override_only",
                   "catalogVersion": "fixture-catalog", "source": {"artifactSha256": "grid-hash",
                   "dataCutoff": "2026-01-01T00:00:00Z"}, "cases": cases}
        path = adapt_typed_path(
            initial, "automatic-match", [PathInputEvent(proposal, "campaign_dependent")],
            impact_intensities={"generated-proposal": "high"},
        )
        delta = {"abstention": 0.0, "philippe": 0.02, "le-pen": -0.02, "other": 0.0}
        control = {key: 1 / len(choices) for key in choices}
        paired = [{"sampleUnitId": "fixture-persona", "weight": 1, "controlVector": control,
                   "eventVector": {key: control[key] + delta[key] for key in choices}, "delta": delta}]
        precompute = {
            "schemaVersion": 2, "artifactVersion": "paired-v2-fixture",
            "choiceUniverseVersion": "automatic-match-fixture", "shareBasis": "registered_voters",
            "metadata": {"choiceIds": choices, "choiceUniverseVersion": "automatic-match-fixture",
                         "shareBasis": "registered_voters",
                         "dataCutoff": "2026-01-01"},
            "hashes": {"pairedBatchSha256": "paired-hash"},
            "cases": [{"caseId": "proposal-high-v2", "eventType": "proposal",
                       "family": "campaign_activity", "scopeLevel": "event_type", "intensity": "high",
                       "choiceUniverseVersion": "automatic-match-fixture",
                       "responseStatus": "precomputed", "meanDelta": delta,
                       "contextBinding": {"weekIndex": 0, "eventDate": None, "subjectId": None, "matchPolicy": "exact_event_context", "actors": ["philippe"], "targets": [], "eventDetails": {"policy_area_id": "education", "summary": "education investment plan"}, "reviewer": "reviewer", "reviewedAt": "2026-01-01T00:00:00Z", "rationale": "Scenario specifically names the candidate actor."},
                       "lowerDelta": delta, "upperDelta": delta, "evidenceGrade": "synthetic_scenario",
                       "pairedContrasts": paired, "stimulus": "High-intensity policy proposal fixture"}],
        }
        response = lookup_event_impacts(
            path, choices, catalog=catalog, precompute_artifact=precompute,
            choice_universe_version="automatic-match-fixture",
        )["generated-proposal"]
        self.assertEqual(response["status"], "selected_hierarchical_impact")
        self.assertEqual(response["caseId"], "proposal-high-v2")
        self.assertEqual(response["matchKind"], "ontology_type_intensity")
        self.assertEqual(response["impactIntensity"], "high")
        self.assertEqual(response["hierarchyScope"], "event_type")
        anonymous = copy.deepcopy(precompute)
        del anonymous["cases"][0]["contextBinding"]
        self.assertEqual(lookup_event_impacts(path, choices, catalog=catalog, precompute_artifact=anonymous,
                         choice_universe_version="automatic-match-fixture")["generated-proposal"]["status"], "impact_unavailable")
        for changed in (replace(path[0], actors=("le-pen",)), replace(path[0], targets=("le-pen",)),
                        replace(path[0], details={"policy_area_id": "health", "summary": "Health investment plan"}),
                        replace(path[0], week_index=1), replace(path[0], event_date="2027-01-01"),
                        replace(path[0], subject_id="different-thread")):
            self.assertEqual(lookup_event_impacts([changed], choices, catalog=catalog, precompute_artifact=precompute,
                             choice_universe_version="automatic-match-fixture")["generated-proposal"]["status"], "impact_unavailable")
        control = copy.deepcopy(precompute)
        cell = control["cases"][0]
        cell["intensity"] = "zero"
        del cell["contextBinding"]
        cell["meanDelta"] = dict.fromkeys(choices, 0.0)
        cell["pairedContrasts"][0]["eventVector"] = dict(cell["pairedContrasts"][0]["controlVector"])
        cell["pairedContrasts"][0]["delta"] = dict.fromkeys(choices, 0.0)
        zero_event = replace(path[0], impact_intensity="zero")
        self.assertEqual(lookup_event_impacts([zero_event], choices, catalog=catalog, precompute_artifact=control,
                         choice_universe_version="automatic-match-fixture")["generated-proposal"]["status"], "selected_hierarchical_impact")
        override = {"generated-proposal": {"caseId": "philippe-education", "matchKind": "reviewed_analogue",
                    "reviewer": "reviewer", "reviewedAt": "2026-01-01T00:00:00Z", "rationale": "Explicitly reviewed fictional analogue."}}
        zero_response = lookup_event_impacts([zero_event], choices, catalog=catalog, precompute_artifact=control,
                        matches=override, choice_universe_version="automatic-match-fixture")["generated-proposal"]
        self.assertEqual(zero_response["impactIntensity"], "zero")
        self.assertTrue(all(value == 0 for value in zero_response["delta"].values()))
        cell["pairedContrasts"][0]["delta"]["philippe"] = 0.01
        with self.assertRaisesRegex(ValueError, "identity pairs"):
            lookup_event_impacts([zero_event], choices, catalog=catalog, precompute_artifact=control,
                                 choice_universe_version="automatic-match-fixture")
        baseline = from_registered_shares(
            {"philippe": 0.4, "le-pen": 0.3, "abstention": 0.1, "other": 0.2},
            active_candidates=candidate_ids, inactive_candidates=(),
            choice_universe_version="automatic-match-fixture", as_of="2026-01-01",
            provenance={"source": "automatic match fixture"},
        )
        unbound = copy.deepcopy(response)
        unbound.pop("contextBinding")
        with self.assertRaisesRegex(ValueError, "matching reviewed event context"):
            run_scenario(baseline, path, weeks=1, event_impacts={"generated-proposal": unbound})
        run = run_scenario(baseline, path, weeks=1, event_impacts={"generated-proposal": response})
        saved = run["eventTrace"][0]["response"]
        self.assertEqual(saved["matchKind"], "ontology_type_intensity")
        self.assertEqual(saved["matcherVersion"], "ontology-type-intensity-lookup-v1")
        self.assertEqual(saved["impactIntensity"], "high")
        self.assertEqual(replay_run_record(run)["recordHash"], run["recordHash"])

    def test_hierarchical_lookup_falls_back_to_family_cell_only_when_present(self):
        initial = ThreadedCampaignState(CampaignState.initial({"philippe": "active", "le-pen": "active"}))
        event = build_event(
            "statement", actors=("philippe",), occurrence_id="generated-statement",
            generation_key="generated-statement-key", week_index=0,
            details={"claim_id": "opaque-claim-id", "statement_kind": "claim"},
        )
        choices = ["abstention", "philippe", "le-pen", "other"]
        case = {"rawCategory": "statement", "choiceIds": choices[:-1],
                "title": "Edouard Philippe fait une déclaration politique",
                "delta": {"abstention": 0.0, "philippe": 0.0, "le-pen": 0.0}}
        catalog = {"schemaVersion": 1, "status": "exploratory_occurrence_cases_not_calibrated",
                   "matchPolicy": "exact_identity_or_explicit_reviewed_override_only",
                   "catalogVersion": "fixture-catalog", "source": {"artifactSha256": "grid-hash"},
                   "cases": [{**case, "caseId": "case-a", "eventId": "src-a", "sourceOccurrenceId": "src-a"},
                             {**case, "caseId": "case-b", "eventId": "src-b", "sourceOccurrenceId": "src-b"}]}
        path = adapt_typed_path(initial, "family-fallback", [PathInputEvent(event, "campaign_dependent")])
        delta = {"abstention": 0.0, "philippe": 0.01, "le-pen": -0.01, "other": 0.0}
        control = {key: 1 / len(choices) for key in choices}
        paired = [{"sampleUnitId": "fixture-persona", "weight": 1, "controlVector": control,
                   "eventVector": {key: control[key] + delta[key] for key in choices}, "delta": delta}]
        family_case = {"caseId": "campaign-activity-ordinary-v2", "eventType": None,
                       "family": "campaign_activity", "scopeLevel": "family", "intensity": "ordinary",
                       "choiceUniverseVersion": "family-fixture",
                       "responseStatus": "precomputed", "meanDelta": delta,
                       "contextBinding": {"weekIndex": 0, "eventDate": None, "subjectId": "opaque-claim-id", "matchPolicy": "exact_event_context", "actors": ["philippe"], "targets": [], "eventDetails": {"claim_id": "opaque-claim-id", "statement_kind": "claim"}, "reviewer": "reviewer", "reviewedAt": "2026-01-01T00:00:00Z", "rationale": "Scenario specifically names the candidate actor."},
                       "lowerDelta": delta, "upperDelta": delta, "evidenceGrade": "synthetic_scenario",
                       "pairedContrasts": paired, "stimulus": "Family fallback fixture"}
        precompute = {"schemaVersion": 2, "artifactVersion": "paired-v2-fixture",
                      "choiceUniverseVersion": "family-fixture", "shareBasis": "registered_voters",
                      "metadata": {"choiceIds": choices, "choiceUniverseVersion": "family-fixture",
                                   "shareBasis": "registered_voters"},
                      "cases": [family_case]}
        response = lookup_event_impacts(
            path, choices, catalog=catalog, precompute_artifact=precompute,
            choice_universe_version="family-fixture",
        )["generated-statement"]
        self.assertEqual(response["status"], "selected_hierarchical_impact")
        self.assertEqual(response["hierarchyScope"], "family")
        self.assertEqual(response["caseId"], "campaign-activity-ordinary-v2")

    def test_adapter_rejects_sampled_before_planned_and_unattributed_overlay(self):
        initial = ThreadedCampaignState(CampaignState.initial({"ada": "active", "ben": "active"}))
        statement = build_event(
            "statement", actors=("ada",), occurrence_id="s-1", generation_key="s-k",
            week_index=0, details={"claim_id": "s-1", "statement_kind": "claim"},
        )
        context = build_event(
            "context:economy", occurrence_id="c-1", generation_key="c-k", week_index=0,
            details={"context_id": "c-1", "summary": "x"},
        )
        with self.assertRaisesRegex(ValueError, "planned events must precede"):
            adapt_typed_path(initial, "bad", [
                PathInputEvent(statement, "campaign_dependent"),
                PathInputEvent(context, "planned_sequence"),
            ])
        with self.assertRaisesRegex(ValueError, "evidence/assumption basis"):
            adapt_typed_path(initial, "bad-overlay", [PathInputEvent(statement, "campaign_dependent")],
                              response_overlays={"s-1": {"direction": {"value": "favorable"}}})

    def test_unknown_response_has_identity_effect_and_attention_does_not_move_shares(self):
        initial = ThreadedCampaignState(CampaignState.initial({"ada": "active", "ben": "active"}))
        statement = build_event(
            "statement", actors=("ada",), occurrence_id="s-2", generation_key="s-k2",
            week_index=0, details={"claim_id": "s-2", "statement_kind": "claim"},
        )
        path = adapt_typed_path(initial, "no-response", [PathInputEvent(statement, "campaign_dependent")])
        result = run_scenario(self.baseline, path, weeks=4, attention_decay=0.25)
        self.assertEqual(result["weekly"][0]["sharesAfter"], self.baseline.shares)
        self.assertEqual(result["weekly"][1]["sharesAfter"], self.baseline.shares)
        self.assertEqual(result["weekly"][3]["attention"]["s-2"], 0.015625)

    def test_generated_demo_does_not_apply_category_means_without_case_matches(self):
        unfiltered = run_scenario_demo(seed=7, weeks=4, parameter_mode="point")
        occurrence_id = unfiltered["pathGeneratorTrace"]["weeksTrace"][0]["planned"][0]["occurrenceId"]
        result = run_scenario_demo(
            seed=7, weeks=4, parameter_mode="point", event_id=occurrence_id,
        )
        comparison = result["comparison"]
        selected = comparison["selectedScenario"]
        zero = comparison["zeroPersuasionScenario"]
        self.assertEqual(selected["generatorProvenance"]["seed"], 7)
        self.assertEqual(selected["comparisonInvariant"]["eventPathHash"], zero["comparisonInvariant"]["eventPathHash"])
        response = result["selectedResponse"]
        self.assertIn(response["status"], {"impact_unavailable", "selected_hierarchical_impact"})
        if response["status"] == "selected_hierarchical_impact":
            trace = next(row for row in selected["eventTrace"] if row["occurrenceId"] == occurrence_id)
            self.assertEqual(trace["response"]["matchKind"], "ontology_type_intensity")
        self.assertEqual(selected["impactSourceVersion"].split("-")[0], "obsv")
        self.assertEqual(selected["baseline"]["choiceUniverseVersion"], "obsv-legacy-candidate-universe-demo-v1")
        self.assertTrue(all(event["response"]["status"] != "selected_obsv_case" for event in selected["eventTrace"]))
        self.assertEqual(replay_run_record(selected)["recordHash"], selected["recordHash"])
        self.assertEqual(replay_run_record(zero)["recordHash"], zero["recordHash"])

    def test_structural_withdrawal_uses_transfer_row_not_obsv_impact(self):
        initial = ThreadedCampaignState(CampaignState.initial({"ada": "active", "ben": "active"}))
        withdrawal = build_event(
            "withdrawal", actors=("ben",), occurrence_id="withdraw-obsv", generation_key="withdraw-obsv-key",
            week_index=0,
        )
        path = adapt_typed_path(initial, "withdraw-obsv-path", [PathInputEvent(withdrawal, "campaign_dependent")])
        result = run_scenario(self.baseline, path, weeks=1)
        event = result["eventTrace"][0]
        self.assertEqual(event["response"]["status"], "structural_transfer_only")
        self.assertEqual(event["response"]["transition"]["label"], "neutral_proportional_default")
        self.assertAlmostEqual(result["weekly"][0]["sharesAfter"]["ben"], 0.0)
        self.assertEqual(replay_run_record(result)["recordHash"], result["recordHash"])

    def test_replay_rejects_modified_saved_output(self):
        result = run_scenario(self.baseline, (), weeks=2, path_id="tamper-check")
        tampered = copy.deepcopy(result)
        tampered["weekly"][0]["sharesAfter"]["ada"] += 0.01
        with self.assertRaisesRegex(ValueError, "contents do not match recordHash"):
            replay_run_record(tampered)


if __name__ == "__main__":
    unittest.main()
