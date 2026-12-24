from types import SimpleNamespace
import unittest

from scripts.trajectories.event_cells import Responder


class Shift:
    """Every event moves a tenth of the voters from b to a."""

    def respond(self, cell_ids, states):
        return {band: {"a": s["a"] + 0.1, "b": s["b"] - 0.1} for band, s in states.items()}


class RepeatDiscountTest(unittest.TestCase):
    def test_repeated_context_news_counts_less_each_time(self):
        responder = Responder(Shift(), seed=1, replacements={})
        states = {"all": {"a": 0.5, "b": 0.5}}

        def gain(kind, occurrence):
            event = SimpleNamespace(event_type=kind, occurrence_id=occurrence, details=None, actors=("a",),
                                    targets=(), week_index=0, impact_intensity="ordinary")
            return responder(event, states)["all"]["a"] - 0.5

        security = [gain("context:security", str(k)) for k in range(4)]
        for k, value in enumerate(security, 1):
            self.assertAlmostEqual(value, 0.1 * k ** -0.5)
        self.assertAlmostEqual(gain("context:security", "0"), 0.1)  # the same story again is not a new one
        self.assertAlmostEqual(gain("context:social", "4"), 0.1)  # each kind counts its own stories
        self.assertAlmostEqual(gain("campaign_visit", "5"), 0.1)
        self.assertAlmostEqual(gain("campaign_visit", "6"), 0.1)


if __name__ == "__main__":
    unittest.main()
