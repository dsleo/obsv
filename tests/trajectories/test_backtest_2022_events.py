import unittest
from datetime import date

from scripts.trajectories.backtest_2022_events import ROSTER, observed, score


def poll(day, pollster, macron):
    shares = {c: 1.0 for c in ROSTER}
    shares["Emmanuel Macron"] = macron
    return {"d": day, "i": pollster, "s": shares}


class Backtest2022Test(unittest.TestCase):
    def test_observed_uses_same_pollster_pairs_around_the_event(self):
        polls = [poll("2022-03-08", "A", 25.0), poll("2022-03-13", "A", 27.0),
                 poll("2022-03-09", "B", 30.0),  # no follow-up: ignored
                 poll("2022-03-10", "A", 99.0), poll("2022-03-11", "A", 99.0)]  # event day and next day: ignored
        result = observed(polls, date(2022, 3, 10))
        self.assertEqual(result["pairCount"], 1)
        self.assertAlmostEqual(result["delta"]["Emmanuel Macron"], 2.0)
        self.assertIsNone(observed(polls, date(2022, 1, 1)))

    def test_slope_is_observed_per_predicted_point(self):
        rows = [("e1", "x", 2.0, 0.5, True), ("e1", "y", -2.0, -0.5, False), ("e2", "x", 4.0, 1.0, True)]
        result = score(rows)
        self.assertAlmostEqual(result["slopeObservedOnPredicted"], 0.25)
        self.assertEqual((result["actorCells"], result["actorSignAgreement"]), (2, 2))


if __name__ == "__main__":
    unittest.main()
