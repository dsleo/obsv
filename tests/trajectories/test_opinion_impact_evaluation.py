import unittest
import json
from datetime import date
from pathlib import Path

from scripts.trajectories.evaluate_opinion_impacts import build_current_readiness_report, screen_post_cutoff_pairs


class OpinionImpactEvaluationReadinessTests(unittest.TestCase):
    def test_readiness_includes_incoming_panel_but_keeps_cutoff_gate_closed(self):
        report = build_current_readiness_report()
        panel = report["incomingPollPanel"]
        source = json.loads(Path(panel["path"]).read_text(encoding="utf-8"))
        self.assertEqual(panel["pollCount"], len(source["polls"]))
        self.assertGreater(panel["exactCatalogRosterPollCount"], 0)
        self.assertGreater(panel["samePollsterNonOverlappingExactRosterPairsWithin45Days"], 0)
        self.assertEqual(panel["eligibleHeldOutPairCount"], 0)
        self.assertEqual(report["eligiblePollPairCount"], 0)
        self.assertEqual(report["status"], "blocked_no_eligible_poll_pairs")
        self.assertEqual(report["pairedArtifactScreen"]["dataCutoff"], "2026-12-15")

    def test_paired_artifact_screen_requires_post_cutoff_exact_roster_and_pollster(self):
        def poll(start, end, pollster, shares):
            return {"id": start, "round": "first", "fieldworkStart": start, "fieldworkEnd": end, "pollster": pollster, "candidateShares": shares}
        polls = [poll("2026-12-15", "2026-12-16", "p", {"a": 1}),
                 poll("2026-12-17", "2026-12-18", "p", {"a": 1}),
                 poll("2026-12-19", "2026-12-20", "p", {"a": 1}),
                 poll("2026-12-22", "2026-12-23", None, {"a": 1}),
                 poll("2026-12-24", "2026-12-25", "p", {"b": 1})]
        self.assertEqual(screen_post_cutoff_pairs(polls, {"a"}, date(2026, 12, 15)),
                         {"exactRosterPollsAfterCutoff": 2, "samePollsterNonOverlappingPairsWithin45Days": 1})


if __name__ == "__main__":
    unittest.main()
