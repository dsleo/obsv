import copy
import unittest

from scripts.trajectories.compare_stateful_scenarios import compare


class ScenarioComparisonTests(unittest.TestCase):
    def test_matched_comparison_and_provenance(self):
        run = {'inputSha256': dict.fromkeys(('panel', 'propensities', 'events', 'polls'), 'hash'),
               'baselineDate': '2021-12-01', 'eventTrace': [{'date': '2022-01-01', 'title': 'event', 'shares': {'a': 40}}],
               'pollScores': [{'date': '2022-01-02', 'pollster': 'X', 'replayMSE': 4}]}
        other = copy.deepcopy(run)
        other['pollScores'][0]['replayMSE'] = 3
        other['eventTrace'][0]['shares']['a'] = 42
        result = compare(run, other, bootstrap_replicates=10)
        self.assertEqual(result['candidateMinusReferenceMSE'], -1)
        self.assertEqual(result['pairedPollDateBootstrap90'], [-1, -1])
        self.assertEqual(result['lastEventShareDifferencePoints']['a'], 2)
        other['inputSha256']['panel'] = 'different'
        with self.assertRaises(ValueError):
            compare(run, other)

    def test_rejects_mismatched_event_path(self):
        base = {'inputSha256': dict.fromkeys(('panel', 'propensities', 'events', 'polls'), 'h'), 'baselineDate': 'd',
                'eventTrace': [{'date': 'd', 'title': 'a', 'shares': {'a': 1}}],
                'pollScores': [{'date': 'd', 'pollster': 'a', 'replayMSE': 0}]}
        other = copy.deepcopy(base)
        other['eventTrace'][0]['title'] = 'different'
        with self.assertRaises(ValueError):
            compare(base, other)
