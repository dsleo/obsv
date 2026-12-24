"""Apply one summary-level review/disposition policy to 2007/12/22 WCEP queues.

The mappings are provisional summary triage, not source-verified canonical
occurrences. They are kept separate from the authoritative annotations so
they cannot silently enter the historical parameter fitter.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.historical_selection import select_occurrences

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
BENCHMARK = EVENTS / "benchmark"
SOURCE_HASH = "ef9467dafa8a71b766d4f63fba16e07f707ec4562252428f2ecb8bf2085270b9"
CAMPAIGNS = {
    "fr-presidential-2007": (date(2007, 4, 22), 2007),
    "fr-presidential-2012": (date(2012, 4, 22), 2012),
    "fr-presidential-2022": (date(2022, 4, 10), 2022),
}
CAMPAIGN_TYPES = {"campaign_visit", "campaign_interview", "proposal", "withdrawal", "withdrawal_with_endorsement",
                  "endorsement", "debate", "agreement_ratified", "primary_candidacy",
                  "primary_result", "statement", "non_candidacy", "candidacy"}


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(*, events=None, benchmark=None) -> dict:
    events = events or EVENTS
    benchmark = benchmark or BENCHMARK
    decisions_file = json.loads((events / "benchmark/wcep-summary-review-decisions-v2.json").read_text())
    decisions = decisions_file["decisionsBySourceId"]
    source_path = events / "france-candidates.jsonl"
    source_bytes = source_path.read_bytes()
    if sha256(source_bytes).hexdigest() != decisions_file["sourceFileSha256"]:
        raise ValueError("Manual row-index review is pinned to a different source corpus")
    source = [json.loads(line) for line in source_bytes.decode("utf-8").splitlines() if line.strip()]
    canonical = json.loads((events / "annotations/occurrences.json").read_text(encoding="utf-8"))["occurrences"]
    exact_sources: dict[str, list[str]] = {}
    for occurrence in canonical:
        if occurrence["review"]["status"] not in {"agent_checked", "independently_accepted"}:
            continue
        for evidence in occurrence.get("evidence", []):
            source_id = evidence.get("sourceRecordId", "")
            if source_id.startswith("wcep:"):
                exact_sources.setdefault(source_id, []).append(occurrence["occurrenceId"])

    rows = []
    summaries = {}
    for campaign_id, (first_round, year) in CAMPAIGNS.items():
        end = first_round.fromordinal(first_round.toordinal() - 1)
        start = end.fromordinal(end.toordinal() - 139)
        source_rows = [row for row in source if campaign_id in row.get("campaignIds", [])
                       and row.get("date") and start.isoformat() <= row["date"] <= end.isoformat()]
        if campaign_id == "fr-presidential-2007" and len(source_rows) != 31:
            raise ValueError("Unexpected 2007 candidate row count")
        if campaign_id == "fr-presidential-2012" and len(source_rows) != 51:
            raise ValueError("Unexpected 2012 candidate row count")
        if campaign_id == "fr-presidential-2022" and len(source_rows) != 87:
            raise ValueError("Unexpected 2022 candidate row count")
        dispositions = Counter()
        types = Counter()
        arrivals = Counter()
        campaign_arrivals = Counter()
        planned_arrivals = Counter()
        canonical_window = select_occurrences(events, campaign_id, start, end, supported_only=False)
        for index, row in enumerate(source_rows, start=1):
            decision = decisions[row["sourceRecordId"]]
            if decision["campaignId"] != campaign_id:
                raise ValueError("Source decision campaign mismatch")
            kind = decision["eventTypeSuggestion"]
            exact = exact_sources.get(row["sourceRecordId"], [])
            disposition = "linked_to_existing_canonical_occurrence" if exact else decision["disposition"]
            reason = "Exact source-ID link; semantic duplicates still require review" if exact else decision["reason"]
            canonical_ids = exact
            mode = ("campaign_dependent" if kind in CAMPAIGN_TYPES else "planned_sequence" if kind else None)
            rate_role = decision["rateRole"]
            same_day = [item["occurrenceId"] for item in canonical_window
                        if item["occurred"]["startDate"] == row["date"]]
            review = {
                "campaignId": campaign_id,
                "window": {"start": start.isoformat(), "end": end.isoformat(), "weeks": 20},
                "sourceRecordId": row["sourceRecordId"],
                "date": row["date"],
                "summary": row["summary"],
                "sourceUrls": row.get("sourceUrls", []),
                "pageUrl": row.get("pageUrl"),
                "eventTypeSuggestion": kind,
                "generationModeSuggestion": mode,
                "disposition": disposition,
                "rateRole": rate_role,
                "canonicalOccurrenceIds": canonical_ids,
                "sameDayCanonicalIdsForManualReviewOnly": same_day,
                "threadIdSuggestion": decision.get("threadIdSuggestion"),
                "reviewStatus": "summary_triage_only_source_and_independent_review_pending",
                "reviewer": "assistant_first_pass",
                "reason": reason,
                "rateFitEligible": False,
            }
            rows.append(review)
            dispositions[disposition] += 1
            if kind:
                types[kind] += 1
            if rate_role == "arrival_candidate" and kind:
                arrivals[kind] += 1
                if mode == "campaign_dependent":
                    campaign_arrivals[kind] += 1
                else:
                    planned_arrivals[kind] += 1

        summaries[campaign_id] = {
            "window": {"start": start.isoformat(), "end": end.isoformat(), "weeks": 20},
            "wcepFranceCandidateSummaries": len(source_rows),
            "provisionalNewOccurrenceCandidatesSummaryTriageOnly": sum(arrivals.values()),
            "provisionalCandidateIntensityPerWeekSummaryTriageOnly": round(sum(arrivals.values()) / 20, 3),
            "canonicalAnnotationRows": len(canonical_window),
            "canonicalSupportedRows": sum(item["mapping"].get("status") == "supported" for item in canonical_window),
            "canonicalOntologyGaps": sum(item["mapping"].get("status") == "ontology_gap" for item in canonical_window),
            "exactWcepSourceLinksToCanonical": sum(bool(exact_sources.get(row["sourceRecordId"])) for row in source_rows),
            "summaryTriageDispositionCounts": dict(sorted(dispositions.items())),
            "provisionalTypeCountsAcrossIncludedAndUpdates": dict(sorted(types.items())),
            "provisionalArrivalCandidatesByMode": {
                "campaign_dependent": {key: campaign_arrivals[key] for key in sorted(campaign_arrivals)},
                "planned_sequence": {key: planned_arrivals[key] for key in sorted(planned_arrivals)},
            },
            "fitEligibleRows": 0,
            "interpretation": "Source-summary queue disposition only; counts are not canonical incidence estimates.",
        }

    # Carry forward the previously adjudicated 2017 source-to-occurrence
    # crosswalk in the same row structure instead of reopening its decisions.
    campaign_id = "fr-presidential-2017"
    first_round = date(2017, 4, 23)
    end = date(2017, 4, 22)
    start = date.fromordinal(end.toordinal() - 139)
    source_by_id = {row["sourceRecordId"]: row for row in source}
    old_crosswalk = load_jsonl(events / "benchmark/wcep-2017-20-week-canonical-crosswalk.jsonl")
    old_occurrences = select_occurrences(events, campaign_id, start, end, supported_only=False)
    disposition_counts = Counter()
    type_counts = Counter()
    linked_source_rows = 0
    for old in old_crosswalk:
        source_row = source_by_id[old["sourceRecordId"]]
        linked = [rid for rid in old.get("canonicalOccurrenceIds", []) if rid in {r["occurrenceId"] for r in old_occurrences}]
        status = old.get("triageStatus", "needs_human_review")
        suggestion = old.get("ontologySuggestion")
        mode = ("campaign_dependent" if status == "campaign_event_existing_type" else
                "planned_sequence" if status in {"context_existing_type", "compound_existing_types"} else None)
        review = {
            "campaignId": campaign_id,
            "window": {"start": start.isoformat(), "end": end.isoformat(), "weeks": 20},
            "sourceRecordId": old["sourceRecordId"],
            "date": old.get("listingDate", source_row.get("date")),
            "summary": old.get("summary", source_row["summary"]),
            "sourceUrls": old.get("sourceUrls", source_row.get("sourceUrls", [])),
            "pageUrl": source_row.get("pageUrl"),
            "eventTypeSuggestion": suggestion,
            "generationModeSuggestion": mode,
            "disposition": old["disposition"],
            "rateRole": "linked_source_review_pending_independent_review" if linked else "not_canonical_arrival",
            "canonicalOccurrenceIds": linked,
            "sameDayCanonicalIdsForManualReviewOnly": [],
            "threadIdSuggestion": None,
            "reviewStatus": old.get("reviewStatus", "triage_only"),
            "reviewer": "carried_forward_2017_crosswalk",
            "reason": old.get("reviewDecision") or old.get("triageStatus"),
            "rateFitEligible": False,
        }
        rows.append(review)
        disposition_counts[old["disposition"]] += 1
        if suggestion:
            type_counts[str(suggestion)] += 1
        linked_source_rows += bool(linked)
    summaries[campaign_id] = {
        "window": {"start": start.isoformat(), "end": end.isoformat(), "weeks": 20},
        "wcepFranceCandidateSummaries": len(old_crosswalk),
        "canonicalAnnotationRows": len(old_occurrences),
        "canonicalSupportedRows": sum(item["mapping"].get("status") == "supported" for item in old_occurrences),
        "canonicalOntologyGaps": sum(item["mapping"].get("status") == "ontology_gap" for item in old_occurrences),
        "exactWcepSourceLinksToCanonical": linked_source_rows,
        "summaryTriageDispositionCounts": dict(sorted(disposition_counts.items())),
        "provisionalTypeCountsAcrossIncludedAndUpdates": dict(sorted(type_counts.items())),
        "provisionalArrivalCandidatesByMode": {"carriedForward2017OntologySuggestions": dict(sorted(type_counts.items()))},
        "fitEligibleRows": 0,
        "interpretation": "Existing 2017 crosswalk carried forward; independent review remains pending for linked sources.",
    }

    # The canonical Ukraine event has an exact WCEP source ID, but the summary
    # contains no France keyword and is therefore absent from the France-filtered
    # 87-row queue. Record that retrieval-policy miss explicitly.
    global_path = events / "global-context.jsonl.gz"
    import gzip
    with gzip.open(global_path, "rt", encoding="utf-8") as source:
        global_rows = [json.loads(line) for line in source]
    invasion_id = "wcep:455ba42ec82e5c65937e4c35"
    invasion = next(row for row in global_rows if row["sourceRecordId"] == invasion_id)
    supplemental_exact = {
        "sourceRecordId": invasion_id,
        "date": invasion["date"],
        "summary": invasion["summary"],
        "franceMatchTerms": invasion["franceMatchTerms"],
        "disposition": "linked_to_existing_canonical_occurrence",
        "canonicalOccurrenceIds": exact_sources.get(invasion_id, []),
        "reason": "Exact WCEP link to the accepted Ukraine invasion context event; omitted from France-only candidate queue because its summary has no France match term.",
    }

    # Date overlap alone creates false links on Jan 15 and Mar 3, 2022. Keep
    # these explicit to prevent automatic same-day deduplication.
    date_collision_ids = {row["sourceRecordId"]: row["sameDayCanonicalIdsForManualReviewOnly"]
                          for row in rows if row["sameDayCanonicalIdsForManualReviewOnly"]}
    summaries = dict(sorted(summaries.items()))
    report = {
        "schemaVersion": 1,
        "datasetId": "france-presidential-wcep-reconciliation-v1",
        "policy": {
            "window": "Exactly 140 days ending the day before first round, inclusive.",
            "identity": "Exact evidence/source ID or semantic event match only; same date is never enough to merge.",
            "counting": "One distinct happening per canonical occurrence; reports about the same happening link to it; repeated daily measures in one continuous story are updates, not new arrivals; follow-up legal/process stages remain linked to a thread.",
            "mapping": "Campaign-dependent types require a direct election/candidate action; other included events map to planned_sequence context or legal types; unsupported structural events are marked possible ontology gaps.",
            "eligibility": "All new WCEP dispositions are summary-only and not rateFitEligible until publisher/date verification and independent review.",
        },
        "sourceFileSha256": decisions_file["sourceFileSha256"],
        "countingPolicyId": decisions_file["policyId"],
        "decisionKey": "stable_sourceRecordId",
        "windows": summaries,
        "dateOnlyMatchWarning": {
            "candidateSourceRecordsWithSameDayCanonicalRows": date_collision_ids,
            "count": len(date_collision_ids),
            "note": "These are different events sharing a calendar date; do not deduplicate by date alone.",
        },
        "supplementalGlobalContextExactLink": supplemental_exact,
        "keyFinding": "The 87-row 2022 France-filtered WCEP queue has no exact source-ID links to the current canonical annotations; the Ukraine invasion is one exact global-context match but is excluded by the France keyword filter. Most existing campaign annotations were sourced outside WCEP, so the 87 summaries require semantic disposition rather than row-to-row matching.",
        "limitations": [
            "All new ontology and scope labels are provisional summaries-only triage; publisher articles have not been independently reviewed.",
            "WCEP daily listing dates are not independently verified occurrence or first-known dates.",
            "Candidate summary inclusion is not a continuous-news census and cannot establish true zero-event days.",
            "No row in the new summary queue is eligible for parameter fitting until independent review is complete.",
            "The 2007, 2012 and 2022 queues differ in source-era/editorial coverage; raw candidate totals are not directly comparable incidence.",
        ],
    }
    (benchmark / "france-presidential-wcep-reconciliation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (benchmark / "france-presidential-wcep-reconciliation.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8")
    (benchmark / "france-presidential-wcep-supplemental-global-links.json").write_text(
        json.dumps([supplemental_exact], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = main()
    print(json.dumps({key: {
        "sourceRows": value["wcepFranceCandidateSummaries"],
        "canonicalAnnotations": value["canonicalAnnotationRows"],
        "exactWcepLinks": value["exactWcepSourceLinksToCanonical"],
        "dispositions": value["summaryTriageDispositionCounts"],
        "candidateTypes": value["provisionalArrivalCandidatesByMode"],
    } for key, value in result["windows"].items()}, indent=2))
