import unittest
import copy
from scripts.trajectories.historical_listing_benchmark import window_gate
from scripts.trajectories.wcep_option1_comparison import _scores


class HistoricalListingBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.window = {"id": "election", "start": "2020-01-01", "end": "2020-05-19"}
        self.manifest = {"id": "election", "start": "2020-01-01", "end": "2020-05-19", "missingContainerDays": []}
        self.source = [{"sourceRecordId": "one", "date": "2020-01-02", "campaignIds": ["election"]}]
        self.rows = [{"sourceRecordId": "one", "date": "2020-01-02", "campaignId": "election"}]

    def test_exact_complete_listing_selection_is_ready(self):
        self.assertEqual(window_gate(self.window, self.manifest, self.source, self.rows)["status"], "ready")

    def test_missing_day_or_source_mismatch_fails_closed(self):
        self.manifest["missingContainerDays"] = ["2020-03-01"]
        self.rows[0]["date"] = "2020-01-03"
        result = window_gate(self.window, self.manifest, self.source, self.rows)
        self.assertEqual(set(result["blockers"]), {"daily_listing_containers_incomplete", "reconciliation_does_not_match_source_selection"})

    def test_incomplete_manifest_and_duplicate_source_cannot_pass(self):
        self.manifest.pop("missingContainerDays")
        self.source.append(dict(self.source[0]))
        result = window_gate(self.window, self.manifest, self.source, self.rows)
        self.assertEqual(set(result["blockers"]), {"daily_listing_containers_incomplete", "reconciliation_does_not_match_source_selection"})

    def test_test_campaign_future_values_cannot_change_earlier_predictions(self):
        training = {"id": "train", "start": "2017-01-01", "counts": [1] * 20}
        test = {"id": "test", "start": "2022-01-01", "counts": [1, 0] * 10}
        original = _scores([test, training])[0]
        altered = copy.deepcopy(test); altered["counts"][18] = 4
        changed = _scores([training, altered])[0]
        self.assertEqual(original["trainingCampaigns"], ["train"])
        self.assertEqual(original["weekly"][3]["forecasts"], changed["weekly"][3]["forecasts"])


if __name__ == "__main__":
    unittest.main()
