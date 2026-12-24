"""Build comparable 20-week French election review queues and provisional fits.

WCEP summaries for elections without canonical annotations receive a separate
summary-level disposition, but remain ineligible for fitting. Only supported
canonical occurrences enter the custom-ontology posterior summaries. The
report keeps those evidence levels separate so source-selection volume is never
misreported as event incidence.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import re
import gzip
import random

from scripts.trajectories.historical_selection import select_occurrences

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
BENCHMARK = EVENTS / "benchmark"
CAMPAIGNS = {
    "fr-presidential-2007": date(2007, 4, 22),
    "fr-presidential-2012": date(2012, 4, 22),
    "fr-presidential-2017": date(2017, 4, 23),
    "fr-presidential-2022": date(2022, 4, 10),
}
CAMPAIGN_TYPES = (
    "campaign_visit", "campaign_interview", "proposal", "withdrawal", "withdrawal_with_endorsement",
    "endorsement", "debate", "agreement_ratified", "primary_candidacy",
    "primary_result", "statement", "non_candidacy", "candidacy",
)
PLANNED_TYPES = (
    "context:economy", "context:institutional", "context:justice",
    "context:security", "context:social", "judicial_matter_opened",
)
FOLLOW_UP = {"investigation_opened", "charge_issued", "decision_issued", "appeal_filed"}
CAMPAIGN_CUES = re.compile(
    r"candidate|presidential election|primary|nomination|withdraw|endorse|campaign|"
    r"debate|rally|candidacy|not seek|will not run|election campaign", re.I
)


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _rate_summary(count: int, weeks: float = 20.0) -> dict:
    # Jeffreys Gamma(1/2, 0) prior; sample directly from the exact posterior.
    rng = random.Random(20261209 + count)
    draws = sorted(rng.gammavariate(count + 0.5, 1 / weeks) for _ in range(100_000))
    return {"count": count, "weeks": weeks, "posteriorMeanPerWeek": (count + 0.5) / weeks,
            "posterior90PctPerWeek": [draws[4_999], draws[94_999]],
            "prior": "Gamma(shape=0.5, rate=0); posterior Gamma(count+0.5, rate=weeks)"}


def build(*, events=None, benchmark=None) -> dict:
    events = events or EVENTS
    benchmark = benchmark or BENCHMARK
    wcep = load_jsonl(events / "france-candidates.jsonl")
    annotations = json.loads((events / "annotations/occurrences.json").read_text(encoding="utf-8"))["occurrences"]
    crosswalk_path = events / "benchmark/wcep-2017-20-week-canonical-crosswalk.jsonl"
    crosswalk = {row["sourceRecordId"]: row for row in load_jsonl(crosswalk_path)} if crosswalk_path.exists() else {}
    bnf_rows = Counter()
    bnf_urls: dict[str, set[str]] = {}
    with gzip.open(events / "bnf-source-catalogue.jsonl.gz", "rt", encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            year = str(row.get("year"))
            bnf_rows[year] += 1
            bnf_urls.setdefault(year, set()).add(row.get("url", ""))
    windows = {}
    queue = []
    for campaign_id, first_round in CAMPAIGNS.items():
        end = first_round - timedelta(days=1)
        start = end - timedelta(days=139)
        cands = [row for row in wcep
                 if campaign_id in row.get("campaignIds", []) and row.get("date")
                 and start <= date.fromisoformat(row["date"]) <= end]
        for row in cands:
            prior_review = crosswalk.get(row["sourceRecordId"], {}) if campaign_id == "fr-presidential-2017" else {}
            queue.append({
                "campaignId": campaign_id,
                "window": {"start": start.isoformat(), "end": end.isoformat(), "days": 140},
                "sourceRecordId": row["sourceRecordId"],
                "date": row["date"],
                "summary": row["summary"],
                "sourceUrls": row.get("sourceUrls", []),
                "pageUrl": row.get("pageUrl"),
                "pageRevisionId": row.get("pageRevisionId"),
                "sourceCategory": row.get("sourceCategory"),
                "firstPassCue": bool(CAMPAIGN_CUES.search(row["summary"])),
                "reviewStatus": prior_review.get("reviewStatus", "unreviewed"),
                "canonicalOccurrenceIds": prior_review.get("canonicalOccurrenceIds", []),
                "mappingSuggestion": prior_review.get("ontologySuggestion"),
                "triageStatus": prior_review.get("triageStatus", "needs_human_review"),
                "reviewDecision": prior_review.get("reviewDecision"),
                "countingDisposition": prior_review.get("disposition"),
            })

        existing = select_occurrences(events, campaign_id, start, end, supported_only=False)
        supported = [row for row in existing if row["mapping"].get("status") == "supported"]
        campaign = [row for row in supported if row["mapping"].get("generationMode") == "campaign_dependent"]
        planned = [row for row in supported if row["mapping"].get("generationMode") == "planned_sequence"]
        arrivals = [row for row in planned if row["mapping"].get("eventType") not in FOLLOW_UP]
        campaign_rate = _rate_summary(len(campaign)) if supported else {
            "count": None, "weeks": 20, "posteriorMeanPerWeek": None,
            "status": "no_canonical_annotations_for_this_window",
        }
        planned_rate = _rate_summary(len(arrivals)) if supported else {
            "count": None, "weeks": 20, "posteriorMeanPerWeek": None,
            "status": "no_canonical_annotations_for_this_window",
        }
        campaign_counts = Counter(row["mapping"]["eventType"] for row in campaign)
        planned_counts = Counter(row["mapping"]["eventType"] for row in arrivals)
        windows[campaign_id] = {
            "window": {"start": start.isoformat(), "end": end.isoformat(), "weeks": 20},
            "wcepFranceCandidateSummaries": len(cands),
            "wcepSummariesWithCampaignCue": sum(bool(CAMPAIGN_CUES.search(row["summary"])) for row in cands),
            "bnfElectionSourceCatalog": {
                "catalogueRowsForBallotYear": bnf_rows[str(first_round.year)],
                "distinctUrlStringsForBallotYear": len(bnf_urls.get(str(first_round.year), set())),
                "contentDownloaded": False,
            },
            "canonicalAnnotationRows": len(existing),
            "supportedCanonicalRows": len(supported),
            "ontologyGapRows": sum(row["mapping"].get("status") == "ontology_gap" for row in existing),
            "campaignDependent": {
                "rate": campaign_rate,
                "typeCounts": {kind: campaign_counts.get(kind, 0) for kind in CAMPAIGN_TYPES},
                "empiricalTypeShares": {kind: campaign_counts.get(kind, 0) / len(campaign) if campaign else None
                                         for kind in CAMPAIGN_TYPES},
            },
            "plannedSequenceArrivals": {
                "rate": planned_rate,
                "typeCounts": {kind: planned_counts.get(kind, 0) for kind in PLANNED_TYPES},
                "empiricalTypeShares": {kind: planned_counts.get(kind, 0) / len(arrivals) if arrivals else None
                                         for kind in PLANNED_TYPES},
                "followUpsExcluded": len(planned) - len(arrivals),
            },
            "fitStatus": ("provisional_supported_annotations_only" if supported else "review_queue_only"),
        }

    # Window-level empirical spread. These are descriptive estimates from only
    # the windows with supported labels; no between-window population prior is
    # claimed from two campaigns.
    fit_campaigns = [x for x in windows.values() if x["supportedCanonicalRows"]]
    profile = {}
    stream_types = {"campaignDependent": CAMPAIGN_TYPES, "plannedSequenceArrivals": PLANNED_TYPES}
    for stream, declared_types in stream_types.items():
        rates = [x[stream]["rate"]["posteriorMeanPerWeek"] for x in fit_campaigns]
        counts = Counter({kind: sum(x[stream]["typeCounts"].get(kind, 0) for x in fit_campaigns)
                          for kind in declared_types})
        total_events = sum(counts.values())
        total_exposure = 20 * len(fit_campaigns)
        profile[stream] = {
            "windowsWithSupportedAnnotations": len(rates),
            "windowPosteriorMeansPerWeek": rates,
            "meanAcrossWindows": sum(rates) / len(rates) if rates else None,
            "sampleSdAcrossWindows": ((sum((v - sum(rates)/len(rates))**2 for v in rates)/(len(rates)-1))**0.5
                                       if len(rates) > 1 else None),
            "pooledCommonRateSensitivity": (_rate_summary(total_events, total_exposure) if total_exposure else None),
            "pooledTypeCounts": dict(counts),
            "pooledTypeSharesDirichlet1Sensitivity": {
                kind: (counts[kind] + 1) / (total_events + len(declared_types))
                for kind in declared_types
            } if total_events else None,
            "betweenWindowDistributionStatus": "descriptive_only_too_few_independently_reviewed_campaigns",
            "pooledFitWarning": "Only a sensitivity assuming comparable observation and a common process; incomplete annotations can bias rates and type shares.",
        }
    report = {
        "schemaVersion": 1,
        "datasetId": "france-presidential-20-week-window-expansion-v1",
        "policy": "Exactly 140 days ending the day before each first-round election; dates inclusive.",
        "sourceCandidatesAreNotCounts": True,
        "windows": windows,
        "crossWindowParameterSpread": profile,
        "limitations": [
            "2007, 2012 and 2022 WCEP summaries now have a first-pass disposition, but lack publisher-source verification and independent review; they do not enter canonical ontology rates or type mixes.",
            "WCEP is an editorially selected source and is not a continuous-news event census; its rows cannot establish true zero-event days.",
            "2017 and 2022 custom-ontology posteriors use only current supported annotations and inherit source-coverage and review limitations.",
            "The four windows are not exchangeable independent replicates: election rules, media coverage and source selection differ by year.",
            "Between-window parameter variance is descriptive only until more windows are adjudicated under the same policy.",
        ],
    }
    (benchmark / "france-presidential-20-week-window-expansion.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (benchmark / "france-presidential-20-week-wcep-review-queue.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in queue),
        encoding="utf-8")
    return report


if __name__ == "__main__":
    report = build()
    print(json.dumps({
        "windows": {key: {"wcepCandidates": row["wcepFranceCandidateSummaries"],
                           "annotations": row["canonicalAnnotationRows"],
                           "supported": row["supportedCanonicalRows"],
                           "campaignRateMean": row["campaignDependent"]["rate"]["posteriorMeanPerWeek"],
                           "plannedRateMean": row["plannedSequenceArrivals"]["rate"]["posteriorMeanPerWeek"]}
                    for key, row in report["windows"].items()},
        "crossWindowRateMeans": {key: row["pooledCommonRateSensitivity"]["posteriorMeanPerWeek"]
                                 for key, row in report["crossWindowParameterSpread"].items()},
        "queueRows": sum(row["wcepFranceCandidateSummaries"] for row in report["windows"].values()),
    }, indent=2))
