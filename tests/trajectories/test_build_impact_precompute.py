import copy
import unittest

from scripts.trajectories.build_impact_precompute import build_precompute_artifact
from scripts.trajectories.impact_library import load_manifest
from scripts.trajectories.obsv_runtime import _validate_precompute_artifact


def _batch(*, all_transitions=True):
    manifest = load_manifest()
    choices = manifest["choiceUniverse"]["choiceIds"]
    one_hot = lambda choice: {key: float(key == choice) for key in choices}
    samples = []
    for source_index, source in enumerate(choices):
        if source_index == len(choices) - 1 and not all_transitions:
            break
        destination = choices[(source_index + 1) % len(choices)]
        samples.append({
            "sampleUnitId": f"unit-{source}", "seed": source_index,
            "weight": 1,
            "controlVector": one_hot(source),
            "eventVector": one_hot(destination),
            "priorChoice": source,
            "controlDestination": source,
            "eventDestination": destination,
        })
    return {
        "schemaVersion": 1,
        "metadata": {
            "modelVersion": "fixture-model-v1", "promptVersion": "fixture-prompt-v1",
            "inputCodeVersion": "fixture-code-v1",
            "choiceUniverseVersion": manifest["choiceUniverse"]["version"],
            "choiceIds": choices, "shareBasis": "registered_voters",
            "samplingUnitDefinition": "one paired synthetic voter profile",
            "seeds": list(range(len(samples))), "weightingRule": "equal profile weight",
            "dataCutoff": "2026-12-10",
        },
        "aaChecks": [{
            "caseId": "statement-zero-illustrative-v1", "sampleUnitId": "aa-1",
            "armA": one_hot("candidate_a"), "armB": one_hot("candidate_a"),
        }],
        "cases": [{"caseId": "statement-ordinary-illustrative-v1", "samples": samples,
                   "stimulus": "A hypothetical presidential campaign issues a public statement on a proposed administrative change to application forms.",
                   "stimulusSourceKind": "analyst_scenario", "stimulusSourceReference": "test fixture scenario",
                   "stimulusRationale": "Synthetic fixture for validating paired estimates."}],
    }


class BuildImpactPrecomputeTests(unittest.TestCase):
    def test_builds_distinct_reviewed_contexts_without_extrapolating_anonymous_cells(self):
        batch = _batch()
        template = copy.deepcopy(batch["cases"][0])
        def case(name, actor):
            return {**copy.deepcopy(template), "caseId": name, "eventType": "statement", "intensity": "ordinary",
                    "contextBinding": {"weekIndex": 0, "eventDate": None, "subjectId": None, "matchPolicy": "exact_event_context", "actors": [actor], "targets": [], "eventDetails": {},
                                       "reviewer": "reviewer", "reviewedAt": "2026-12-10T12:00:00Z",
                                       "rationale": "Scenario specifically identifies this actor."}}
        batch["contextCases"] = [case("actor-a", "candidate_a"), case("actor-b", "candidate_b")]
        artifact = build_precompute_artifact(batch, bootstrap_replicates=10)
        _validate_precompute_artifact(artifact)
        self.assertEqual(artifact["coverage"]["contextCaseCount"], 2)
        self.assertEqual(next(row for row in artifact["cases"] if row["caseId"] == "actor-a")["contextBinding"]["actors"], ["candidate_a"])
        batch["contextCases"][1]["contextBinding"]["actors"] = ["candidate_a"]
        with self.assertRaisesRegex(ValueError, "duplicate impact context"):
            build_precompute_artifact(batch, bootstrap_replicates=10)

    def test_builds_paired_joint_contrasts_and_transition_matrix_with_provenance(self):
        artifact = build_precompute_artifact(_batch(), bootstrap_replicates=20, seed=3)
        case = next(row for row in artifact["cases"] if row["caseId"] == "statement-ordinary-illustrative-v1")
        self.assertEqual(artifact["schemaVersion"], 2)
        self.assertEqual(artifact["evidenceGrade"], "synthetic_scenario")
        self.assertEqual(case["responseStatus"], "precomputed")
        self.assertEqual(case["eventType"], "statement")
        self.assertEqual(case["intensity"], "ordinary")
        self.assertEqual(len(case["pairedContrasts"]), 5)
        self.assertEqual(set(case["matrix"]), set(artifact["metadata"]["choiceIds"]))
        self.assertEqual(case["missingPriorChoiceRows"], [])
        self.assertEqual(artifact["aAValidation"]["allIdenticalArms"], True)
        self.assertEqual(artifact["coverage"]["casesMissingFromBatch"], sorted(
            row["caseId"] for row in load_manifest()["cases"]
            if row["caseId"] != "statement-ordinary-illustrative-v1"
        ))
        self.assertEqual(len(artifact["artifactVersion"].rsplit("-", 1)[-1]), 64)
        self.assertIn("implementationSourceHashes", artifact["hashes"])
        self.assertEqual(artifact["coverage"]["casesWithPrecomputedAggregateDelta"], 1)
        self.assertEqual(artifact["coverage"]["manifestCaseCount"], 112)

    def test_artifact_version_changes_with_batch_or_bootstrap_configuration(self):
        batch = _batch()
        first = build_precompute_artifact(batch, bootstrap_replicates=10, seed=3)
        changed_seed = build_precompute_artifact(batch, bootstrap_replicates=10, seed=4)
        changed_batch = _batch()
        changed_batch["metadata"]["inputCodeVersion"] = "fixture-code-v2"
        changed_input = build_precompute_artifact(changed_batch, bootstrap_replicates=10, seed=3)
        self.assertEqual(len({first["artifactVersion"], changed_seed["artifactVersion"], changed_input["artifactVersion"]}), 3)

    def test_aggregate_contrasts_do_not_infer_a_transfer_matrix(self):
        batch = _batch()
        for sample in batch["cases"][0]["samples"]:
            sample.pop("priorChoice")
            sample.pop("eventDestination")
            sample.pop("controlDestination")
        artifact = build_precompute_artifact(batch, bootstrap_replicates=10)
        case = next(row for row in artifact["cases"] if row["caseId"] == "statement-ordinary-illustrative-v1")
        self.assertIsNone(case["matrix"])
        self.assertEqual(case["matrixStatus"], "not_derived")
        self.assertEqual(case["responseStatus"], "precomputed")
        self.assertIsNotNone(case["meanDelta"])

    def test_artifact_emits_explicit_missing_rows_for_unprovided_hierarchy_cells(self):
        artifact = build_precompute_artifact(_batch(), bootstrap_replicates=10)
        missing = next(row for row in artifact["cases"] if row["caseId"] == "debate-high-illustrative-v1")
        self.assertEqual(missing["responseStatus"], "missing")
        self.assertIsNone(missing["meanDelta"])
        self.assertEqual(len(artifact["cases"]), 112)
        missing["responseStatus"] = "invented"
        with self.assertRaisesRegex(ValueError, "invalid response status"):
            _validate_precompute_artifact(artifact)

    def test_builds_explicit_family_intensity_cells_for_hierarchy_fallback(self):
        batch = _batch()
        batch["familyCases"] = [{
            "caseId": "family-campaign-activity-ordinary-v1",
            "family": "campaign_activity", "intensity": "ordinary",
            "stimulus": "A hypothetical presidential campaign holds a public campaign activity in a regional venue and publishes the event schedule.",
            "stimulusSourceKind": "analyst_scenario", "stimulusSourceReference": "test fixture scenario",
            "stimulusRationale": "Synthetic fixture for validating paired estimates.",
            "samples": copy.deepcopy(batch["cases"][0]["samples"]),
        }]
        artifact = build_precompute_artifact(batch, bootstrap_replicates=10)
        case = next(row for row in artifact["cases"]
                    if row["caseId"] == "family-campaign-activity-ordinary-v1")
        self.assertEqual(case["scopeLevel"], "family")
        self.assertIsNone(case["eventType"])
        self.assertEqual(case["family"], "campaign_activity")
        self.assertEqual(case["responseStatus"], "precomputed")
        self.assertEqual(artifact["coverage"]["familyCasesWithPairedContrasts"], 1)
        self.assertFalse(artifact["coverage"]["runtimeReady"])
        self.assertNotIn("statement:ordinary", artifact["coverage"]["missingOntologyIntensityCells"])
        self.assertNotIn("proposal:ordinary", artifact["coverage"]["missingOntologyIntensityCells"])

    def test_rejects_nonidentical_aa_check_and_incomplete_candidate_universe(self):
        batch = _batch()
        batch["aaChecks"][0]["armB"] = {
            key: float(key == "candidate_b") for key in batch["metadata"]["choiceIds"]
        }
        with self.assertRaisesRegex(ValueError, "A/A arms differ"):
            build_precompute_artifact(batch, bootstrap_replicates=10)
        batch = _batch()
        batch["cases"][0]["samples"][0]["eventVector"].pop("other")
        with self.assertRaisesRegex(ValueError, "choice universe"):
            build_precompute_artifact(batch, bootstrap_replicates=10)

    def test_rejects_duplicate_sample_unit_ids(self):
        batch = _batch()
        batch["cases"][0]["samples"].append(copy.deepcopy(batch["cases"][0]["samples"][0]))
        with self.assertRaisesRegex(ValueError, "unique and non-empty"):
            build_precompute_artifact(batch, bootstrap_replicates=10)


if __name__ == "__main__":
    unittest.main()
