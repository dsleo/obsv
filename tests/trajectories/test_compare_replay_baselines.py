import unittest
from scripts.trajectories.compare_replay_baselines import compare


class ReplayComparisonTests(unittest.TestCase):
    def test_comparison_uses_identical_rows(self):
        state = {'pollScores': [{'date': '2022-01-01', 'pollster': 'a', 'replayMSE': 4, 'noChangeMSE': 5}]}
        frozen = {'pollScores': [{'date': '2022-01-01', 'pollster': 'a', 'lastPollMSE': 2}]}
        self.assertEqual(compare(state, frozen)['latestEarlierPollMSE'], 2)
        frozen['pollScores'][0]['pollster'] = 'b'
        with self.assertRaises(ValueError):
            compare(state, frozen)

    def test_empty_rows_rejected(self):
        with self.assertRaises(ValueError):
            compare({'pollScores': []}, {'pollScores': []})

    def test_paired_bootstrap_groups_poll_dates(self):
        state = {'pollScores': [{'date': '2022-01-01', 'pollster': 'a', 'replayMSE': 4, 'noChangeMSE': 5},
                                {'date': '2022-01-01', 'pollster': 'b', 'replayMSE': 4, 'noChangeMSE': 5}]}
        frozen = {'pollScores': [{'date': '2022-01-01', 'pollster': 'a', 'lastPollMSE': 2},
                                 {'date': '2022-01-01', 'pollster': 'b', 'lastPollMSE': 2}]}
        result = compare(state, frozen, bootstrap_replicates=10)
        self.assertEqual(result['pollDates'], 1)
        self.assertEqual(result['statefulMinusLatestPollMSEBootstrap90'], [2, 2])
