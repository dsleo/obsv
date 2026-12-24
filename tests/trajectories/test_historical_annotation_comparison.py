import copy
import unittest

from scripts.trajectories.historical_annotation_comparison import build
from scripts.trajectories.historical_multiwindow_comparison import compare_qualified_campaigns


class HistoricalAnnotationComparisonTests(unittest.TestCase):
    def test_existing_inputs_are_explicitly_annotations_not_true_event_counts(self):
        report = build()
        self.assertEqual(report["status"], "exploratory_cross_campaign_annotation_comparison")
        self.assertFalse(report["historicallyValidated"])
        self.assertIn("not a verified event-free", report["zeroInterpretation"])
        self.assertEqual([c["id"] for c in report["campaigns"]], ["fr-presidential-2017", "fr-presidential-2022"])
        self.assertTrue(all(c["trainingCampaigns"] == ["fr-presidential-2017"] for c in report["crossCampaignComparisons"]))

    def test_later_test_observations_do_not_change_earlier_forecasts(self):
        def campaign(name, start, own, other):
            return {"id": name, "start": start, "streams": {"campaign_dependent": own, "planned_sequence_arrivals": other}}
        train = campaign("train", "2017-01-01", [1] * 20, [0, 1] * 10)
        test = campaign("test", "2022-01-01", [0, 1] * 10, [1] * 20)
        before = compare_qualified_campaigns([train, test])
        changed = copy.deepcopy(test)
        changed["streams"]["campaign_dependent"][18] = 4
        after = compare_qualified_campaigns([train, changed])
        for original, altered in zip(before, after):
            self.assertEqual(original["trainingCampaigns"], ["train"])
            self.assertEqual(original["weekly"][3]["forecasts"], altered["weekly"][3]["forecasts"])

    def test_rejects_duplicate_overlapping_or_malformed_campaigns(self):
        streams = {"campaign_dependent": [0] * 20, "planned_sequence_arrivals": [0] * 20}
        one = {"id": "one", "start": "2020-01-01", "streams": streams}
        with self.assertRaisesRegex(ValueError, "unique"):
            compare_qualified_campaigns([one, one])
        with self.assertRaisesRegex(ValueError, "overlap"):
            compare_qualified_campaigns([one, {**one, "id": "two", "start": "2020-02-01"}])
        with self.assertRaisesRegex(ValueError, "20 weekly"):
            compare_qualified_campaigns([{**one, "streams": {**streams, "campaign_dependent": [0] * 19}}])


if __name__ == "__main__":
    unittest.main()
