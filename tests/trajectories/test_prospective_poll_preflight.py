import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from scripts.trajectories.prospective_poll_preflight import inspect, REQUIRED_CODE_FILES, ROOT


class ProspectivePollPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        artifact = {"metadata": {"dataCutoff": "2026-12-15"}, "choiceUniverseVersion": "roster-1"}
        p = self.root / "impact.json"; p.write_text(json.dumps(artifact))
        q = self.root / "scenario.json"; q.write_text("{}")
        protocol = self.root / "protocol.md"; protocol.write_text("frozen example protocol")
        digest = lambda path: sha256(path.read_bytes()).hexdigest()
        entries = []
        for name in sorted(REQUIRED_CODE_FILES):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / name).read_bytes())
            entries.append({"path": name, "sha256": digest(target)})
        code = self.root / "code.json"; code.write_text(json.dumps({"schemaVersion": 1, "files": entries}))
        self.plan = {"schemaVersion": 1, "purpose": "prospective_held_out_poll_pair",
            "impactArtifact": {"path": "impact.json", "sha256": digest(p), "dataCutoff": "2026-12-15", "choiceUniverseVersion": "roster-1"},
            "impactFreeze": {"claimedFrozenAt": "2026-12-15T20:00:00Z", "independentReceiptReference": "receipt-1"},
            "protocolFreeze": {"path": "protocol.md", "sha256": digest(protocol), "claimedFrozenAt": "2026-12-15T20:00:00Z", "independentReceiptReference": "protocol-receipt"},
            "codeManifest": {"path": "code.json", "sha256": digest(code), "claimedFrozenAt": "2026-12-15T20:00:00Z", "independentReceiptReference": "code-receipt"},
            "baselinePoll": {"pollId": "base", "pollster": "p", "sourceReference": "source-1", "fieldStart": "2026-12-16", "fieldEnd": "2026-12-17", "claimedReleasedAt": "2026-12-18T10:00:00Z", "choiceUniverseVersion": "roster-1", "shareBasis": "valid_votes"},
            "scenarioFreeze": {"path": "scenario.json", "sha256": digest(q), "claimedFrozenAt": "2026-12-19T10:00:00Z", "independentReceiptReference": "receipt-2"},
            "followupPoll": {"pollId": "follow", "pollster": "p", "sourceReference": "source-2", "fieldStart": "2026-12-20", "fieldEnd": "2026-12-21", "choiceUniverseVersion": "roster-1", "shareBasis": "valid_votes"}}
    def tearDown(self): self.temp.cleanup()

    def test_inventory_does_not_claim_evaluation_or_validate_receipts(self):
        report = inspect(self.plan, root=self.root)
        self.assertEqual(report["status"], "inventory_checks_passed_not_evaluation_approval")
        self.assertEqual(report["blockers"], [])
        self.assertTrue(any("authenticity" in x for x in report["limitations"]))

    def test_rejects_mismatched_metadata_and_late_paris_freeze(self):
        self.plan["impactArtifact"]["dataCutoff"] = "2026-12-14"
        self.plan["impactFreeze"]["claimedFrozenAt"] = "2026-12-15T23:30:00Z"
        self.plan["followupPoll"]["pollId"] = "base"
        blockers = inspect(self.plan, root=self.root)["blockers"]
        self.assertIn("impact_artifact_metadata_mismatch", blockers)
        self.assertIn("impact_freeze_not_before_baseline_fieldwork", blockers)
        self.assertIn("poll_ids_missing_or_identical", blockers)

    def test_scenario_freeze_must_follow_release_and_precede_followup(self):
        self.plan["scenarioFreeze"]["claimedFrozenAt"] = "2026-12-18T09:00:00Z"
        self.assertIn("scenario_freeze_precedes_baseline_release", inspect(self.plan, root=self.root)["blockers"])
        self.plan["scenarioFreeze"]["claimedFrozenAt"] = "2026-12-19T23:30:00Z"
        self.assertIn("scenario_not_frozen_before_followup_fieldwork", inspect(self.plan, root=self.root)["blockers"])

    def test_code_changes_and_late_freeze_are_blocked(self):
        (self.root / next(iter(REQUIRED_CODE_FILES))).write_text("changed")
        self.plan["codeManifest"]["claimedFrozenAt"] = "2026-12-15T23:30:00Z"
        blockers = inspect(self.plan, root=self.root)["blockers"]
        self.assertIn("code_file_missing_or_hash_mismatch", blockers)
        self.assertIn("code_freeze_not_before_baseline_fieldwork", blockers)


if __name__ == "__main__": unittest.main()
