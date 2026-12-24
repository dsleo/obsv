"""Documentation schema coverage, local links, and weekly demo contract."""
from html.parser import HTMLParser
from pathlib import Path
import unittest

from scripts.trajectories.event_demo import run_demo
from scripts.trajectories.ontology import EVENT_SCHEMAS, EventType, LEGAL_EVENT_FLOW


DOCS_DIR = Path(__file__).resolve().parents[2] / "docs/trajectories"


class GuideHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.data_types: set[str] = set()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if "data-type" in attr_map:
            self.data_types.add(attr_map["data-type"])
        if tag in {"a", "link"} and "href" in attr_map:
            self.hrefs.append(attr_map["href"])


class EventGuideExamples(unittest.TestCase):
    def test_ontology_guide_lists_all_registered_event_types(self):
        parser = GuideHTMLParser()
        parser.feed((DOCS_DIR / "event-ontology.html").read_text(encoding="utf-8"))
        self.assertEqual(parser.data_types, set(EVENT_SCHEMAS))
        self.assertEqual({member.value for member in EventType}, set(EVENT_SCHEMAS))

    def test_validity_guide_documents_all_legal_process_transitions(self):
        text = (DOCS_DIR / "logic-constraints-review.html").read_text(encoding="utf-8")
        for event_type, transitions in LEGAL_EVENT_FLOW.items():
            self.assertIn(event_type, text)
            for _before, after in transitions:
                self.assertIn(after, text)

    def test_trajectory_html_local_links_exist(self):
        for page in sorted(DOCS_DIR.glob("*.html")):
            parser = GuideHTMLParser()
            parser.feed(page.read_text(encoding="utf-8"))
            for href in parser.hrefs:
                if href.startswith(("http://", "https://", "#")):
                    continue
                target = (page.parent / href.split("#", 1)[0]).resolve()
                self.assertTrue(target.exists(), f"Broken link {href!r} in {page.name}")

    def test_weekly_demo_is_deterministic_and_simulates_both_streams(self):
        first = run_demo()
        second = run_demo()
        self.assertEqual(first, second)
        self.assertEqual(first["weeks"], 4)
        planned = [e for week in first["weeksTrace"] for e in week["planned"]]
        sampled = [e for week in first["weeksTrace"] for e in week["sampled"]]
        self.assertTrue(planned)
        self.assertTrue(sampled)
        self.assertTrue(all(e["type"] != "withdrawal" for e in planned))
        for week in first["weeksTrace"]:
            diagnostics = week["campaignSampling"]
            self.assertEqual(diagnostics["requested"], diagnostics["emitted"] +
                             diagnostics["unavailableType"] + diagnostics["exhaustedSlots"])
            self.assertEqual(diagnostics["emitted"], len(week["sampled"]))



if __name__ == "__main__":
    unittest.main()
