import unittest
from scripts.trajectories.sweep_2027 import aggregate


class SweepTests(unittest.TestCase):
    def test_aggregate_across_paths(self):
        def summary(value):
            return {'finalRegisteredShares': {'a': {'p50': value}}}
        result = aggregate([summary(.2), summary(.4)])
        self.assertAlmostEqual(result['a']['mean'], .3)
        self.assertEqual(result['a']['min'], .2)
        self.assertEqual(result['a']['max'], .4)

    def test_empty(self):
        self.assertEqual(aggregate([]), {})
