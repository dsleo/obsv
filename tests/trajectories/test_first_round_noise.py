import json
import math
import random
import unittest

from scripts.trajectories.first_round_noise import (
    CONFIG, DRIFT_LAG, apply_noise, build_config, changes, fit_block, weekly_polls)

PARAMS = {"drift": {"scale": 0.05, "exponent": 0.35}, "finalError": {"scale": 0.13, "exponent": 0.17}}
START = {"a": 0.2, "b": 0.15, "c": 0.008, "gone": 0.0, "other": 0.037, "abstention": 0.605}
WEEKS = 17


def still(block: str) -> dict:
    return {**PARAMS, block: {"scale": 0.0, "exponent": 0.0}}


class ApplyNoiseTests(unittest.TestCase):
    def test_deterministic_per_seed_and_independent_of_key_order(self):
        first = apply_noise([START] * WEEKS, PARAMS, 7)
        reordered = dict(reversed(list(START.items())))
        self.assertEqual(first, apply_noise([reordered] * WEEKS, PARAMS, 7))
        self.assertNotEqual(first, apply_noise([START] * WEEKS, PARAMS, 8))

    def test_simplex_fixed_categories_and_withdrawn_candidates(self):
        weekly = [START] * 5 + [{**START, "a": 0.35, "b": 0.0}] * 5
        for seed in range(50):
            path, election = apply_noise(weekly, PARAMS, seed)
            self.assertEqual(len(path), len(weekly))
            for before, after in zip(weekly + [weekly[-1]], path + [election]):
                self.assertEqual(set(after), set(before))
                self.assertAlmostEqual(sum(after.values()), 1, places=12)
                self.assertEqual(after["abstention"], before["abstention"])
                self.assertEqual(after["other"], before["other"])
                for name in ("a", "b", "c", "gone"):
                    self.assertEqual(after[name] == 0, before[name] == 0)

    def test_zero_noise_leaves_shares_unchanged(self):
        zero = {key: {"scale": 0.0, "exponent": 0.0} for key in PARAMS}
        path, election = apply_noise([START] * 3, zero, 1)
        for vector in path + [election]:
            for name, value in START.items():
                self.assertAlmostEqual(vector[name], value, places=12)

    def test_drift_accumulates_and_final_error_sits_on_last_week(self):
        early, late = [], []
        for seed in range(400):
            path, election = apply_noise([START] * WEEKS, still("finalError"), seed)
            self.assertEqual(election, path[-1])
            early.append(math.log(path[0]["a"] / path[0]["b"]) - math.log(START["a"] / START["b"]))
            late.append(math.log(path[-1]["a"] / path[-1]["b"]) - math.log(START["a"] / START["b"]))
        spread = lambda values: math.sqrt(sum(v * v for v in values) / len(values))
        self.assertGreater(spread(late), 3 * spread(early))
        path, election = apply_noise([START] * WEEKS, still("drift"), 3)
        self.assertAlmostEqual(path[-1]["a"], START["a"], places=12)
        self.assertNotAlmostEqual(election["a"], START["a"], places=4)

    def test_empty_path_is_rejected(self):
        with self.assertRaises(ValueError):
            apply_noise([], PARAMS, 1)


class FitTests(unittest.TestCase):
    def test_fit_recovers_the_parameters_that_generated_the_data(self):
        rng = random.Random(0)
        true = {"drift": {"scale": 0.04, "exponent": 0.4}, "finalError": {"scale": 0.0, "exponent": 0.0}}
        observations = []
        for seed in range(600):
            weights = [rng.random() ** 2 + 0.02 for _ in range(10)]
            start = {f"c{i}": w / sum(weights) for i, w in enumerate(weights)}
            path, _ = apply_noise([{**start, "abstention": 0.0, "other": 0.0}] * DRIFT_LAG, true, seed)
            end = {name: path[-1][name] for name in start}
            observations += changes(start, end, DRIFT_LAG)
        block = fit_block(observations)
        self.assertAlmostEqual(block["scale"], 0.04, delta=0.004)
        self.assertAlmostEqual(block["exponent"], 0.4, delta=0.05)

    def test_committed_config_matches_the_data(self):
        self.assertEqual(json.loads(CONFIG.read_text()), build_config())

    def test_history_excludes_hypothetical_ballots(self):
        for year, count in (("2017", 11), ("2022", 12)):
            polls, actual = weekly_polls(year)
            self.assertEqual(len(actual), count)
            for shares in polls.values():
                self.assertTrue(set(shares) <= set(actual))
                self.assertAlmostEqual(sum(shares.values()), 1, places=12)


if __name__ == "__main__":
    unittest.main()
