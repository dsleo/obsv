import unittest
from scripts.trajectories.backtest_2022_events import ROSTER
from scripts.trajectories.replay_2022_frozen import replay

class FrozenReplayTests(unittest.TestCase):
    def test_accumulates_without_poll_reset_and_excludes_same_day(self):
        base = {c: 100 / len(ROSTER) for c in ROSTER}
        delta = {c: 0.0 for c in ROSTER}
        delta[ROSTER[0]], delta[ROSTER[1]] = 1, -1
        events = [{'date':'2022-01-02','source':'draft','predictedFullReach':delta}, {'date':'2022-01-04','source':'draft','predictedFullReach':delta}]
        polls = [{'d':d, 'i':'x','s':base} for d in ['2022-01-01','2022-01-02','2022-01-03','2022-01-05']]
        result = replay(events, polls, gain=1)
        self.assertEqual([x['eventsApplied'] for x in result['pollScores']], [0,1,2])
        self.assertGreater(result['pollScores'][-1]['replayMSE'], result['pollScores'][1]['replayMSE'])
        self.assertEqual(result['pollScores'][-1]['noChangeMSE'], 0)

    def test_last_poll_comparator_excludes_same_day_polls(self):
        base = {c: 100 / len(ROSTER) for c in ROSTER}
        changed = dict(base)
        changed[ROSTER[0]] += 1
        changed[ROSTER[1]] -= 1
        event = {'date': '2022-01-02', 'source': 'draft', 'predictedFullReach': {c: 0 for c in ROSTER}}
        polls = [{'d': '2022-01-01', 'i': 'a', 's': base},
                 {'d': '2022-01-03', 'i': 'b', 's': changed},
                 {'d': '2022-01-03', 'i': 'c', 's': base}]
        rows = replay([event], polls)['pollScores']
        self.assertGreater(rows[0]['lastPollMSE'], 0)
        self.assertAlmostEqual(rows[1]['lastPollMSE'], 0)

if __name__ == '__main__': unittest.main()
