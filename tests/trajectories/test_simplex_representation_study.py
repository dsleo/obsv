import unittest
from collections import Counter
from scripts.trajectories.simplex_representation_study import tasks, METHODS, DRAWS, EVENTS, ATTEMPTS_PER_PROCESS


class SimplexRepresentationStudyTests(unittest.TestCase):
    def test_design_balances_cells_and_bounds_attempts(self):
        data=tasks()
        self.assertEqual(len(data),40)
        self.assertEqual(data,tasks())
        self.assertEqual(len({(x['method'],x['draw'],x['event']) for x in data}),len(METHODS)*len(DRAWS)*len(EVENTS))
        self.assertEqual(set(Counter((x['method'],x['draw'],x['event']) for x in data).values()),{2})
        self.assertEqual(4*ATTEMPTS_PER_PROCESS,52)


if __name__=='__main__': unittest.main()
