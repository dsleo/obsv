"""Coverage and chronology regressions for the historical completion work."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.trajectories.historical_enrichment import extract_passages
from scripts.trajectories.historical_multiwindow_comparison import build, compare_qualified_campaigns
from scripts.trajectories.historical_source_acquisition import inspect_html, reclassify_receipt
from scripts.trajectories.historical_window_completion import possible_dates, validated_window_rows, write_review_templates
from scripts.trajectories.reconcile_daily_observation_panel import reconcile as reconcile_panel
from scripts.trajectories.reconcile_blind_review_passes import (
    compare as compare_blind_reviews,
    packet_coverage,
    validate_review_file_scope,
    verify_frozen_inputs,
)

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"


class SourceEvidenceTests(unittest.TestCase):
    def test_http_success_does_not_make_soft_404_or_homepage_into_evidence(self):
        metadata, _ = inspect_html(b'<html><title>No Page Found</title><body>Missing</body></html>')
        self.assertEqual(metadata["accessStatus"], "soft_404_not_evidence")
        row = reclassify_receipt({"requestedUrl": "https://example.org/2007/article", "resolvedUrl": "https://example.org/",
                                  "httpStatus": 200, "title": "Latest news", "accessStatus": "html_retrieved_claim_review_pending"})
        self.assertEqual(row["accessStatus"], "homepage_redirect_not_evidence")

    def test_access_challenge_and_substantial_text_remain_unverified(self):
        metadata, _ = inspect_html(b'<html><title>Verify you are human</title><body>Challenge</body></html>')
        self.assertEqual(metadata["accessStatus"], "access_challenge")
        metadata, _ = inspect_html(('<article>' + 'A public article body. ' * 30 + '</article>').encode())
        self.assertEqual(metadata["accessStatus"], "html_retrieved_claim_review_pending")
        self.assertNotIn("independently_accepted", metadata.values())

    def test_english_secondary_source_keeps_english_provenance(self):
        payload = {"parse": {"title": "Test", "revid": 123,
            "text": '<p>On 15 February 2012 a candidate announced a campaign bid with a public television appearance. <a href="/wiki/France">France</a></p>'}}
        rows = extract_passages(payload, {"id": "english-source", "campaignIds": ["fr-presidential-2012"], "baseUrl": "https://en.wikipedia.org"})
        self.assertTrue(rows[0]["pageUrl"].startswith("https://en.wikipedia.org/"))
        self.assertEqual(rows[0]["entityUrls"], ["https://en.wikipedia.org/wiki/France"])

    def test_date_mentions_are_windowed_discovery_not_verified_onsets(self):
        window = {"start": "2011-12-04", "end": "2012-04-21"}
        anchors = possible_dates('15 February 2012; February 16, 2012; 17 février 2012; 22 avril 2012', window)
        self.assertEqual({r["possibleDate"] for r in anchors}, {"2012-02-15", "2012-02-16", "2012-02-17"})
        self.assertTrue(all("not_onset_verified" in r["basis"] for r in anchors))
        self.assertEqual(possible_dates('22 avril 2007', window), [])
        self.assertEqual(possible_dates('5 décembre', window, annual_page=True), [])
        self.assertEqual(possible_dates('5 décembre', window)[0]["possibleDate"], '2011-12-05')

    def test_review_sheet_does_not_prefill_zeros_or_overwrite_a_reviewer(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            definitions = [{"id": "window", "start": "2012-01-01"}]
            write_review_templates(out, definitions, {}, "frozen-policy")
            path = out / "independent-review/window-day-coding.csv"
            import csv
            with path.open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 140)
            self.assertTrue(all(row["completeObservedTotal"] == row["reviewedZero"] == "" for row in rows))
            path.write_text("reviewer work in progress")
            write_review_templates(out, definitions, {}, "frozen-policy")
            self.assertEqual(path.read_text(), "reviewer work in progress")


class CompletionGateTests(unittest.TestCase):
    def test_source_access_reconciliation_preserves_unknown_daily_counts(self):
        canonical_output = EVENTS / "completion/daily-observation-panel-reconciled.jsonl"
        original_artifact = canonical_output.read_bytes() if canonical_output.exists() else None
        with tempfile.TemporaryDirectory() as temp:
            summary = reconcile_panel(EVENTS, output_dir=Path(temp))
            output = Path(temp) / "daily-observation-panel-reconciled.jsonl"
            rows = [json.loads(line) for line in output.read_text().splitlines()]
        self.assertEqual(summary["targetPanelDays"], {"fr-presidential-2017": 249, "fr-presidential-2022": 236})
        self.assertEqual(summary["daysInsideTwentyWeekCompletionSubset"],
                         {"fr-presidential-2017": 140, "fr-presidential-2022": 140})
        self.assertEqual(summary["sourceFrameCompleteDays"], {"fr-presidential-2017": 0, "fr-presidential-2022": 0})
        self.assertIn("benchmark/observations.jsonl.gz", summary["liveInputSHA256"])
        self.assertIn("scripts/trajectories/ontology.py", summary["liveCodeSHA256"])
        self.assertEqual(len(rows), 485)
        for row in rows:
            self.assertFalse(row["panelComplete"])
            self.assertIsNone(row["completeObservedTotal"])
            self.assertEqual(row["independentStatus"], "pending")
        target = next(row for row in rows if row["campaignId"] == "fr-presidential-2017"
                      and row["date"] == "2017-02-06")
        self.assertGreater(target["coverageEvidenceReconciliation"]["auditEvidenceCount"], 0)
        self.assertFalse(target["coverageEvidenceReconciliation"]["canSupportZero"])
        outside_completion = next(row for row in rows if row["campaignId"] == "fr-presidential-2017"
                                 and row["date"] == "2016-10-01")
        self.assertFalse(outside_completion["completionPanelDay"])
        self.assertIsNone(outside_completion["completeObservedTotal"])
        self.assertEqual(canonical_output.read_bytes() if canonical_output.exists() else None, original_artifact)

    def test_blind_coding_reconciliation_covers_packet_without_accepting_proposals(self):
        canonical_output = EVENTS / "completion/blind-coding-crosspass-reconciliation.json"
        original_artifact = canonical_output.read_bytes() if canonical_output.exists() else None
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "coding-reconciliation.json"
            report = compare_blind_reviews(EVENTS, output_path=output)
            serialized = output.read_bytes()
        coverage = report["frPresidential2022PacketCoverage"]
        self.assertEqual(coverage["packetRows"], 776)
        self.assertTrue(coverage["completePacketTriage"])
        self.assertEqual(coverage["missingSourceIds"], [])
        self.assertEqual(coverage["unexpectedSourceIds"], [])
        self.assertEqual(len(coverage["duplicateReviewSourceIds"]), 26)
        for campaign in report["campaigns"].values():
            if campaign.get("status") == "cross_pass_proposals_compared_human_adjudication_pending":
                self.assertFalse(campaign["canonicalMutationAuthorized"])
        split_event = next(row for row in report["campaigns"]["fr-presidential-2017"]["disagreements"]
                           if row["sourceRecordId"] == "wcep:99d9f050546a8835c17f78ec")
        self.assertEqual({proposal["date"] for proposal in split_event["firstPassOccurrenceProposals"]},
                         {"2017-02-20", "2017-02-21"})
        self.assertEqual({proposal["date"] for proposal in split_event["secondPassOccurrenceProposals"]},
                         {"2017-02-21"})
        self.assertTrue(serialized)
        self.assertEqual(canonical_output.read_bytes() if canonical_output.exists() else None, original_artifact)

    def test_blind_reconciliation_output_is_stable_across_hash_seeds(self):
        code = (
            "from pathlib import Path; import sys; "
            "from scripts.trajectories.reconcile_blind_review_passes import compare; "
            "compare(Path(sys.argv[1]), output_path=Path(sys.argv[2]))"
        )
        with tempfile.TemporaryDirectory() as temp:
            outputs = []
            for seed in ("1", "2", "3"):
                path = Path(temp) / f"seed-{seed}.json"
                env = dict(os.environ, PYTHONHASHSEED=seed)
                subprocess.run([sys.executable, "-c", code, str(EVENTS), str(path)],
                               check=True, env=env, capture_output=True, text=True)
                outputs.append(path.read_bytes())
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[1], outputs[2])

    def test_blind_packet_hash_and_unexpected_ids_are_enforced(self):
        with tempfile.TemporaryDirectory() as temp:
            events = Path(temp)
            for relative in (
                "completion/blind-review-inputs/fr-presidential-2022.jsonl",
                "benchmark/counting-policy-presidential-20-week-v2.json",
                "benchmark/observation-protocol-v2.json",
            ):
                target = events / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((EVENTS / relative).read_bytes())
            self.assertIn("completion/blind-review-inputs/fr-presidential-2022.jsonl",
                          verify_frozen_inputs(events, "fr-presidential-2022"))
            packet = events / "completion/blind-review-inputs/fr-presidential-2022.jsonl"
            packet.write_bytes(packet.read_bytes() + b"{}\n")
            with self.assertRaisesRegex(ValueError, "Blind coding inputs changed"):
                verify_frozen_inputs(events, "fr-presidential-2022")
        coverage = packet_coverage({"known"}, [("review.jsonl", [
            {"sourceRecordId": "known"}, {"sourceRecordId": "injected"},
        ])])
        self.assertFalse(coverage["completePacketTriage"])
        self.assertEqual(coverage["unexpectedSourceIds"], ["injected"])

    def test_supplemental_review_scope_and_claims_are_required(self):
        scope = {"recordKind": "review_scope", "inputSHA256": "packet", "policySHA256": "policy",
                 "canonicalAnnotationAccessed": False, "priorReviewFilesAccessed": False, "sourceOnly": True}
        valid = [scope, {"sourceRecordId": "known", "coverageProof": False,
                         "independentStatus": "pending", "countEligible": False}]
        validate_review_file_scope("valid.jsonl", valid, packet_sha256="packet", policy_sha256="policy")
        for field, value, message in (
            ("inputSHA256", None, "packet binding"),
            ("policySHA256", "wrong", "policy binding"),
        ):
            mutated = [dict(scope, **{field: value}), dict(valid[1])]
            with self.assertRaisesRegex(ValueError, message):
                validate_review_file_scope("mutated.jsonl", mutated,
                                           packet_sha256="packet", policy_sha256="policy")
        for field in ("coverageProof", "independentAcceptance"):
            mutated = [dict(scope), dict(valid[1], **{field: True})]
            with self.assertRaisesRegex(ValueError, "Prohibited acceptance or coverage"):
                validate_review_file_scope("mutated.jsonl", mutated,
                                           packet_sha256="packet", policy_sha256="policy")

    def test_two_coder_names_and_zero_counts_do_not_replace_source_coverage(self):
        with tempfile.TemporaryDirectory() as temp:
            events = Path(temp)
            (events / "annotations").mkdir()
            (events / "benchmark").mkdir()
            (events / "annotations/actors.json").write_text('{"actors": []}')
            (events / "annotations/occurrences.json").write_text('{"occurrences": []}')
            (events / "source-panel.json").write_text('{"sources": [{"domain": "example.org"}]}')
            (events / "benchmark/counting-policy-presidential-20-week-v2.json").write_text('{"policyId": "frozen"}')
            window = {"id": "test", "start": "2012-01-01", "end": "2012-01-01"}
            row = {"campaignId": "test", "date": "2012-01-01", "policyId": "frozen",
                   "completeObservedTotal": 0, "panelComplete": True, "independentStatus": "accepted",
                   "sourceReceipts": ["test-receipt"], "coderId": "coder-one", "secondCoderId": "coder-two", "reviewedZero": True}
            with self.assertRaisesRegex(ValueError, "source frame"):
                validated_window_rows(events, window, [row])
            row.update(sourceFrameVerified=True, searchStoppingRuleSatisfied=True,
                       sourcesChecked=["example.org"], unverifiedSourceDomains=[])
            self.assertEqual(validated_window_rows(events, window, [row]), [])
            row["secondCoderId"] = "coder-one"
            with self.assertRaisesRegex(ValueError, "Unverified daily"):
                validated_window_rows(events, window, [row])

    def test_multiwindow_attempt_without_reviewed_panels_has_no_fabricated_scores(self):
        with tempfile.TemporaryDirectory() as temp:
            events = Path(temp)
            for name in ("campaigns.json", "source-panel.json", "annotations/actors.json", "annotations/occurrences.json",
                         "benchmark/france-non-election-windows.json", "benchmark/counting-policy-presidential-20-week-v2.json"):
                path = events / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.symlink_to(EVENTS / name)
            (events / "completion").mkdir()
            with redirect_stdout(io.StringIO()):
                report = build(events)
            self.assertEqual(report["qualifiedCampaigns"], [])
            self.assertEqual(report["crossCampaignComparisons"], [])
            self.assertEqual(len(report["excludedWindows"]), 6)
            self.assertTrue(report["status"].startswith("blocked_"))
            self.assertEqual(report["option2"], "deferred")

    def test_cross_campaign_coefficients_never_fit_test_targets(self):
        training = {"id": "earlier", "start": "2006-12-03", "streams": {
            "campaign_dependent": [0, 1] * 10, "planned_sequence_arrivals": [1] * 20}}
        test = {"id": "later", "start": "2011-12-04", "streams": {
            "campaign_dependent": [1] * 20, "planned_sequence_arrivals": [2] * 20}}
        original = compare_qualified_campaigns([test, training])
        changed = deepcopy(test)
        changed["streams"]["campaign_dependent"][19] = 4
        updated = compare_qualified_campaigns([training, changed])
        self.assertEqual(len(original), 2)
        for before, after in zip(original, updated):
            self.assertEqual(before["trainingCampaigns"], ["earlier"])
            self.assertEqual(before["scoredWeeks"], 19)
            self.assertEqual(before["weekly"][0], after["weekly"][0])
        self.assertEqual(compare_qualified_campaigns([training]), [])


if __name__ == "__main__":
    unittest.main()
