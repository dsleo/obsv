"""Build a blank adjudication worksheet sample from the 2017 GDELT window.

Two samples are drawn with a fixed seed (2017):

* sample-candidate.csv: 120 rows from the candidate-actor review file, stratified
  by window week (20 weeks of 7 days from 2016-12-04) and by CAMEO event root.
  Weeks receive equal shares (6 rows each); within a week, rows are allocated to
  CAMEO roots proportionally (largest remainder) and drawn at random.
* sample-background.csv: 30 rows drawn uniformly at random from the main 2017
  window file, excluding every candidate-actor row. These give recall context.

The reviewer columns are left blank. This script records no adjudication answers
and does not decide whether any row is a campaign occurrence.

Regenerate:
    python3 scripts/trajectories/build_adjudication_sample.py
Self-check (reproducibility, no duplicate globalEventId):
    python3 -m unittest discover -s scripts/trajectories -p build_adjudication_sample.py
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from pathlib import Path
import csv
import json
import random
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
CANDIDATE_SOURCE = EVENTS / "gdelt-candidate-actor-review-2017-window.jsonl"
MAIN_SOURCE = EVENTS / "gdelt-events-fr-presidential-2017-window.jsonl"
OUT = EVENTS / "adjudication-2017"
CANDIDATE_CSV = OUT / "sample-candidate.csv"
BACKGROUND_CSV = OUT / "sample-background.csv"

SEED = 2017
WINDOW_START = date(2016, 12, 4)
WINDOW_WEEKS = 20
CANDIDATE_N = 120
BACKGROUND_N = 30

ACTORS = re.compile(
    r"\b(macron|fillon|hamon|jadot|le pen|m[eé]lenchon|bayrou|valls|hollande|"
    r"arthaud|asselineau|dupont.?aignan|lassalle|poutou|cheminade|juppe|"
    r"pecresse|ciotti|taubira|rivasi|rousseau)\b",
    re.I,
)

COLUMNS = [
    "sample_id", "globaleventid", "sqldate", "week", "event_code", "actor1",
    "actor2", "source_url", "machine_note",
]
REVIEW_COLUMNS = ["reviewer_occurrence", "reviewer_event_type", "reviewer_notes"]


def window_week(event_date: str) -> int:
    """Return 1..20 for the 7-day window week containing event_date."""
    week = (date.fromisoformat(event_date) - WINDOW_START).days // 7 + 1
    if not 1 <= week <= WINDOW_WEEKS:
        raise ValueError(f"{event_date} lies outside the 2017 window")
    return week


def read_jsonl(path: Path):
    with path.open(encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def is_candidate(row: dict) -> bool:
    return bool(ACTORS.search(row.get("actor1Name", "")) or ACTORS.search(row.get("actor2Name", "")))


def stratum_targets(rows: list[dict], total: int) -> dict[tuple[int, str], int]:
    """Allocate `total` draws over (week, eventRootCode) strata."""
    counts: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        counts[window_week(row["eventDate"])][row["eventRootCode"]] += 1
    weeks = sorted(counts)
    base, extra = divmod(total, len(weeks))
    targets: dict[tuple[int, str], int] = {}
    for index, week in enumerate(weeks):
        week_target = base + (1 if index < extra else 0)
        sizes = counts[week]
        week_total = sum(sizes.values())
        if week_target > week_total:
            raise ValueError(f"week {week} has {week_total} rows, fewer than its target {week_target}")
        quotas = {root: week_target * n / week_total for root, n in sizes.items()}
        allocation = {root: int(quota) for root, quota in quotas.items()}
        remaining = week_target - sum(allocation.values())
        ranked = sorted(quotas, key=lambda root: (-(quotas[root] - allocation[root]), root))
        for root in ranked[:remaining]:
            allocation[root] += 1
        for root, count in allocation.items():
            if count:
                targets[(week, root)] = count
    if sum(targets.values()) != total:
        raise AssertionError("stratum allocation does not sum to the requested total")
    return targets


def sample_candidates(rows: list[dict], seed: int = SEED) -> list[dict]:
    groups: dict[tuple[int, str], list[dict]] = defaultdict(list)
    for row in rows:
        groups[(window_week(row["eventDate"]), row["eventRootCode"])].append(row)
    targets = stratum_targets(rows, CANDIDATE_N)
    rng = random.Random(seed)
    chosen: list[dict] = []
    for key in sorted(targets):
        pool = sorted(groups[key], key=lambda row: row["globalEventId"])
        chosen.extend(rng.sample(pool, targets[key]))
    return chosen


def sample_background(pool: list[dict], seed: int = SEED) -> list[dict]:
    ordered = sorted(pool, key=lambda row: row["globalEventId"])
    return random.Random(f"{seed}:background").sample(ordered, BACKGROUND_N)


def worksheet_rows(chosen: list[dict], prefix: str) -> list[dict]:
    rows = []
    for index, row in enumerate(sorted(chosen, key=lambda r: (r["eventDate"], r["globalEventId"])), 1):
        hits = "; ".join(row.get("candidateActorHits", [])) or "none"
        note = (
            f"candidateActorHits={hits}; matchBasis={row.get('matchBasis', '')}; "
            f"eventRootCode={row['eventRootCode']}; quadClass={row.get('quadClass', '')}; "
            f"numArticles={row.get('numArticles', '')}; numMentions={row.get('numMentions', '')}; "
            f"ontologySuggestion={row.get('ontologySuggestion', '')}"
        )
        rows.append({
            "sample_id": f"{prefix}{index:03d}",
            "globaleventid": row["globalEventId"],
            "sqldate": row["eventDate"],
            "week": window_week(row["eventDate"]),
            "event_code": row["eventCode"],
            "actor1": row.get("actor1Name", ""),
            "actor2": row.get("actor2Name", ""),
            "source_url": row.get("sourceUrl", ""),
            "machine_note": note,
        })
    return rows


def write_worksheet(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=COLUMNS + REVIEW_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, **{column: "" for column in REVIEW_COLUMNS}})


def build() -> dict:
    candidate_rows = list(read_jsonl(CANDIDATE_SOURCE))
    candidate_ids = {row["globalEventId"] for row in candidate_rows}
    chosen_candidates = sample_candidates(candidate_rows)

    pool = [
        row for row in read_jsonl(MAIN_SOURCE)
        if row["globalEventId"] not in candidate_ids and not is_candidate(row)
    ]
    chosen_background = sample_background(pool)

    candidate_sheet = worksheet_rows(chosen_candidates, "C")
    background_sheet = worksheet_rows(chosen_background, "B")
    ids = [row["globaleventid"] for row in candidate_sheet + background_sheet]
    assert len(ids) == len(set(ids)), "duplicate globalEventId across the two samples"
    assert len(candidate_sheet) == CANDIDATE_N and len(background_sheet) == BACKGROUND_N

    OUT.mkdir(parents=True, exist_ok=True)
    write_worksheet(CANDIDATE_CSV, candidate_sheet)
    write_worksheet(BACKGROUND_CSV, background_sheet)
    return {
        "candidateRows": len(candidate_sheet),
        "backgroundRows": len(background_sheet),
        "backgroundPoolRows": len(pool),
        "candidateMissingSourceUrl": sum(not row["source_url"].strip() for row in candidate_sheet),
        "backgroundMissingSourceUrl": sum(not row["source_url"].strip() for row in background_sheet),
    }


class AdjudicationSampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candidate_rows = list(read_jsonl(CANDIDATE_SOURCE))

    def test_same_seed_gives_same_ids(self):
        first = [row["globalEventId"] for row in sample_candidates(self.candidate_rows, SEED)]
        second = [row["globalEventId"] for row in sample_candidates(self.candidate_rows, SEED)]
        self.assertEqual(first, second)
        self.assertEqual(len(first), CANDIDATE_N)

    def test_different_seed_changes_sample(self):
        first = {row["globalEventId"] for row in sample_candidates(self.candidate_rows, SEED)}
        other = {row["globalEventId"] for row in sample_candidates(self.candidate_rows, SEED + 1)}
        self.assertNotEqual(first, other)

    def test_candidate_sample_has_no_duplicate_global_event_id(self):
        ids = [row["globalEventId"] for row in sample_candidates(self.candidate_rows, SEED)]
        self.assertEqual(len(ids), len(set(ids)))

    def test_background_sample_is_reproducible_and_unique(self):
        pool = [
            {"globalEventId": str(900000 + i), "eventDate": "2017-02-01", "eventRootCode": "01",
             "eventCode": "010", "sourceUrl": "http://example.test/x"}
            for i in range(500)
        ]
        first = [row["globalEventId"] for row in sample_background(pool, SEED)]
        second = [row["globalEventId"] for row in sample_background(pool, SEED)]
        self.assertEqual(first, second)
        self.assertEqual(len(first), len(set(first)))
        self.assertEqual(len(first), BACKGROUND_N)

    def test_written_worksheets_have_no_duplicates_and_blank_review_columns(self):
        if not (CANDIDATE_CSV.exists() and BACKGROUND_CSV.exists()):
            self.skipTest("worksheets not generated yet; run the script first")
        ids = []
        for path in (CANDIDATE_CSV, BACKGROUND_CSV):
            with path.open(encoding="utf-8", newline="") as source:
                reader = csv.DictReader(source)
                self.assertEqual(reader.fieldnames, COLUMNS + REVIEW_COLUMNS)
                for row in reader:
                    ids.append(row["globaleventid"])
                    for column in REVIEW_COLUMNS:
                        self.assertEqual(row[column], "")
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    summary = build()
    print(json.dumps(summary, indent=2))
    print(f"wrote {CANDIDATE_CSV}")
    print(f"wrote {BACKGROUND_CSV}")
