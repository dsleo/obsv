import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from scripts.trajectories.backtest_events import Rule
from scripts.trajectories.event_cells import BANDS, EventCells, Responder, band_of, base_key, level_keys
from scripts.trajectories.persona_panel import PanelResponseUnavailable


def library(cells: dict) -> Path:
    state = {"a": 0.4, "b": 0.3, "abstention": 0.2, "other": 0.1}
    personas = {f"p{age}": {"age": age, "sex": "Femme", "weight": 0.2, "state": state} for _, age in BANDS}
    path = Path(tempfile.mkdtemp()) / "cells.json"
    path.write_text(json.dumps({"personas": personas, "cells": {
        key: {"stimulus": "s", "transfers": {p: transfer for p in personas}} for key, transfer in cells.items()}}))
    return path


class EventCellsTests(unittest.TestCase):
    def test_controls_are_subtracted_and_absent_candidates_get_nothing(self):
        cells = EventCells(library({"proposal|a": ["b", "a", 0.3], "placebo|1": ["b", "a", 0.1]}))
        band = band_of(18)
        after = cells.respond(["proposal|a"], {band: cells.states[band]})[band]
        self.assertAlmostEqual(after["a"], 0.4 + 0.2 * 0.3)
        self.assertAlmostEqual(after["b"], 0.3 - 0.2 * 0.3)
        self.assertAlmostEqual(after["other"], 0.1)
        self.assertAlmostEqual(sum(after.values()), 1)
        without_a = {"a": 0.0, "b": 0.7, "abstention": 0.2, "other": 0.1}
        self.assertEqual(cells.respond(["proposal|a"], {band: without_a})[band]["a"], 0)
        with self.assertRaises(PanelResponseUnavailable):
            cells.respond(["proposal|b"], {band: without_a})

    def test_publics_an_event_does_not_concern_react_less(self):
        path = library({"proposal|a": ["b", "a", 0.3], "placebo|1": ["b", "a", 0.0]})
        targeting = path.with_name("targeting.json")
        targeting.write_text(json.dumps({"cells": {"proposal|a": {"segments": [{"name": "Jeunes", "members": [f"p{BANDS[0][1]}"]}]}}}))
        cells = EventCells(path, targeting, outside_reach=0.25)
        moved = lambda age: cells.cells["proposal|a"][band_of(age)][("b", "a")]
        everyone = EventCells(path, None).cells["proposal|a"]
        self.assertAlmostEqual(moved(18), everyone[band_of(18)][("b", "a")])
        self.assertAlmostEqual(moved(65), 0.25 * everyone[band_of(65)][("b", "a")])
        self.assertEqual(cells.groups(), {"proposal|a": {"publics": ["Jeunes"], "share": 0.2}})
        # Every intensity of an event has the publics of its ordinary wording.
        self.assertEqual([base_key(k) for k in ("proposal|a|high", "context:x|extreme", "context:x|")],
                         ["proposal|a", "context:x|", "context:x|"])

    def test_panel_matches_the_lineup_shares(self):
        cells = EventCells(library({"placebo|1": ["b", "a", 0.0]}))
        shares = {"a": 0.55, "b": 0.05, "abstention": 0.3, "other": 0.1}
        for choice, value in cells.panel(shares).aggregate().items():
            self.assertAlmostEqual(value, shares[choice])

    def test_a_stronger_level_never_moves_less(self):
        cells = EventCells(library({"proposal|a": ["b", "a", 0.3], "proposal|a|high": ["b", "a", 0.1],
                                    "proposal|a|extreme": ["b", "a", 0.6], "placebo|1": ["b", "a", 0.0]}))
        band = band_of(18)
        sizes = [cells.size(cells.cells[key][band], band) for key in level_keys("proposal|a")]
        self.assertEqual(sizes, sorted(sizes))
        self.assertAlmostEqual(sizes[0], sizes[1])  # the two violating levels are pooled
        self.assertIn(("proposal|a", band), cells.adjusted)

    def test_past_campaign_rule_conserves_shares(self):
        positions = {"a": 0.0, "b": 0.2, "c": 3.0}
        rule = Rule.__new__(Rule)
        rule.by_bin = {"campaign_visit": {"abstention": 0.1, "near": 0.05, "far": 0.01},
                       "decision_issued": {"abstention": -0.2, "near": -0.1, "mid": -0.1, "far": 0.0}}
        shares = {"a": 0.3, "b": 0.3, "c": 0.2, "abstention": 0.2}
        for kind, sign in (("campaign_visit", 1), ("decision_issued", -1)):
            after = rule.apply(kind, ["a"], shares, positions)
            self.assertAlmostEqual(sum(after.values()), 1)
            self.assertGreater(sign * (after["a"] - shares["a"]), 0)
        # No "mid" candidate on this ballot: the whole loss still leaves the subject.
        lost = shares["a"] - rule.apply("decision_issued", ["a"], shares, positions)["a"]
        self.assertAlmostEqual(lost, 0.3 * 0.4)

    def test_announcements_can_land_badly(self):
        cells = EventCells(library({"proposal|a": ["b", "a", 0.3], "proposal_unpopular|a": ["a", "b", 0.3],
                                    "placebo|1": ["b", "a", 0.0]}))
        responder = Responder(cells, seed=1, replacements={})
        drawn = {responder.cell_ids(SimpleNamespace(event_type="proposal", impact_intensity="ordinary", actors=("a",),
                                                    targets=(), week_index=0, occurrence_id=f"o{i}"))[0]
                 for i in range(50)}
        self.assertEqual(drawn, {"proposal|a", "proposal_unpopular|a"})
        # A past announcement, whose reception is unknown, gets the mix of both.
        rule = Rule.__new__(Rule)
        rule.by_bin = {"proposal": {"abstention": 0.1}, "proposal_unpopular": {"abstention": -0.1}}
        shares = {"a": 0.4, "b": 0.4, "abstention": 0.2}
        positions = {"a": 0.0, "b": 1.0}
        good, bad, half = (rule.apply("proposal", ["a"], shares, positions, share)["a"] for share in (0, 1, 0.5))
        self.assertGreater(good, shares["a"])
        self.assertLess(bad, shares["a"])
        self.assertAlmostEqual(half, (good + bad) / 2)


if __name__ == "__main__":
    unittest.main()
