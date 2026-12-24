import json
import math
import random
import unittest

from scripts.trajectories.opinion_baseline import from_registered_shares
from scripts.trajectories.poll_inputs_2027 import (
    BASELINE_V2, ELECTIONS, POLL_INPUTS, anchored_share, build_baseline_v2, build_poll_inputs, poll_weights, unmodelled,
)


def rows(poll, pollster, end, tour, scores):
    return [{"sondage_id": poll, "institut": pollster, "terrain_fin": end, "tour": tour, "configuration": "1",
             "configuration_principale": "1" if tour == "1" else "", "candidat_id": c, "score": str(s)}
            for c, s in scores.items()]


class PollInputsTests(unittest.TestCase):
    def setUp(self):
        data = (rows("a1", "A", "2026-12-01", "1", {"x": 60, "y": 40})
                + rows("a2", "A", "2026-12-02", "1", {"x": 60, "y": 40})
                + rows("b1", "B", "2026-12-03", "1", {"x": 30, "y": 70})
                + rows("old", "B", "2026-01-01", "1", {"x": 1, "y": 99})
                + rows("a3", "A", "2026-12-03", "2", {"y": 30, "x": 70}))
        self.elections = json.loads(ELECTIONS.read_text(encoding="utf-8"))
        self.inputs = build_poll_inputs(data, self.elections, source_sha256="s")

    def test_recent_polls_and_pollsters_weigh_more(self):
        weights = poll_weights([("A", 0), ("A", 7), ("B", 7)], 7)
        self.assertAlmostEqual(sum(weights), 1)
        self.assertAlmostEqual(weights[0], 2 * weights[1])  # one half-life older, same pollster
        self.assertAlmostEqual(weights[0] + weights[1], 2 * weights[2])  # a pollster counts as its freshest poll

    def test_a_duel_drifts_from_its_polls(self):
        still = {"duels": {"pairs": {"x|y": {"mean": 0.5, "ageDays": 21}}}, "gapDays": 7,
                 "error": {"duelLogitSd": 0, "unpolledLogitSd": 0, "duelWeeklyLogitSd": 0.1}}
        draw = lambda inputs, weeks: math.log(1 / (1 / anchored_share("x", "y", 0.5, 0.5, inputs, random.Random(1), weeks) - 1))
        fresh = {**still, "gapDays": 0, "duels": {"pairs": {"x|y": {"mean": 0.5}}}}
        self.assertAlmostEqual(draw(still, 0), draw(fresh, 4))

    def test_roster_changes_do_not_stop_the_daily_update(self):
        v1 = {"shares": {"x": 0.2, "y": 0.2, "w": 0.1, "z": 0.1, "other": 0.1, "abstention": 0.3},
              "activeCandidates": ["x", "y", "w", "z"], "inactiveCandidates": [], "choiceUniverseVersion": "v", "metadata": {}}
        data = (rows("a", "A", "2026-12-01", "1", {"x": 50, "y": 30, "w": 17, "new": 3})
                + rows("d", "A", "2026-12-01", "2", {"y": 30, "x": 70}))
        inputs = build_poll_inputs(data, self.elections, source_sha256="s")
        self.assertEqual(build_baseline_v2(v1, inputs)["shares"]["z"], 0)  # no longer tested
        self.assertEqual([row["id"] for row in unmodelled(data, inputs, set("xywz"))], ["new"])
        with self.assertRaises(ValueError):  # too big to leave out
            unmodelled(data, inputs, {"x", "y"})

    def test_averages_balance_pollsters_and_respect_window(self):
        first = self.inputs["firstRound"]["candidates"]
        a, b = 2 ** (-1 / 7), 1.0  # A's freshest poll is a day older than B's
        self.assertAlmostEqual(first["x"]["mean"], (0.6 * a + 0.3 * b) / (a + b), 5)
        self.assertEqual((first["x"]["n"], first["x"]["pollsters"]), (3, 2))
        self.assertEqual(self.inputs["duels"]["pairs"]["x|y"]["mean"], 0.7)

    def test_baseline_keeps_abstention_and_other(self):
        v1 = {"shares": {"x": 0.3, "y": 0.3, "z": 0.0, "other": 0.1, "abstention": 0.3},
              "activeCandidates": ["x", "y"], "inactiveCandidates": ["z"],
              "choiceUniverseVersion": "v", "metadata": {}}
        v2 = build_baseline_v2(v1, self.inputs)
        self.assertAlmostEqual(v2["shares"]["x"], 0.6 * self.inputs["firstRound"]["candidates"]["x"]["mean"], 5)
        self.assertEqual((v2["shares"]["z"], v2["shares"]["other"], v2["shares"]["abstention"]), (0.0, 0.1, 0.3))
        self.assertAlmostEqual(sum(v2["shares"].values()), 1)

    def test_anchor_applies_poll_correction_and_is_symmetric(self):
        quiet = dict(self.inputs, error={"duelLogitSd": 0, "unpolledLogitSd": 0})
        self.assertAlmostEqual(anchored_share("x", "y", 0.6, 0.6, quiet, random.Random(1)), 0.7)
        moved = anchored_share("x", "y", 0.65, 0.6, quiet, random.Random(1))
        self.assertGreater(moved, 0.7)
        self.assertAlmostEqual(anchored_share("x", "z", 0.65, 0.6, quiet, random.Random(1)), 0.65)
        for pair in (("x", "y"), ("x", "z")):
            a, b = pair
            forward = anchored_share(a, b, 0.65, 0.6, self.inputs, random.Random(3))
            backward = anchored_share(b, a, 0.35, 0.4, self.inputs, random.Random(3))
            self.assertAlmostEqual(forward + backward, 1)

    def test_error_sizes(self):
        error = self.inputs["error"]
        self.assertTrue(0.1 < error["duelLogitSd"] < 0.3)
        self.assertGreater(error["unpolledLogitSd"], error["duelLogitSd"])
        self.assertEqual(len(error["duelBasis"]), 2)

    def test_frozen_files_are_consistent(self):
        inputs = json.loads(POLL_INPUTS.read_text(encoding="utf-8"))
        record = json.loads(BASELINE_V2.read_text(encoding="utf-8"))
        self.assertEqual((record["schemaVersion"], record["shareBasis"]), (2, "registered_voters"))
        self.assertEqual(record["metadata"]["asOf"], inputs["asOf"])
        self.assertEqual(record["metadata"]["provenance"]["sondaxSha256"], inputs["source"]["sha256"])
        from_registered_shares(record["shares"], active_candidates=record["activeCandidates"],
                               inactive_candidates=record["inactiveCandidates"],
                               choice_universe_version=record["choiceUniverseVersion"], as_of=inputs["asOf"])
        means = inputs["firstRound"]["candidates"]
        ratios = [record["shares"][c] / means[c]["mean"] for c in record["activeCandidates"] if c in means]
        self.assertTrue(all(math.isclose(r, ratios[0]) for r in ratios))


if __name__ == "__main__":
    unittest.main()
