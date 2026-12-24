from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from scripts.trajectories.policy_2027 import ExitAssumptions
from scripts.trajectories.runoff_ensemble import (
    CONFIG, compute_path, load_inputs, prepare_inputs, UNNAMED, rolling_calendar, runoff, summarize, validate_runoff_config,
)


class RunoffEnsembleTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(CONFIG.read_text())
        self.shares = {candidate: 0.0 for candidate in self.config["candidatePositions"]}
        self.shares.update({"le-pen": .35, "melenchon": .30, "glucksmann": .15, "abstention": .1, "other": .1})

    def test_runoff_conserves_votes_and_excludes_non_candidates(self):
        outcome = runoff(self.shares, self.config, 11)
        self.assertEqual(outcome["finalists"], ["le-pen", "melenchon"])
        self.assertIn(outcome["winner"], outcome["finalists"])
        self.assertAlmostEqual(sum(outcome["shares"].values()), 1)
        self.assertAlmostEqual(sum(outcome["registeredVotes"].values()), .65 * .95 + .15 * .70)
        self.assertEqual(outcome, runoff(self.shares, self.config, 11))

    def test_model_changes_with_config_and_rejects_invalid_input(self):
        config = dict(self.config, eliminatedTurnout=0)
        result = runoff(self.shares, config, 11)
        self.assertAlmostEqual(sum(result["registeredVotes"].values()), .65 * .95)
        with self.assertRaises(ValueError):
            validate_runoff_config(dict(config, ownRetention=.9, ownCrossVote=.2), set(config["candidatePositions"]))
        with self.assertRaises(ValueError):
            runoff(dict(self.shares, **{"le-pen": -1}), self.config, 11)

    def test_campaign_path_applies_named_cells_and_renames_a_replaced_slot(self):
        inputs, _ = load_inputs()
        inputs["calendar"] = replace(inputs["calendar"], exits=ExitAssumptions(
            overrides={"melenchon": 1.0}, replacements=(("le-pen", "bardella", 1.0),)))
        with tempfile.TemporaryDirectory() as directory:
            inputs = prepare_inputs(inputs, Path(directory))
            path = compute_path(3, inputs)
            self.assertEqual(path, compute_path(3, inputs))
        types = {e["type"] for e in path["events"]}
        self.assertLessEqual({"ticket_replacement", "withdrawal", "debate"}, types)
        self.assertTrue(any("effect" in e and "byAge" in e for e in path["events"]))
        for event in path["events"]:  # invented court cases never name anyone
            if event["type"] in UNNAMED:
                self.assertEqual(set(event), {"week", "type", "intensity", "actors", "targets"})
                self.assertEqual(event["actors"] + event["targets"], [])
        self.assertIn("bardella", path["firstRound"])
        self.assertNotIn("le-pen", path["firstRound"])
        self.assertEqual(path["firstRound"]["melenchon"], 0)
        self.assertAlmostEqual(sum(path["firstRound"].values()), 1)
        outcome = runoff(dict(self.shares, melenchon=0, glucksmann=.45), self.config, 11, aliases={"le-pen": "bardella"})
        self.assertEqual(sorted(outcome["finalists"]), ["bardella", "glucksmann"])

    def test_rolling_calendar_follows_the_latest_poll(self):
        first = rolling_calendar("2026-12-16")
        self.assertEqual((first.start_date, first.weeks, sorted(first.debate_weeks)), ("2026-12-21", 17, [4, 8, 12, 15]))
        late = rolling_calendar("2027-03-10")
        self.assertEqual((late.start_date, late.weeks, sorted(late.debate_weeks)), ("2027-03-15", 5, [0, 3]))
        self.assertLess(late.exits.withdrawal_by_share[-1][1], first.exits.withdrawal_by_share[-1][1])
        last = rolling_calendar("2027-04-16")
        self.assertEqual((last.start_date, last.weeks), ("2027-04-17", 1))
        with self.assertRaises(ValueError):
            rolling_calendar("2027-04-18")

    def test_lineup_shares_exclude_candidates_who_do_not_stand(self):
        inputs, baseline = load_inputs()
        for lineup in inputs["lineups"]:
            self.assertAlmostEqual(sum(lineup["shares"].values()), 1)
            for name in ("attal", "philippe", "retailleau", "lisnard"):
                self.assertEqual(lineup["shares"][name] > 0, name in lineup["openCandidates"])
            # Candidates who have since withdrawn are off the ballot; some of their voters stop choosing.
            self.assertEqual(lineup["shares"]["tondelier"], 0)
            self.assertNotIn("tondelier", lineup["active"])
            self.assertGreater(lineup["shares"]["abstention"], baseline["shares"]["abstention"])

    def test_summary_reconciles_duels_winners_and_groups_and_reserves_examples(self):
        def path(seed, winner, withdraw):
            events = [{"type": "withdrawal", "week": 1}] if withdraw else []
            return {"seed": seed, "lineup": "x", "events": events, "runoff": {"finalists": ["le-pen", "melenchon"], "winner": winner}}
        paths = [path(10, "le-pen", True), path(11, "melenchon", False), path(12, "le-pen", True)]
        summary = summarize(paths, self.config, 8, validation=paths, sample_size=1)
        self.assertEqual(summary["lineups"][0]["paths"], 3)
        self.assertEqual(summary["duels"][0]["count"], 3)
        self.assertEqual(summary["duels"][0]["wins"], {"le-pen": 2, "melenchon": 1})
        self.assertEqual(sum(row["count"] for row in summary["winners"]), 3)
        self.assertEqual(sum(row["count"] for row in summary["pathGroups"]), 3)
        self.assertEqual({row["seed"] for row in summary["paths"]}, {10, 11})
        self.assertEqual(summary["validation"]["maxDuelFrequencyDifference"], 0)
        self.assertEqual(summary["validation"]["maxWinnerFrequencyDifference"], 0)


if __name__ == "__main__":
    unittest.main()
