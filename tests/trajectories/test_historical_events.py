import json
from pathlib import Path
import tempfile
import unittest

from scripts.trajectories.historical_events import build, memberships, parse_month


def page(body):
    return {"parse": {"title": "Portal:Current events/January 2017", "revid": 123, "text": body}}


HTML = '''<div id="2017_January_25" class="current-events-main vevent">
<div class="current-events-content description">
<div class="current-events-content-heading">Politics and elections</div>
<ul><li><a href="/wiki/2017_French_presidential_election">French election</a>
<ul><li>Fillon faces allegations. <a class="external text" href="https://example.org/a">(News)</a></li>
<li>Hamon visits a town. <a class="external text" href="https://example.org/b">(News)</a></li></ul></li>
<li>Unrelated event. <a class="external text" href="https://france24.com/unrelated">(News)</a></li></ul>
</div></div><div id="2017_January_26" class="current-events-main vevent">
<div class="current-events-content description"></div></div>'''


class HistoricalEventsTests(unittest.TestCase):
    def test_leaf_occurrences_keep_context_and_separate_publisher_links(self):
        rows, days = parse_month(page(HTML))
        self.assertEqual(len(rows), 3)  # Parent election heading is not a fourth event.
        self.assertEqual(days, ["2017-01-25", "2017-01-26"])
        self.assertEqual(rows[0]["context"], ["French election"])
        self.assertEqual(rows[0]["sourceUrls"], ["https://example.org/a"])
        self.assertEqual(rows[1]["sourceUrls"], ["https://example.org/b"])
        self.assertFalse(rows[2]["franceMatchTerms"])  # France24 publisher is not French relevance.
        self.assertIsNone(rows[0]["occurrenceId"])
        self.assertFalse(rows[0]["rateFitEligible"])

    def test_unsupported_layout_is_missing_not_zero(self):
        with self.assertRaisesRegex(ValueError, "No supported daily"):
            parse_month(page("<p>No parser-compatible events</p>"))

    def test_new_style_bold_category_heading(self):
        html = HTML.replace('<div class="current-events-content-heading">Politics and elections</div>', '<p><b>Politics and elections</b></p>')
        rows, _ = parse_month(page(html))
        self.assertEqual(rows[0]["sourceCategory"], "Politics and elections")

    def test_internal_entity_urls_are_decoded_but_royal_is_not_a_political_actor(self):
        html = HTML.replace('Fillon faces allegations.', '<a href="/wiki/S%C3%A9gol%C3%A8ne_Royal">The candidate</a> speaks.')
        rows, _ = parse_month(page(html))
        self.assertIn("ségolène royal", rows[0]["franceMatchTerms"])
        html = HTML.replace('Unrelated event.', 'A royal wedding takes place.')
        rows, _ = parse_month(page(html))
        self.assertFalse(rows[2]["franceMatchTerms"])

    def test_stable_record_identity_despite_page_revision(self):
        original, _ = parse_month(page(HTML))
        changed = page(HTML)
        changed["parse"]["revid"] = 456
        updated, _ = parse_month(changed)
        self.assertEqual(original[0]["sourceRecordId"], updated[0]["sourceRecordId"])

    def test_overlapping_campaigns_and_inclusive_boundaries(self):
        campaigns = [{"id": "a", "start": "2024-06-01", "end": "2024-06-09"},
                     {"id": "b", "start": "2024-06-09", "end": "2024-07-07"}]
        self.assertEqual(memberships("2024-06-09", campaigns), ["a", "b"])
        self.assertEqual(memberships("2024-07-08", campaigns), [])

    def test_offline_build_preserves_missing_days_and_reproducible_artifacts(self):
        campaigns = [{"id": "test", "start": "2017-01-25", "firstRound": "2017-01-27", "end": "2017-01-27"}]
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "raw").mkdir()
            (out / "raw/January-2017.json").write_text(json.dumps(page(HTML)))
            first = build(campaigns, out, offline=True)
            second = build(campaigns, out, offline=True)
            self.assertEqual(first, second)
            self.assertEqual(first["campaigns"][0]["missingContainerDays"], ["2017-01-27"])
            self.assertEqual(first["campaigns"][0]["daysWithoutFranceCandidate"], 1)
            self.assertEqual(first["franceCandidateRecords"], 2)


if __name__ == "__main__":
    unittest.main()
