import copy
import json
from pathlib import Path
import tempfile
import unittest

from scripts.trajectories.merge_context_batches import merge
from scripts.trajectories.build_impact_precompute import build_precompute_artifact

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/trajectories/impact-library/paired-context-debate-2042-v3.json"


class MergeContextBatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.original = json.loads(SOURCE.read_text())
        self.one = self.root / "one.json"; self.one.write_text(json.dumps(self.original))
        self.two = self.root / "two.json"

    def tearDown(self): self.temp.cleanup()

    def test_distinct_contexts_keep_per_batch_provenance(self):
        second = copy.deepcopy(self.original)
        second["contextCases"][0]["contextBinding"]["subjectId"] = "different-event"
        second["metadata"]["studySha256"] = "a" * 64
        self.two.write_text(json.dumps(second))
        result = merge([self.one, self.two])
        self.assertEqual(len(result["contextCases"]), 2)
        self.assertEqual(len({row["caseId"] for row in result["contextCases"]}), 2)
        self.assertEqual(result["metadata"]["contextBatchProvenance"][1]["studySha256"], "a" * 64)
        self.assertNotIn("studySha256", result["metadata"])
        build_precompute_artifact(result, bootstrap_replicates=2)

    def test_duplicate_context_and_mismatched_roster_are_rejected(self):
        self.two.write_text(json.dumps(self.original))
        with self.assertRaisesRegex(ValueError, "duplicate occurrence context"):
            merge([self.one, self.two])
        second = copy.deepcopy(self.original)
        second["metadata"]["choiceUniverseVersion"] = "different"
        self.two.write_text(json.dumps(second))
        with self.assertRaises(ValueError):
            merge([self.one, self.two])


if __name__ == "__main__": unittest.main()
