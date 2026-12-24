"""Integration checks on the owner-accepted historical evidence inventory."""
import unittest

from scripts.trajectories.historical_incidence_bridge import build


class HistoricalIncidenceBridgeTest(unittest.TestCase):
    def test_existing_actor_and_panel_evidence_is_not_silently_lost(self):
        result = build()
        actors = result["actorExposure"]
        self.assertEqual(actors["proposalRowCount"], actors["canonicalRiskRowsMissingVerifiedExposure"])
        self.assertEqual(actors["proposalRowCount"], 33)
        self.assertEqual(sum(actors["proposalStatusCounts"].values()), 33)
        self.assertEqual(actors["rowsMissingCompleteHistoryOrExposure"], 33)
        self.assertEqual(result["sourceCoverage"]["reconciledPanelRows"], 485)
        self.assertEqual(result["sourceCoverage"]["rowsWithCompleteTotals"], 0)
        self.assertFalse(result["canonicalGate"]["incidenceReady"])


if __name__ == "__main__":
    unittest.main()
