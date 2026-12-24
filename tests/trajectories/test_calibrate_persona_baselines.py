import unittest

from scripts.trajectories.calibrate_persona_baselines import calibrate


class PersonaCalibrationTests(unittest.TestCase):
    def test_weighted_target_and_preserved_odds_ratio(self):
        rows = [{"a": .8, "b": .2}, {"a": .3, "b": .7}]
        result = calibrate(rows, [1, 3], {"a": .05, "b": .95})
        self.assertAlmostEqual(result["achieved"]["a"], .05, places=9)
        calibrated = result["baselines"]
        original_odds_ratio = (.8 / .2) / (.3 / .7)
        observed_odds_ratio = (calibrated[0]["a"] / calibrated[0]["b"]) / (calibrated[1]["a"] / calibrated[1]["b"])
        self.assertAlmostEqual(observed_odds_ratio, original_odds_ratio)
        self.assertTrue(all(abs(sum(row.values()) - 1) < 1e-10 for row in calibrated))

    def test_zero_target_and_incompatible_support(self):
        result = calibrate([{"a": .5, "b": .5}], [1], {"a": 0, "b": 1})
        self.assertEqual(result["baselines"][0]["a"], 0)
        with self.assertRaises(ValueError):
            calibrate([{"a": 0, "b": 1}], [1], {"a": .2, "b": .8})

    def test_infeasible_joint_support_and_invalid_inputs_fail(self):
        with self.assertRaisesRegex(ValueError, "did not converge"):
            calibrate([{"a": 1, "b": 0}, {"a": 0, "b": 1}], [1, 1], {"a": .9, "b": .1}, max_iterations=50)
        with self.assertRaises(ValueError):
            calibrate([{"a": 1, "b": 0}], [-1], {"a": .5, "b": .5})


if __name__ == "__main__":
    unittest.main()
