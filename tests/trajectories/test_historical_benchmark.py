from copy import deepcopy
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts.trajectories.historical_benchmark import (
    CAMPAIGN_RISK_TYPES, BenchmarkNotReady, EvidenceContractError, article_identity, build, checked_index,
    check_bundle, derive_readiness, load_training_occurrences, normalize_sources, observation_ledger,
    occurrence_coordinates, reviewed_observation_rows, apply_verified_risk_rows,
    validate_occurrences, week_index,
)
from scripts.trajectories.historical_enrichment import extract_passages, read_jsonl
from scripts.trajectories.historical_events import DEFAULT_OUT


class EvidencePassageTests(unittest.TestCase):
    def test_candidate_table_context_and_footnote_links_survive_extraction(self):
        html = '''<h2>Campaign</h2><table><tr><td>Anne Hidalgo</td><td>Elle annonce sa candidature le 12 septembre 2021 dans un discours public.<sup><a href="#cite_note-1">[1]</a></sup></td></tr></table>
        <div class="reflist"><ol><li id="cite_note-1">Publisher <a href="https://example.org/report">report</a></li></ol></div>'''
        payload = {"parse": {"title": "Election", "revid": 123, "text": html}}
        rows = extract_passages(payload, {"id": "election", "campaignIds": ["test"]})
        self.assertEqual(len(rows), 1)
        self.assertIn("Anne Hidalgo", rows[0]["tableContext"])
        self.assertEqual(rows[0]["citedPublisherUrls"], ["https://example.org/report"])
        self.assertEqual(rows[0]["reviewStatus"], "unreviewed")


class HistoricalBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = DEFAULT_OUT
        cls.rows = json.loads((cls.out / "annotations/occurrences.json").read_text())["occurrences"]
        cls.actors = json.loads((cls.out / "annotations/actors.json").read_text())["actors"]
        cls.campaigns = json.loads((cls.out / "campaigns.json").read_text())["campaigns"]
        cls.policy = json.loads((cls.out / "evaluation-policy.json").read_text())
        cls.sources = normalize_sources(cls.out, cls.rows)

    def validate(self, rows):
        validate_occurrences(rows, self.actors, self.sources, self.campaigns)

    def row(self, suffix):
        return deepcopy(next(r for r in self.rows if r["occurrenceId"].endswith(":" + suffix)))

    def test_real_annotations_reference_valid_evidence_and_registered_input_shapes(self):
        self.validate(self.rows)
        self.assertGreaterEqual(len(self.rows), 40)

    def test_dangling_evidence_rejected(self):
        row = self.row("macron-declares")
        row["evidence"][0]["sourceRecordId"] = "missing"
        with self.assertRaisesRegex(EvidenceContractError, "Unknown or duplicate evidence"):
            self.validate([row])

    def test_unknown_actor_rejected(self):
        row = self.row("macron-declares")
        row["actorIds"] = ["invented-actor"]
        with self.assertRaisesRegex(EvidenceContractError, "Unknown or duplicate actors"):
            self.validate([row])

    def test_duplicate_occurrence_rejected(self):
        with self.assertRaisesRegex(EvidenceContractError, "Duplicate occurrenceId"):
            self.validate([self.rows[0], self.rows[0]])

    def test_non_candidacy_cannot_be_relabelled_withdrawal(self):
        row = self.row("bayrou-not-running")
        row["mapping"].update(status="supported", eventType="withdrawal", generationMode="campaign_dependent")
        with self.assertRaisesRegex(EvidenceContractError, "Observed semantics"):
            self.validate([row])

    def test_interviews_cannot_be_relabelled_debate(self):
        row = self.row("france2-interviews-april05")
        self.assertEqual(row["mapping"]["eventType"], "campaign_interview")
        self.assertEqual(row["mapping"]["status"], "supported")
        row["mapping"].update(status="supported", eventType="debate", generationMode="campaign_dependent", details={"debate_id": "invented"})
        with self.assertRaisesRegex(EvidenceContractError, "Observed semantics"):
            self.validate([row])

    def test_charging_is_not_a_legal_decision_or_disqualification(self):
        row = self.row("fillon-charged")
        row["mapping"].update(status="supported", eventType="decision_issued", generationMode="planned_sequence")
        with self.assertRaisesRegex(EvidenceContractError, "Observed semantics"):
            self.validate([row])

    def test_six_targeted_mappings_preserve_the_missing_campaign_distinctions(self):
        expected = {"hollande-not-running": "non_candidacy", "bayrou-not-running": "non_candidacy",
                    "valls-primary-entry": "primary_candidacy", "jadot-agreement-ratified": "agreement_ratified",
                    "fillon-charged": "charge_issued", "attal-retirement-disclosure": "proposal"}
        for suffix, kind in expected.items():
            row = self.row(suffix)
            self.validate([row])
            self.assertEqual(row["mapping"]["eventType"], kind)
            self.assertEqual(row["mapping"]["status"], "supported")
            self.assertEqual(row["review"]["independentStatus"], "pending")
        surrogate = self.row("attal-retirement-disclosure")
        self.assertEqual(surrogate["actorIds"], ["emmanuel-macron"])
        self.assertEqual(surrogate["mapping"]["details"]["announcer_id"], "gabriel-attal")
        self.assertEqual(self.row("fillon-charged")["mapping"]["stage"], "charged")
        presentation = next(r for r in self.rows if r["observedType"] == "policy_proposal" and "retirement" in r["occurrenceId"])
        self.assertEqual(surrogate["mapping"]["details"]["proposal_id"], presentation["mapping"]["details"]["proposal_id"])
        self.assertNotEqual(surrogate["occurrenceId"], presentation["occurrenceId"])

    def test_surrogate_attribution_cannot_be_dropped_or_given_an_unknown_actor(self):
        for announcer in (None, "invented-actor", "emmanuel-macron"):
            row = self.row("attal-retirement-disclosure")
            if announcer is None:
                row["mapping"]["details"].pop("announcer_id")
            else:
                row["mapping"]["details"]["announcer_id"] = announcer
            with self.assertRaises(EvidenceContractError):
                self.validate([row])

    def test_charge_mapping_cannot_lose_its_case_or_claim_a_decision_stage(self):
        for field, value in (("threadId", "different-case"), ("stage", "decision")):
            row = self.row("fillon-charged")
            row["mapping"][field] = value
            with self.assertRaisesRegex(EvidenceContractError, "registered resulting stage"):
                self.validate([row])

    def test_no_self_certified_independent_review(self):
        row = self.row("macron-declares")
        row["review"].update(status="independently_accepted", independentStatus="accepted", independentReviewer="codex")
        with self.assertRaisesRegex(EvidenceContractError, "self-certified"):
            self.validate([row])

    def test_event_cannot_move_outside_its_campaign_window(self):
        row = self.row("macron-declares")
        row["occurred"].update(startDate="2030-01-01", endDate="2030-01-01")
        with self.assertRaisesRegex(EvidenceContractError, "outside observation window"):
            self.validate([row])

    def test_source_time_cannot_be_promoted_without_availability_evidence(self):
        row = self.row("macron-declares")
        row["firstKnownAt"] = "2016-11-16T12:00:00+01:00"
        with self.assertRaisesRegex(EvidenceContractError, "Unsupported availability"):
            self.validate([row])

    def test_no_authored_rate_fit_flag(self):
        row = self.row("macron-declares")
        row["rateFitEligible"] = True
        with self.assertRaisesRegex(EvidenceContractError, "must be derived"):
            self.validate([row])

    def test_tracking_only_url_normalization_preserves_meaningful_queries(self):
        one = article_identity("https://EXAMPLE.org/report?id=1&utm_source=test#paragraph")
        self.assertEqual(one, article_identity("https://example.org/report?id=1"))
        self.assertNotEqual(one[0], article_identity("https://example.org/report?id=2")[0])
        self.assertNotEqual(one[0], article_identity("http://example.org/report?id=1")[0])

    def test_missing_and_partial_source_days_are_never_reviewed_zeroes(self):
        ledger = observation_ledger(self.campaigns, json.loads((self.out / "manifest.json").read_text()), json.loads((self.out / "source-probes.json").read_text()))
        self.assertTrue(any(r["collectionStatus"] == "missing_daily_container" for r in ledger))
        self.assertTrue(any(r["collectionStatus"] == "partial_archive_probe" for r in ledger))
        self.assertTrue(all(not r["reviewedZero"] and r["eligibleExposureDays"] is None for r in ledger))

    def test_publication_and_processing_metadata_are_not_occurrence_times(self):
        metadata = [r for r in self.sources if r["kind"] == "gdelt_article_metadata"]
        self.assertTrue(all(r["occurredAt"] is None and r["firstKnownAt"] is None for r in metadata))
        checked_index(self.sources, "sourceRecordId")

    def test_sparse_evidence_does_not_pass_incidence_or_asof_gates(self):
        observations = [{"campaignId": "fr-presidential-2017", "date": "2017-01-01", "completeEventCensus": False, "observationStatus": "curated_selection_only"}]
        risk = [{"campaignId": "fr-presidential-2017", "verifiedAtRiskExposure": None, "statusHistoryComplete": False}]
        readiness = derive_readiness(self.rows, observations, self.policy, risk)
        self.assertFalse(readiness["incidenceReady"])
        self.assertFalse(readiness["asOfReady"])
        self.assertIn("continuous_observation_panel_incomplete", readiness["incidenceBlockers"])
        self.assertIn("first_known_times_unverified", readiness["asOfBlockers"])

    def test_full_builder_and_training_loader_keep_evaluation_gated(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "events"
            shutil.copytree(self.out, out, ignore=shutil.ignore_patterns("raw", "benchmark"))
            report = build(out)
            self.assertTrue(report["readiness"]["contractValid"])
            self.assertFalse(report["readiness"]["incidenceReady"])
            with self.assertRaises(BenchmarkNotReady):
                load_training_occurrences(out)
            self.assertEqual(report, check_bundle(out))
            compiled = read_jsonl(out / "benchmark/prepared-replay-inputs.jsonl")
            self.assertTrue(any(r["sequenceRole"] == "follow_up" for r in compiled))
            self.assertTrue(all(not r["rateFitEligible"] for r in compiled))
            target = out / "benchmark/prepared-replay-inputs.jsonl"
            target.write_text(target.read_text() + "\n")
            with self.assertRaisesRegex(EvidenceContractError, "output changed"):
                check_bundle(out)

    def test_completed_review_inputs_can_open_canonical_readiness_gate(self):
        """Synthetic evidence exercises the positive path, not historical truth."""
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "events"
            shutil.copytree(self.out, out, ignore=shutil.ignore_patterns("raw", "benchmark"))
            (out / "benchmark").mkdir()
            shutil.copy2(self.out / "benchmark/counting-policy-presidential-20-week-v2.json",
                         out / "benchmark/counting-policy-presidential-20-week-v2.json")
            occurrence_path = out / "annotations/occurrences.json"
            document = json.loads(occurrence_path.read_text())
            targets = set(self.policy["targetCampaignIds"])
            for row in document["occurrences"]:
                if row["campaignId"] in targets and row["review"]["status"] != "excluded":
                    row["review"].update(status="independently_accepted", independentStatus="accepted",
                                         independentReviewer="independent-fixture-reviewer")
            occurrence_path.write_text(json.dumps(document))
            counts = Counter((row["campaignId"], row["occurred"]["startDate"])
                             for row in document["occurrences"] if row["campaignId"] in targets
                             and row["review"]["status"] == "independently_accepted")
            domains = [row["domain"] for row in json.loads((out / "source-panel.json").read_text())["sources"]]
            policy_id = json.loads((out / "benchmark/counting-policy-presidential-20-week-v2.json").read_text())["policyId"]
            reviewed = []
            for campaign in self.campaigns:
                if campaign["id"] not in targets:
                    continue
                first, last = date.fromisoformat(campaign["start"]), date.fromisoformat(campaign["end"])
                for offset in range((last - first).days + 1):
                    stamp = (first + timedelta(days=offset)).isoformat()
                    total = counts[campaign["id"], stamp]
                    reviewed.append({"campaignId": campaign["id"], "date": stamp, "policyId": policy_id,
                                     "completeObservedTotal": total, "reviewedZero": total == 0,
                                     "panelComplete": True, "independentStatus": "accepted",
                                     "coderId": "fixture-coder-one", "secondCoderId": "fixture-coder-two",
                                     "sourceReceipts": [f"fixture-search:{campaign['id']}:{stamp}"],
                                     "sourceFrameVerified": True, "searchStoppingRuleSatisfied": True,
                                     "sourcesChecked": domains, "unverifiedSourceDomains": []})
            completion = out / "completion"
            completion.mkdir(exist_ok=True)
            panel_path = completion / "reviewed-daily-panel.jsonl"
            panel_path.write_text("".join(json.dumps(row) + "\n" for row in reviewed))
            preliminary = build(out)
            self.assertTrue(preliminary["readiness"]["countReady"])
            self.assertFalse(preliminary["readiness"]["incidenceReady"])
            self.assertEqual(preliminary["readiness"]["incompleteTargetDays"], 0)
            risk_rows = read_jsonl(out / "benchmark/risk-register.jsonl")
            verified = []
            campaign_index = {row["id"]: row for row in self.campaigns}
            for row in risk_rows:
                campaign = campaign_index[row["campaignId"]]
                days = (date.fromisoformat(campaign["end"]) - date.fromisoformat(campaign["start"])).days + 1
                verified.append({"campaignId": row["campaignId"], "actorId": row["actorId"],
                                 "policyId": self.policy["policyId"], "statusHistoryComplete": True,
                                 "statusHistory": [{"startDate": campaign["start"], "endDate": campaign["end"],
                                                    "status": "active"}],
                                 "verifiedAtRiskExposure": {kind: days for kind in CAMPAIGN_RISK_TYPES},
                                 "reviewerId": "fixture-risk-reviewer-one",
                                 "independentReviewerId": "fixture-risk-reviewer-two",
                                 "sourceReceipts": [f"fixture-risk:{row['campaignId']}:{row['actorId']}"]})
            risk_path = completion / "verified-risk-exposure.jsonl"
            risk_path.write_text("".join(json.dumps(row) + "\n" for row in verified))
            report = build(out)
            self.assertTrue(report["readiness"]["incidenceReady"])
            self.assertFalse(report["readiness"]["asOfReady"])
            self.assertEqual(report["readiness"]["unverifiedRiskRows"], 0)
            self.assertEqual(report, check_bundle(out))
            self.assertTrue(load_training_occurrences(out))
            panel_path.write_text(panel_path.read_text() + "\n")
            with self.assertRaisesRegex(EvidenceContractError, "review input changed"):
                check_bundle(out)

    def test_review_inputs_reject_false_coverage_and_risk_attestations(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "completion").mkdir()
            (out / "benchmark").mkdir()
            (out / "source-panel.json").write_text((self.out / "source-panel.json").read_text())
            (out / "benchmark/counting-policy-presidential-20-week-v2.json").write_text(
                (self.out / "benchmark/counting-policy-presidential-20-week-v2.json").read_text())
            row = {"campaignId": "fr-presidential-2017", "date": "2017-01-01",
                   "policyId": "fr-presidential-20w-counting-v2", "panelComplete": True,
                   "completeObservedTotal": 0, "reviewedZero": True, "independentStatus": "accepted",
                   "coderId": "same", "secondCoderId": "same", "sourceReceipts": ["fixture"],
                   "sourceFrameVerified": True, "searchStoppingRuleSatisfied": True,
                   "sourcesChecked": [source["domain"] for source in json.loads((out / "source-panel.json").read_text())["sources"]],
                   "unverifiedSourceDomains": []}
            path = out / "completion/reviewed-daily-panel.jsonl"
            path.write_text(json.dumps(row) + "\n")
            with self.assertRaisesRegex(EvidenceContractError, "distinct named reviewers"):
                reviewed_observation_rows(out, self.campaigns, [], self.policy)
            row["secondCoderId"] = "different"
            row["sourcesChecked"].pop()
            path.write_text(json.dumps(row) + "\n")
            with self.assertRaisesRegex(EvidenceContractError, "source frame is incomplete"):
                reviewed_observation_rows(out, self.campaigns, [], self.policy)
            risk = [{"campaignId": "fr-presidential-2017", "actorId": "candidate",
                     "verifiedAtRiskExposure": None, "statusHistoryComplete": False}]
            risk_row = {"campaignId": "fr-presidential-2017", "actorId": "candidate",
                        "policyId": self.policy["policyId"], "statusHistoryComplete": True,
                        "reviewerId": "one", "independentReviewerId": "two", "sourceReceipts": ["fixture"],
                        "statusHistory": [{"startDate": "2016-09-01", "endDate": "2017-05-06", "status": "active"}],
                        "verifiedAtRiskExposure": {kind: 0 for kind in CAMPAIGN_RISK_TYPES}}
            risk_path = out / "completion/verified-risk-exposure.jsonl"
            risk_path.write_text(json.dumps(risk_row) + "\n")
            with self.assertRaisesRegex(EvidenceContractError, "does not cover the campaign"):
                apply_verified_risk_rows(out, risk, self.campaigns, self.policy)
            risk_row["statusHistory"][0]["endDate"] = "2017-05-07"
            risk_row["verifiedAtRiskExposure"].pop(next(iter(CAMPAIGN_RISK_TYPES)))
            risk_path.write_text(json.dumps(risk_row) + "\n")
            with self.assertRaisesRegex(EvidenceContractError, "every campaign event type"):
                apply_verified_risk_rows(out, risk, self.campaigns, self.policy)

    def test_date_intervals_do_not_silently_acquire_one_week_or_phase(self):
        row = self.row("runoff-debate")
        row["occurred"].update(startDate="2017-04-22", endDate="2017-04-27", precision="day_interval")
        campaign = next(c for c in self.campaigns if c["id"] == "fr-presidential-2017")
        result = occurrence_coordinates(row, campaign)
        self.assertIsNone(result["weekIndex"])
        self.assertEqual(result["phase"], "uncertain")


if __name__ == "__main__":
    unittest.main()
