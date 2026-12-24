import unittest

from scripts.trajectories.snapshot_event_log import build_event_rate_report
from scripts.trajectories.occurrence_records import group_occurrences


def row(key, story, category="debate", day="2026-09-10", **extra):
    return {"id": key, "storyId": story, "category": category, "occurredAt": day, **extra}


def report(events):
    return build_event_rate_report({"events": events}, window_start="2026-09-01",
                                   window_end="2026-11-30", predictive_replicates=50)


class SnapshotEventLogTests(unittest.TestCase):
    def test_shared_story_is_not_proof_of_one_occurrence(self):
        result = report([row("e1", "same"), row("e2", "same", day="2026-10-10"), row("e3", "single")])
        self.assertEqual(result["occurrenceCount"], 1)
        self.assertEqual(result["identity"]["exclusions"][0]["eventIds"], ["e1", "e2"])
        self.assertEqual(result["campaignWeeks"], 13)

    def test_explicit_coding_can_merge_reports_or_split_a_thread(self):
        groups, excluded = group_occurrences([
            row("e1", "thread", occurrenceId="first"),
            row("e2", "thread", occurrenceId="first"),
            row("e3", "thread", day="2026-10-10", occurrenceId="second"),
        ])
        self.assertEqual(len(groups), 2)
        self.assertEqual(len(groups["coded:first"]), 2)
        self.assertFalse(excluded)

    def test_conflicting_occurrence_coding_is_quarantined(self):
        groups, excluded = group_occurrences([
            row("e1", "s1", occurrenceId="one"),
            row("e2", "s2", category="statement", occurrenceId="one"),
        ])
        self.assertFalse(groups)
        self.assertEqual(excluded[0]["reason"], "conflicting_occurrence_category_or_date")

    def test_exposure_includes_quiet_boundaries_and_partial_weeks(self):
        result = report([row("e1", "s1")])
        self.assertEqual(len(result["countDiagnostics"]["weeklyCounts"]), 13)
        self.assertEqual(result["campaignWeeks"], 13)
        partial = build_event_rate_report({"events": [row("e1", "s1")]},
                                         window_start="2026-09-01", window_end="2026-09-10")
        self.assertEqual(partial["countDiagnostics"]["weeklyExposureDays"], [7, 3])
        self.assertNotIn("varianceToMean", partial["countDiagnostics"])

    def test_rejects_missing_dates_duplicate_rows_and_outside_window(self):
        for events in ([{"id": "e1", "category": "debate"}],
                       [row("e1", "s1"), row("e1", "s1")],
                       [row("e1", "s1", day="2026-12-01")]):
            with self.assertRaises(ValueError):
                report(events)

    def test_policy_cannot_claim_an_exposure_different_from_the_report(self):
        with self.assertRaisesRegex(ValueError, "observation policy"):
            build_event_rate_report(
                {"events": [row("e1", "s1")]}, window_start="2026-09-01", window_end="2026-11-30",
                observation_policy={"schemaVersion": 1, "windowStart": "2026-09-02",
                                    "windowEnd": "2026-11-30",
                                    "identityPolicy": "explicit-occurrence-or-singleton-row-v1"},
            )


if __name__ == "__main__":
    unittest.main()
