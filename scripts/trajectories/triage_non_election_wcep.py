"""Create a provisional custom-ontology triage for 2018/2023 WCEP summaries.

This is a manual first-pass mapping from the displayed WCEP summary only. It
does not verify linked publisher articles, assign canonical occurrence IDs, or
replace independent review. It exists to measure how much the source candidates
could contribute to a custom-ontology fit after review.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
BASE = EVENTS / "benchmark/non-election-wcep"
OUT = EVENTS / "benchmark"
FOLLOW_UP = {"investigation_opened", "charge_issued", "decision_issued", "appeal_filed"}
ARRIVAL_TYPES = (
    "context:economy", "context:institutional", "context:justice",
    "context:security", "context:social", "judicial_matter_opened",
)

# Indexes refer to the deterministic date/sourceRecordId-sorted WCEP France
# candidate file. The reason labels deliberately describe a source-summary
# triage, not a fully adjudicated historical event.
TYPE_BY_INDEX = {
    1:"context:social", 2:"context:security", 3:"context:institutional", 4:"context:social",
    5:"context:security", 6:"context:social", 7:"context:institutional", 8:"context:social",
    10:"context:security", 11:"context:institutional", 12:"context:social", 13:"context:security",
    14:"charge_issued", 15:"context:justice", 16:"context:security", 17:"context:economy",
    18:"context:security", 19:"context:social", 20:"context:security", 21:"context:security",
    22:"investigation_opened", 23:"charge_issued", 24:"context:justice", 25:"context:social",
    26:"context:security", 27:"investigation_opened", 28:"charge_issued", 29:"investigation_opened",
    31:"decision_issued", 32:"charge_issued", 33:"context:security", 34:"context:social",
    35:"context:institutional", 36:"context:security", 37:"context:social", 38:"context:institutional",
    40:"context:social", 41:"context:security", 42:"context:security", 43:"context:security",
    44:"context:security", 45:"judicial_matter_opened", 46:"context:security", 47:"context:security",
    48:"decision_issued", 49:"context:security", 50:"context:security", 51:"decision_issued",
    52:"context:security", 53:"decision_issued", 54:"context:institutional", 56:"context:security",
    57:"context:security", 58:"context:social", 59:"context:security", 60:"context:social",
    61:"context:economy", 62:"context:security", 63:"context:social",
    65:"context:security", 67:"context:social", 68:"context:institutional", 70:"context:security",
    71:"context:security", 73:"context:social", 74:"context:security", 75:"context:security",
    77:"context:social", 78:"decision_issued", 79:"context:institutional", 80:"context:institutional",
    81:"context:social", 82:"context:institutional", 83:"context:institutional", 84:"context:social",
    85:"context:social", 86:"context:institutional", 87:"decision_issued", 88:"context:security",
    90:"context:security", 91:"context:institutional", 92:"context:institutional", 94:"context:institutional",
}
EXCLUDE = {
    9:"not a reported event (proposal/response is only a speculative statement)",
    30:"scientific discovery is outside the current campaign-context event scope",
    39:"sports competition accident excluded by the current context scope",
    55:"art-forgery discovery excluded as low-relevance cultural news under this pass",
    64:"French Polynesia election: excluded from non-presidential campaign exposure",
    66:"individual death excluded as not a high-impact public context event under this pass",
    69:"sports competition result excluded by the current context scope",
    72:"sports competition result excluded by the current context scope",
    76:"sports competition result excluded by the current context scope",
    89:"French Polynesia election: excluded from non-presidential campaign exposure",
    93:"French Polynesia election: excluded from non-presidential campaign exposure",
}


def rate_summary(count: int, weeks: float = 20) -> dict:
    rng = random.Random(20261209 + count)
    draws = sorted(rng.gammavariate(count + 0.5, 1 / weeks) for _ in range(100_000))
    return {"count": count, "weeks": weeks, "posteriorMeanPerWeek": (count + 0.5) / weeks,
            "posterior90PctPerWeek": [draws[4_999], draws[94_999]],
            "prior": "Gamma(shape=0.5, rate=0); 20-week exposure"}


def build() -> dict:
    source_path = BASE / "france-candidates.jsonl"
    source_bytes = source_path.read_bytes()
    expected_source_hash = "a767f3b0098e0e9d30a882dd517cc677e28201f250dd820980a9bc63684ed77e"
    if sha256(source_bytes).hexdigest() != expected_source_hash:
        raise ValueError("The provisional row-index crosswalk is pinned to a different source file hash")
    source = [json.loads(line) for line in source_bytes.decode("utf-8").splitlines() if line.strip()]
    if len(source) != 94 or set(TYPE_BY_INDEX) | set(EXCLUDE) != set(range(1, 95)):
        raise ValueError("The provisional index crosswalk no longer matches the 94-row source file")
    reviewed = []
    summaries = {}
    for index, row in enumerate(source, start=1):
        kind = TYPE_BY_INDEX.get(index)
        if kind:
            generation_mode = "planned_sequence"
            disposition = "provisional_include"
            fit_role = "follow_up" if kind in FOLLOW_UP else "arrival"
            reason = "first-pass custom-ontology mapping from WCEP summary; linked article and date not independently checked"
        else:
            generation_mode = None
            disposition = "provisional_exclude"
            fit_role = None
            reason = EXCLUDE[index]
        reviewed.append({
            "windowId": row["campaignIds"][0],
            "sourceRecordId": row["sourceRecordId"],
            "date": row["date"],
            "summary": row["summary"],
            "sourceUrls": row.get("sourceUrls", []),
            "pageUrl": row.get("pageUrl"),
            "eventType": kind,
            "generationMode": generation_mode,
            "disposition": disposition,
            "rateFitRole": fit_role,
            "canonicalOccurrenceId": None,
            "reviewStatus": "provisional_summary_triage_independent_review_pending",
            "reviewer": "assistant_first_pass",
            "reason": reason,
            "rateFitEligible": False,
        })

    for window_id in ("fr-non-election-2018", "fr-non-election-2023"):
        rows = [row for row in reviewed if row["windowId"] == window_id]
        included = [row for row in rows if row["disposition"] == "provisional_include"]
        arrivals = [row for row in included if row["rateFitRole"] == "arrival"]
        followups = [row for row in included if row["rateFitRole"] == "follow_up"]
        all_counts = Counter(row["eventType"] for row in included)
        arrival_counts = Counter(row["eventType"] for row in arrivals)
        summary = {
            "sourceSummaryRows": len(rows),
            "provisionallyIncludedRows": len(included),
            "provisionallyExcludedRows": len(rows) - len(included),
            "arrivalRows": len(arrivals),
            "followUpRowsExcludedFromArrivalRate": len(followups),
            "provisionalAllTypeCounts": dict(sorted(all_counts.items())),
            "provisionalArrivalTypeCounts": dict(sorted(arrival_counts.items())),
            "provisionalArrivalTypeSharesDirichlet1": {
                kind: (arrival_counts.get(kind, 0) + 1) / (len(arrivals) + len(ARRIVAL_TYPES))
                for kind in ARRIVAL_TYPES
            },
            "arrivalRate": rate_summary(len(arrivals)),
            "reviewStatus": "not_rate_fit_eligible_pending_source_and_independent_review",
        }
        summaries[window_id] = summary

    arrival_counts = Counter()
    for row in reviewed:
        if row["disposition"] == "provisional_include" and row["rateFitRole"] == "arrival":
            arrival_counts[row["eventType"]] += 1
    rates = [summaries[key]["arrivalRate"]["posteriorMeanPerWeek"]
             for key in ("fr-non-election-2018", "fr-non-election-2023")]
    pooled_arrivals = sum(summaries[key]["arrivalRows"] for key in summaries)
    report = {
        "schemaVersion": 1,
        "datasetId": "france-non-presidential-wcep-provisional-ontology-triage-v1",
        "mappingMethod": "Manual first-pass mapping from WCEP summary only; no linked publisher article verification, no canonical occurrence adjudication, independent reviewer pending.",
        "sourceFileSha256": expected_source_hash,
        "countingPolicy": "One included WCEP summary is a provisional candidate occurrence; legal stage updates are retained but excluded from independent planned-arrival rates; local French Polynesia election stories are excluded from presidential campaign/context rate estimation.",
        "windows": summaries,
        "crossWindowArrivalRateSensitivity": {
            "posteriorMeansPerWeek": rates,
            "meanAcrossWindows": sum(rates) / len(rates),
            "sampleSdAcrossWindows": (sum((x - sum(rates)/len(rates))**2 for x in rates) / (len(rates)-1))**0.5,
            "pooledCommonRateSensitivity": rate_summary(pooled_arrivals, 40),
            "pooledArrivalTypeCounts": dict(sorted(arrival_counts.items())),
            "pooledDirichlet1TypeShares": {
                kind: (arrival_counts.get(kind, 0) + 1) / (pooled_arrivals + len(ARRIVAL_TYPES))
                for kind in ARRIVAL_TYPES
            },
            "status": "sensitivity_only_not_a_generator_parameter_fit",
        },
        "limitations": [
            "WCEP summaries are editorially selected and are not a complete news observation frame.",
            "Linked publishers, occurrence dates and first-known dates were not independently checked in this pass.",
            "The one-summary-one-candidate policy can split one continuing story into multiple rows; those rows need occurrence/thread adjudication.",
            "Classifications are provisional and were not blinded or independently reviewed.",
            "Do not apply these provisional rates or type probabilities to demo defaults before source review and independent adjudication.",
        ],
    }
    (OUT / "france-non-election-wcep-provisional-ontology-triage.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (BASE / "provisional-ontology-triage.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in reviewed),
        encoding="utf-8")
    return report


if __name__ == "__main__":
    report = build()
    print(json.dumps({key: {"sourceRows": value["sourceSummaryRows"],
                            "included": value["provisionallyIncludedRows"],
                            "arrivals": value["arrivalRows"],
                            "arrivalRateMean": value["arrivalRate"]["posteriorMeanPerWeek"],
                            "types": value["provisionalArrivalTypeCounts"]}
                      for key, value in report["windows"].items()}, indent=2))
