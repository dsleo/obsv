import unittest
from collections import Counter
from scripts.trajectories.stateful_control_study import (
    build_tasks, PROMPTS, ORDERS, DRAWS, EVENT_IDS, MAX_ATTEMPTS_PER_PROCESS,
)


class StatefulControlStudyDesignTests(unittest.TestCase):
    def test_frozen_design_balances_factors_and_caps_attempts(self):
        tasks = build_tasks()
        self.assertEqual(len(tasks), 80)
        self.assertEqual(tasks, build_tasks())
        cells = Counter((t['prompt'], t['armOrder'], t['draw'], t['event']) for t in tasks)
        self.assertEqual(len(cells), len(PROMPTS)*len(ORDERS)*len(DRAWS)*len(EVENT_IDS))
        self.assertEqual(set(cells.values()), {2})
        self.assertEqual(set(Counter((t['prompt'],t['armOrder']) for t in tasks).values()), {20})
        self.assertEqual(4*MAX_ATTEMPTS_PER_PROCESS, 96)


if __name__ == '__main__': unittest.main()
