import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from scripts.trajectories.audit_matched_responses import read_audit, TOL, MATERIAL_TV
from scripts.trajectories.audit_2027_impacts import audit_batch
from scripts.trajectories.run_2027 import impact_quality


class ImpactQualityTests(unittest.TestCase):
    def test_audits_include_explicit_context_cells(self):
        case = {"caseId": "custom-context-id", "intensity": "ordinary", "stimulus": "example", "samples": [
            {"sampleUnitId": "a", "weight": 1, "controlVector": {"a": .5, "b": .5}, "eventVector": {"a": .6, "b": .4}}]}
        batch = {"cases": [], "contextCases": [case]}
        self.assertEqual(audit_batch(batch)["counts"]["modeledCells"], 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "batch.json"; path.write_text(json.dumps(batch))
            self.assertEqual(read_audit(path)["overall"]["scopeCells"], 1)

    def test_legacy_audit_uses_the_same_sample_weights_as_precompute(self):
        samples = [{"weight": 1, "controlVector": {"a": .5, "b": .5}, "eventVector": {"a": .6, "b": .4}},
                   {"weight": 3, "controlVector": {"a": .5, "b": .5}, "eventVector": {"a": .5, "b": .5}}]
        result = audit_batch({"cases": [{"caseId": "example", "stimulus": "example", "samples": samples}]})
        self.assertAlmostEqual(result["cells"][0]["meanMovedShare"], .025)

    def test_matched_audit_is_bound_to_batch_and_recomputed(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            batch = {"cases": [{"caseId": "proposal-ordinary-illustrative-v1", "samples": [{"sampleUnitId": "a", "weight": 1,
                "controlVector": {"a": .5, "b": .5}, "eventVector": {"a": .6, "b": .4}}]}]}
            batch_path = out / "batch.json"; batch_path.write_text(json.dumps(batch))
            canonical = json.dumps(batch, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
            library = out / "library.json"; library.write_text(json.dumps({"hashes": {"pairedBatchSha256": sha256(canonical).hexdigest()}}))
            audit = {"toleranceTV": TOL, "materialTVThreshold": MATERIAL_TV, "current": read_audit(batch_path)}
            audit_path = out / "audit.json"; audit_path.write_text(json.dumps(audit))
            self.assertEqual(impact_quality(library, audit_path=audit_path, batch_path=batch_path)["status"], "exploratory_only")
            audit["current"]["overall"]["scopeCells"] = 42
            audit_path.write_text(json.dumps(audit))
            self.assertEqual(impact_quality(library, audit_path=audit_path, batch_path=batch_path)["status"], "audit_content_does_not_match_batch")
            batch_path.write_text('{}')
            self.assertEqual(impact_quality(library, audit_path=audit_path, batch_path=batch_path)["status"], "audit_does_not_match_library")


if __name__ == "__main__": unittest.main()
