import unittest
from collections import Counter
from scripts.trajectories.simplex_stability_study import tasks, category, MAX_ATTEMPTS


class SimplexStabilityStudyDesignTests(unittest.TestCase):
    def test_six_repeats_are_balanced_and_bounded(self):
        data=tasks()
        self.assertEqual(len(data),48)
        self.assertEqual(data,tasks())
        self.assertEqual(set(Counter((x['draw'],x['event']) for x in data).values()),{6})
        self.assertEqual(set(Counter((x['draw'],category(x['event'])) for x in data).values()),{12})
        self.assertEqual(4*MAX_ATTEMPTS,60)


if __name__=='__main__':unittest.main()
