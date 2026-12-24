import unittest
from scripts.trajectories.audit_ensemble_operations import estimated_standard_cost


class EstimateCostTests(unittest.TestCase):
    def test_includes_cached_writes_uncached_and_output_at_declared_rates(self):
        self.assertAlmostEqual(estimated_standard_cost(8499,8490,0,600),.0003858)
        self.assertAlmostEqual(estimated_standard_cost(1000,200,300,400),(.10*500+.01*200+.125*300+.50*400)/1_000_000)
    def test_rejects_negative_fractional_and_inconsistent_token_counts(self):
        for args in ((1,2,0,0),(1,0,2,0),(-1,0,0,0),(1,0,0,-1),(1,0,0,1.5),(1,True,0,0)):
            with self.subTest(args=args),self.assertRaises(ValueError):estimated_standard_cost(*args)


if __name__=='__main__':unittest.main()
