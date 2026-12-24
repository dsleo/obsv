import unittest

from scripts.trajectories.impact_grid import (
    ImpactObservation,
    build_impact_grid,
)


class ImpactGridTests(unittest.TestCase):
    def test_builds_category_mean_and_bootstrap_uncertainty(self):
        rows = [
            ImpactObservation("debate", "sample1", {"a": 0.015, "b": -0.015}),
            ImpactObservation("debate", "sample2", {"a": -0.005, "b": 0.005}),
        ]
        grid = build_impact_grid(rows, bootstrap_replicates=50, seed=7)
        cell = grid.cells["debate"]
        self.assertEqual(cell.sample_count, 2)
        self.assertAlmostEqual(sum(cell.mean_delta.values()), 0.0)
        self.assertEqual(len(cell.bootstrap_deltas), 50)
        self.assertNotEqual(cell.lower_delta["a"], cell.upper_delta["a"])

    def test_rejects_non_simplex_paired_shift(self):
        rows = [ImpactObservation("debate", "sample1", {"a": 0.02, "b": 0.01})]
        with self.assertRaises(ValueError):
            build_impact_grid(rows, bootstrap_replicates=5, seed=1)

    def test_rejects_inconsistent_candidate_universe(self):
        rows = [
            ImpactObservation("debate", "sample1", {"a": 0.02, "b": -0.02}),
            ImpactObservation("debate", "sample2", {"a": 0.01, "c": -0.01}),
        ]
        with self.assertRaises(ValueError):
            build_impact_grid(rows, bootstrap_replicates=5, seed=1)

if __name__ == "__main__":
    unittest.main()
