import unittest
from scripts.trajectories.backtest_2022_events import ROSTER
from scripts.trajectories.synthetic_transfer_sensitivity import evaluate

class ToySensitivityTests(unittest.TestCase):
    def test_scenarios_change_results_without_provider(self):
        events = [{'date':'2022-01-03','title':'x','description':'x'}, {'date':'2022-02-02','title':'y','description':'y'}]
        polls = [{'d':'2022-02-04', 'i':'x', 's':{c:100/len(ROSTER) for c in ROSTER}}]
        result = evaluate(events, polls)
        self.assertEqual(len(result['cases']), 9)
        cases = result['cases']
        target = result['transferTarget']
        self.assertGreater(cases[2]['finalEventShares'][target], cases[0]['finalEventShares'][target])
