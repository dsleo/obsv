"""Plausibility bounds on the 2027 event generator, checked over many seeds."""
from functools import lru_cache
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.trajectories import coupled_simulation
from scripts.trajectories.coupled_demo import run_coupled_demo
from scripts.trajectories.policy_2027 import (
    CALENDAR_2027, CampaignCalendar, ExitAssumptions, make_scheduled_events,
)

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "data/trajectories/impact-library/registered-baseline-2027-v1.json"
SHARES = json.loads(BASELINE.read_text())["shares"]
ACTIVE = tuple(json.loads(BASELINE.read_text())["activeCandidates"])
LEADERS = {"le-pen", "melenchon", "lisnard", "glucksmann"}  # at least 10% of the candidate vote
WITHDRAWALS = {"withdrawal", "withdrawal_with_endorsement"}


class EventGeneratorSanityTests(unittest.TestCase):
    def test_schedule_over_many_seeds(self):
        draws = 20_000
        leader_exits = replacements = withdrawals = 0
        for seed in range(draws):
            by_week, exit_weeks, _ = make_scheduled_events("p", 17, seed, SHARES, ACTIVE)
            events = [event for week in range(17) for event in by_week[week]]
            debates = [event for event in events if str(event.event_type) == "debate"]
            self.assertEqual([event.week_index for event in debates], [4, 8, 12, 15])
            gone = [event.actors[0] for event in events if str(event.event_type) == "withdrawal"]
            self.assertLessEqual(len(gone), CALENDAR_2027.exits.max_withdrawals)
            for event in debates:
                self.assertFalse(any(exit_weeks.get(a, 99) <= event.week_index and a in gone for a in event.actors))
            self.assertTrue(all(exit_weeks[name] < 15 for name in exit_weeks))
            leader_exits += bool(LEADERS & set(gone))
            withdrawals += len(gone)
            replacements += "le-pen" in exit_weeks and "le-pen" not in gone
        self.assertLess(leader_exits / draws, 0.01)
        self.assertLess(withdrawals / draws, 1.0)
        self.assertGreater(withdrawals / draws, 0.3)
        self.assertAlmostEqual(replacements / draws, 0.03, delta=0.01)

    def test_full_paths_never_name_a_withdrawn_candidate(self):
        cached = lru_cache(maxsize=1)(coupled_simulation.load_precompute_artifact)
        exited = replaced = 0
        with patch.object(coupled_simulation, "load_precompute_artifact", cached):
            for seed in range(60):
                # A higher hazard than the default, so that exits are exercised often.
                calendar = CampaignCalendar(
                    "2026-12-21", "2027-04-18", 17, CALENDAR_2027.debate_weeks,
                    exits=ExitAssumptions(withdrawal_by_share=((0.0, 0.2),),
                                          replacements=(("le-pen", "bardella", 0.3),)),
                )
                record = run_coupled_demo(seed=seed, weeks=17, baseline_path=BASELINE, policy_2027=True,
                                          parameter_mode="posterior", persuasion_enabled=False, calendar=calendar)
                gone, legal_closed, debates = set(), set(), 0
                for event in record["eventPath"]:
                    named = set(event["actors"] + event["targets"])
                    self.assertFalse(named & gone, (seed, event["eventType"]))
                    # A replaced slot stays in the race, but the predecessor's legal affairs stop.
                    if "matter_id" in event["details"]:
                        self.assertFalse(named & legal_closed, (seed, event["eventType"]))
                    self.assertIn(event["impactIntensity"], {"zero", "ordinary", "high", "extreme"})
                    debates += event["eventType"] == "debate"
                    if event["eventType"] in WITHDRAWALS:
                        gone.add(event["actors"][0])
                        exited += 1
                    if str(event["details"].get("claim_id", "")).startswith("ticket-replacement"):
                        self.assertEqual(event["impactIntensity"], "zero")
                        legal_closed.add(event["actors"][0])
                        replaced += 1
                self.assertEqual(debates, 4, seed)
                self.assertLessEqual(len(gone), 2)
        self.assertGreater(exited, 0)
        self.assertGreater(replaced, 0)

    def test_another_roster_and_calendar(self):
        shares = {"macron": .22, "le-pen": .18, "melenchon": .13, "zemmour": .07,
                  "pecresse": .06, "jadot": .04, "taubira": .02}
        baseline = {
            "schemaVersion": 2, "shareBasis": "registered_voters",
            "shares": {**shares, "abstention": .20, "other": .08},
            "activeCandidates": list(shares), "inactiveCandidates": [],
            "choiceUniverseVersion": "test-roster-2022", "metadata": {"asOf": "2021-12-12"},
        }
        calendar = CampaignCalendar(
            "2021-12-13", "2022-04-10", 17, frozenset({6, 10}),
            exits=ExitAssumptions(overrides={"taubira": 1.0}),
            contest_id="fr-presidential-2022", path_prefix="fr-2022",
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.json"
            path.write_text(json.dumps(baseline))
            record = run_coupled_demo(seed=1, weeks=17, baseline_path=path, policy_2027=True,
                                      persuasion_enabled=False, calendar=calendar)
        types = [event["eventType"] for event in record["eventPath"]]
        self.assertEqual(record["pathId"], "fr-2022-1")
        self.assertEqual(types.count("debate"), 2)
        self.assertNotIn("taubira", record["finalCampaignState"]["activeCandidates"])
        self.assertEqual(record["generatorProvenance"]["calendar"]["start"], "2021-12-13")


if __name__ == "__main__":
    unittest.main()
