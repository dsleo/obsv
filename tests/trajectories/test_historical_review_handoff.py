import csv
import tempfile
import unittest
from pathlib import Path
from scripts.trajectories.prepare_historical_review_handoff import EVENTS, prepare


class HistoricalReviewHandoffTests(unittest.TestCase):
    def test_blind_worklist_has_no_prepopulated_counts_or_review_decisions(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "handoff"
            report = prepare(EVENTS, out)
            self.assertEqual(report["status"], "blank_worklists_not_reviewed_evidence")
            self.assertEqual(report["counts"]["sourceSearchRows"], report["counts"]["campaignDays"] * report["counts"]["declaredDomains"])
            with (out / "blind-day-worklist.csv").open(newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), report["counts"]["campaignDays"])
            self.assertTrue(all(not row["observedCount"] and not row["reviewStatus"] and not row["coderId"] for row in rows))
            self.assertNotIn("occurrenceId", rows[0])
            with self.assertRaises(FileExistsError): prepare(EVENTS, out)


if __name__ == "__main__": unittest.main()
