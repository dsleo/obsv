import unittest

from scripts.trajectories.backtest_2022_events import ROSTER, slug
from scripts.trajectories.score_2022_endpoint import score


class EndpointScoreTests(unittest.TestCase):
    def test_requires_full_path_and_uses_latest_poll(self):
        actual = {name: 100 / len(ROSTER) for name in ROSTER}
        history = {'resultats': {'date_premier_tour': '2022-04-10', 'premier_tour': actual}}
        events = [{'date': '2022-04-05', 'source': 'draft'}]
        polls = [{'d': '2022-04-08', 's': actual}]
        run = {'eventsApplied': 1, 'eventTrace': [{'shares': {slug(k): v for k, v in actual.items()}}],
               'pollScores': [{'date': '2022-04-08'}], 'responseMode': 'identity'}
        result = score(run, events, polls, history)
        self.assertAlmostEqual(result['candidateMSE']['syntheticReplay'], 0)
        self.assertAlmostEqual(result['candidateMSE']['latestPoll'], 0)
        run['maxEvents'] = 1
        with self.assertRaises(ValueError):
            score(run, events, polls, history)
