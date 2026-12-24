import copy
import unittest
from scripts.trajectories.simplex_ensemble import average_simplex_responses


class SimplexEnsembleTests(unittest.TestCase):
    def setUp(self):
        self.current={'p1':{'a':.4,'b':.4,'other':.2},'p2':{'a':.6,'b':.3,'other':.1}}
        self.samples=[{'p1':{'a':.3,'b':.5,'other':.2},'p2':{'a':.5,'b':.4,'other':.1}},
                      {'p1':{'a':.5,'b':.3,'other':.2},'p2':{'a':.7,'b':.2,'other':.1}},
                      copy.deepcopy(self.current)]

    def test_equal_average_conserves_shares_and_does_not_mutate_inputs(self):
        before=copy.deepcopy((self.current,self.samples))
        result=average_simplex_responses(self.current,self.samples,expected_count=3)
        self.assertAlmostEqual(result['p1']['a'],.4)
        self.assertAlmostEqual(result['p2']['b'],.3)
        self.assertEqual(result['p1']['other'],.2)
        self.assertEqual(result['p2']['other'],.1)
        self.assertEqual((self.current,self.samples),before)
        for row in result.values(): self.assertAlmostEqual(sum(row.values()),1)

    def test_rejects_missing_draws_personas_choices_and_invalid_vectors(self):
        for mutate in ('missing_draw','missing_persona','missing_choice','negative','nans','other'):
            samples=copy.deepcopy(self.samples)
            if mutate=='missing_draw': samples.pop()
            elif mutate=='missing_persona': samples[1].pop('p2')
            elif mutate=='missing_choice': samples[1]['p1'].pop('a')
            elif mutate=='negative': samples[1]['p1']['a']=-.1
            elif mutate=='nans': samples[1]['p1']['a']=float('nan')
            else: samples[1]['p1']={'a':.49,'b':.3,'other':.21}
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):
                average_simplex_responses(self.current,samples,expected_count=3)

    def test_rejects_invalid_count_and_input(self):
        for expected in (0,-1,True,1.5):
            with self.subTest(expected=expected),self.assertRaises(ValueError):
                average_simplex_responses(self.current,self.samples,expected_count=expected)
        with self.assertRaises(ValueError): average_simplex_responses({},[],expected_count=1)


if __name__=='__main__': unittest.main()
