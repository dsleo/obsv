import copy
import unittest

from scripts.trajectories.impact_library import load_manifest, materialize_case, validate_manifest


class ImpactLibraryTests(unittest.TestCase):
    def test_manifest_covers_registered_types_and_numeric_assumption_matrices(self):
        report = validate_manifest(load_manifest())
        self.assertEqual(report.ontology_type_count, 28)
        self.assertEqual(report.family_count, 5)
        self.assertEqual(report.case_count, 112)
        self.assertEqual(report.excluded_combination_count, 4)
        self.assertEqual(report.zero_control_count, 28)
        self.assertEqual(report.ordinary_matrix_count, 25)
        self.assertEqual(report.stress_matrix_count, 56)
        self.assertEqual(report.precomputed_contrast_count, 0)
        self.assertEqual(report.empirical_case_count, 0)
        self.assertEqual(report.missing_matrix_cases, ())
        self.assertTrue(report.to_dict()["schemaComplete"])
        self.assertFalse(report.to_dict()["runtimeReady"])
        self.assertFalse(report.to_dict()["releaseReady"])

    def test_rejects_nonconserving_matrix(self):
        manifest = copy.deepcopy(load_manifest())
        case = manifest["cases"][0]
        case["matrix"]["candidate_a"]["candidate_b"] = 0.1
        with self.assertRaisesRegex(ValueError, "does not sum to one"):
            validate_manifest(manifest)

    def test_rejects_missing_stress_intensity(self):
        manifest = copy.deepcopy(load_manifest())
        manifest["cases"] = [case for case in manifest["cases"] if case["caseId"] != "debate-extreme-illustrative-v1"]
        with self.assertRaisesRegex(ValueError, "coverage missing"):
            validate_manifest(manifest)

    def test_missing_matrix_on_executable_case_blocks_release_readiness(self):
        manifest = copy.deepcopy(load_manifest())
        case = next(row for row in manifest["cases"] if row["caseId"] == "statement-high-illustrative-v1")
        case["matrix"] = None
        report = validate_manifest(manifest).to_dict()
        self.assertIn(case["caseId"], report["missingMatrixCases"])
        self.assertFalse(report["releaseReady"])

    def test_materializes_only_an_explicit_role_and_reach_mapping(self):
        resolved = materialize_case(
            load_manifest(), "statement-ordinary-illustrative-v1",
            role_mapping={"candidate_a": "claire", "candidate_b": "malik", "candidate_c": "ines"},
            active_candidates=("claire", "malik", "ines"),
            exposure={"claire": 0.5, "malik": 0.5, "ines": 0.5, "abstention": 0, "other": 0},
        )
        self.assertEqual(resolved["basis"], "illustrative assumption; explicitly selected by analyst")
        self.assertEqual(resolved["matrix"]["malik"]["claire"], 0.01)
        with self.assertRaisesRegex(ValueError, "explicit exposure"):
            materialize_case(
                load_manifest(), "statement-ordinary-illustrative-v1",
                role_mapping={"candidate_a": "claire", "candidate_b": "malik", "candidate_c": "ines"},
                active_candidates=("claire", "malik", "ines"),
                exposure={"claire": 0.5},
            )


if __name__ == "__main__":
    unittest.main()
