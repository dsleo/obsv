import json
import tempfile
import unittest
from pathlib import Path

from scripts.trajectories.historical import (
    load_campaign,
    persistence_report,
    terminal_forecast_report,
    first_round_forecast_report,
)


class HistoricalDataTests(unittest.TestCase):
    def test_loads_poll_series_and_keeps_source_attribution(self):
        sample = {
            "annee": 2099,
            "date_premier_tour": "2099-04-01",
            "sondages": [
                {"d": "2098-01-01", "i": "Pollster", "s": {"A": 40, "B": 60}},
                {"d": "2098-01-08", "i": "Pollster", "s": {"A": 42, "B": 58}},
            ],
            "evenements": [],
            "resultats": {"premier_tour": {"A": 45, "B": 55}},
            "source": "https://example.test/data",
            "licence": "CC0",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "campaign.json"
            path.write_text(json.dumps(sample))
            campaign = load_campaign(path)

        self.assertEqual(campaign.year, 2099)
        self.assertEqual(campaign.source_url, "https://example.test/data")
        self.assertEqual(campaign.license, "CC0")
        self.assertEqual(len(campaign.polls), 2)
        self.assertAlmostEqual(sum(campaign.polls[0].shares.values()), 1.0)

    def test_persistence_baseline_uses_only_same_pollster_and_lineup_pairs(self):
        sample = {
            "annee": 2099,
            "date_premier_tour": "2099-04-01",
            "sondages": [
                {"d": "2098-01-01", "i": "A", "s": {"A": 40, "B": 60}},
                {"d": "2098-01-08", "i": "A", "s": {"A": 42, "B": 58}},
                {"d": "2098-01-14", "i": "B", "s": {"A": 90, "B": 10}},
                {"d": "2098-01-20", "i": "A", "s": {"A": 5, "B": 5, "C": 90}},
            ],
            "evenements": [],
            "resultats": {"premier_tour": {"A": 45, "B": 55}},
            "source": "https://example.test/data",
            "licence": "CC0",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "campaign.json"
            path.write_text(json.dumps(sample))
            report = persistence_report(load_campaign(path))

        self.assertEqual(report.pair_count, 1)
        self.assertAlmostEqual(report.persistence_change_mae, 0.02)
        self.assertAlmostEqual(report.persistence_level_mae, 0.02)

    def test_terminal_forecasts_score_frozen_weekly_winner_probabilities(self):
        sample = {
            "annee": 2099,
            "date_premier_tour": "2099-04-01",
            "date_second_tour": "2099-04-15",
            "sondages": [],
            "evenements": [],
            "timeline": [
                {"date": "2099-03-01", "victoire": {"A": 0.75, "B": 0.25},
                 "premier_tour": {"A": [40, 50, 60], "B": [40, 50, 60]}},
                {"date": "2099-03-25", "victoire": {"A": 0.25, "B": 0.75},
                 "premier_tour": {"A": [45, 50, 55]}},
            ],
            "resultats": {
                "premier_tour": {"A": 48, "B": 52},
                "second_tour": {"A": 60, "B": 40},
            },
            "source": "https://example.test/data",
            "licence": "CC0",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "campaign.json"
            path.write_text(json.dumps(sample))
            report = terminal_forecast_report(load_campaign(path))
            first_round = first_round_forecast_report(load_campaign(path))

        self.assertEqual(report.snapshot_count, 2)
        self.assertEqual(report.episode_winner, "A")
        self.assertAlmostEqual(report.mean_brier, (0.25**2 + 0.75**2 + 0.75**2 + 0.25**2) / 2)
        self.assertAlmostEqual(report.latest_winner_probability, 0.25)
        self.assertFalse(report.snapshots_are_independent)

        self.assertEqual(first_round.snapshot_count, 2)
        self.assertAlmostEqual(first_round.mean_ballot_coverage, 0.75)
        self.assertAlmostEqual(first_round.latest_ballot_coverage, 0.5)
        self.assertAlmostEqual(first_round.latest_interval_coverage, 1.0)
        self.assertAlmostEqual(first_round.latest_median_mae_percentage_points, 2.0)

    def test_zero_probability_for_terminal_winner_has_unbounded_log_loss(self):
        sample = {
            "annee": 2099,
            "date_premier_tour": "2099-04-01",
            "date_second_tour": "2099-04-15",
            "sondages": [], "evenements": [],
            "timeline": [{"date": "2099-03-01", "victoire": {"B": 1.0}}],
            "resultats": {"premier_tour": {"A": 48, "B": 52}, "second_tour": {"A": 60, "B": 40}},
            "source": "https://example.test/data", "licence": "CC0",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "campaign.json"
            path.write_text(json.dumps(sample))
            report = terminal_forecast_report(load_campaign(path))
        self.assertEqual(report.latest_winner_probability, 0.0)
        self.assertIsNone(report.latest_log_loss)
        self.assertIsNone(report.mean_log_loss)


if __name__ == "__main__":
    unittest.main()
