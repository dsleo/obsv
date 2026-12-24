import unittest

from scripts.trajectories.evaluate_temporal_gain import evaluate


class TemporalGainTests(unittest.TestCase):
    def test_gap_excludes_nominal_poll_window_and_same_day(self):
        events = [
            {'date': '2022-01-01', 'cells': [(1, 0.5)]},
            {'date': '2022-01-09', 'cells': [(1, 10)]},
            {'date': '2022-01-10', 'cells': [(1, 0.5)]},
            {'date': '2022-01-10', 'cells': [(1, 0.5)]},
        ]
        result = evaluate(events, minimum_training_events=1)
        self.assertEqual(result['events'], 2)
        self.assertEqual([e['trainingEvents'] for e in result['heldOut']], [1, 1])
        self.assertEqual(result['mse']['past_fitted'], 0)

    def test_rejects_nonpositive_gap(self):
        with self.assertRaises(ValueError):
            evaluate([], minimum_gap_days=0)
