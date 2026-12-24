import unittest

from scripts.trajectories import withdrawal_transfer as transfer


class WithdrawalTransferTest(unittest.TestCase):
    def test_source_rows_add_up(self):
        import json
        for values in json.loads(transfer.SOURCE.read_text())["secondChoice"].values():
            self.assertEqual(sum(values), 100)

    def test_row_keeps_the_voters_and_favours_neighbours(self):
        shares = {"a": 0.3, "b": 0.3, "gone": 0.1, "abstention": 0.3, "other": 0.0}
        row = transfer.row(shares, "gone", set(shares), {"a": -1.0, "b": 1.5, "gone": -0.9})
        self.assertAlmostEqual(sum(row.values()), 1.0)
        self.assertEqual(row["gone"], 0.0)
        self.assertGreater(row["a"], 3 * row["b"])

    def test_fit_beats_ignoring_ideology(self):
        fitted = transfer.fit()
        self.assertLess(fitted["meanGap"], 0.6 * fitted["meanGapProportional"])


if __name__ == "__main__":
    unittest.main()
