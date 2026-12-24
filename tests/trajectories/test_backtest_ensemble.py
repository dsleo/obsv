import unittest
from scripts.trajectories.backtest_ensemble import crps, setup


class BacktestEnsembleTests(unittest.TestCase):
    def test_crps_matches_hand_values(self):
        self.assertAlmostEqual(crps([3.0, 3.0, 3.0], 5.0), 2.0)
        # E|X-y| = 1, E|X-X'| = 1 for a fair draw of 0 or 2 around 1.
        self.assertAlmostEqual(crps([0.0, 2.0], 1.0), 0.5)

    def test_setups_start_from_polls_and_score_real_results(self):
        for year in ("2017", "2022"):
            election = setup(year)
            self.assertAlmostEqual(sum(election["shares"].values()), 1)
            self.assertAlmostEqual(sum(election["truth"].values()), 1)
            self.assertEqual(set(election["finalists"]), {"emmanuel-macron", "marine-le-pen"})


if __name__ == "__main__":
    unittest.main()
