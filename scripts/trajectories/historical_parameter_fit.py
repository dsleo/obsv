"""Fit separate event-process parameters from the France 2017 annotation window.

Rates and categorical mixes use only supported canonical occurrences in the
20-week window. Planned-sequence legal follow-ups are excluded from arrival
rates and fitted as a separate discrete-time stage process. Every estimate is
conditional on the incomplete, not independently reviewed annotation set.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import json
import math
import random
from pathlib import Path


from scripts.trajectories.historical_selection import select_occurrences

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
OUT = EVENTS / "benchmark/france-2017-20-week-fitted-parameters.json"
START = date(2016, 12, 4)
END = date(2017, 4, 22)
WEEKS = 20
FOLLOW_UP = {"investigation_opened", "charge_issued", "decision_issued", "appeal_filed"}
CAMPAIGN_TYPES = (
    "campaign_visit", "campaign_interview", "proposal", "withdrawal", "withdrawal_with_endorsement",
    "endorsement", "debate", "agreement_ratified", "primary_candidacy",
    "primary_result", "statement", "non_candidacy", "candidacy",
)
PLANNED_ARRIVAL_TYPES = (
    "context:economy", "context:institutional", "context:justice",
    "context:security", "context:social", "judicial_matter_opened",
)
STAGE_BY_TYPE = {
    "judicial_matter_opened": "opened",
    "investigation_opened": "investigation",
    "charge_issued": "charged",
    "decision_issued": "decision",
    "appeal_filed": "appeal",
}
TRANSITIONS = {
    "opened": {"investigation": "investigation_opened", "decision": "decision_issued"},
    "investigation": {"decision": "decision_issued", "charged": "charge_issued"},
    "charged": {"decision": "decision_issued"},
    "decision": {"appeal": "appeal_filed"},
}


def _week(day: str) -> int:
    return (date.fromisoformat(day) - START).days // 7


def _posterior_rate(count: int) -> dict[str, object]:
    """Gamma(count + 1/2, rate=weeks), with simulation quantiles."""
    rng = random.Random(20171204 + count)
    draws = [rng.gammavariate(count + 0.5, 1 / WEEKS) for _ in range(100_000)]
    draws.sort()
    return {
        "observedAnnotationCount": count,
        "windowWeeks": WEEKS,
        "posteriorParameters": {"shape": count + 0.5, "rate": WEEKS, "scale": 1 / WEEKS},
        "posteriorMeanPerWeek": (count + 0.5) / WEEKS,
        "posterior90PctPerWeek": [draws[4_999], draws[94_999]],
        "prior": "Gamma(shape=0.5, rate=0.0) Jeffreys rate prior; posterior is Gamma(count+0.5, rate=window weeks)",
    }


def _type_cv(counts: Counter[str], types: tuple[str, ...], alpha: float) -> dict[str, float]:
    labels = [kind for kind in types for _ in range(counts.get(kind, 0))]
    log_losses, brier_scores = [], []
    for observed in labels:
        denominator = len(labels) - 1 + alpha * len(types)
        probabilities = {
            kind: (counts.get(kind, 0) - int(kind == observed) + alpha) / denominator
            for kind in types
        }
        log_losses.append(-math.log(probabilities[observed]))
        brier_scores.append(sum((probabilities[kind] - int(kind == observed)) ** 2 for kind in types))
    return {
        "meanLogLoss": sum(log_losses) / len(log_losses) if log_losses else float("inf"),
        "meanMulticategoryBrier": sum(brier_scores) / len(brier_scores) if brier_scores else float("inf"),
    }


def _select_type_alpha(counts: Counter[str], types: tuple[str, ...]) -> dict[str, object]:
    # Tune prior strength against annotation labels. The grid is deliberately
    # modest; this is calibration on the same small, incomplete case, not a
    # hyperparameter claim that generalizes to other elections.
    grid = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0)
    results = {str(alpha): _type_cv(counts, types, alpha) for alpha in grid}
    selected = min(grid, key=lambda alpha: results[str(alpha)]["meanLogLoss"])
    labels_total = sum(counts.values())
    uniform = {"meanLogLoss": math.log(len(types)),
               "meanMulticategoryBrier": 1 - 1 / len(types)}
    return {
        "selectedConcentrationPerType": selected,
        "selectionCriterion": "Lowest leave-one-occurrence-out categorical log loss on the accepted labels",
        "gridScores": results,
        "uniformReferenceScores": uniform,
        "labelsUsed": labels_total,
        "warning": "The concentration was selected on this same incomplete sample; use as a regularized development setting, not a validated general-election prior.",
    }


def _type_mix(counts: Counter[str], types: tuple[str, ...], alpha: float) -> dict[str, object]:
    total = sum(counts.values())
    alpha_counts = {kind: counts.get(kind, 0) + alpha for kind in types}
    alpha_total = sum(alpha_counts.values())
    tuning = _select_type_alpha(counts, types)
    return {
        "observedAnnotationCounts": {kind: counts.get(kind, 0) for kind in types},
        "selectedConcentrationPerType": alpha,
        "posteriorConcentrationParameters": alpha_counts,
        "posteriorMeanProbabilities": {kind: alpha_counts[kind] / alpha_total for kind in types},
        "empiricalFrequencies": ({kind: counts.get(kind, 0) / total for kind in types}
                                 if total else {kind: 0.0 for kind in types}),
        "priorStrengthSelection": tuning,
        "prior": f"Symmetric Dirichlet({alpha}) per type over {len(types)} declared generator event types",
    }


def _legal_transition_fit(rows: list[dict[str, object]]) -> dict[str, object]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        kind = row["mapping"]["eventType"]
        thread = row["mapping"].get("threadId")
        if thread and kind in STAGE_BY_TYPE:
            grouped[thread].append(row)
    exposures = Counter()
    events = Counter()
    chains = []
    left_truncated = []
    for thread, thread_rows in grouped.items():
        thread_rows.sort(key=lambda row: row["occurred"]["startDate"])
        stages = [(STAGE_BY_TYPE[row["mapping"]["eventType"]], _week(row["occurred"]["startDate"]))
                  for row in thread_rows]
        if stages[0][0] != "opened":
            left_truncated.append({"threadId": thread, "firstObservedStage": stages[0][0],
                                   "exposureBeforeFirstObservation": "unknown_not_counted"})
        for (stage, start_week), (next_stage, next_week) in zip(stages, stages[1:]):
            trials = max(0, next_week - start_week)
            if stage not in TRANSITIONS or next_stage not in TRANSITIONS[stage] or trials == 0:
                raise ValueError(f"Unsupported weekly legal transition: {thread}: {stage}->{next_stage}, trials={trials}")
            exposures[stage] += trials
            exposures["stay:" + stage] += trials - 1
            event_name = TRANSITIONS[stage][next_stage]
            events[event_name] += 1
            chains.append({"threadId": thread, "from": stage, "to": next_stage,
                           "elapsedWeeklyTrials": trials, "eventType": event_name})
        last_stage, last_week = stages[-1]
        if last_stage in TRANSITIONS:
            censored_trials = max(0, WEEKS - 1 - last_week)
            exposures[last_stage] += censored_trials
            exposures["stay:" + last_stage] += censored_trials
    estimates = {}
    for stage, choices in TRANSITIONS.items():
        # A symmetric Dirichlet(1/2) prior covers every observed transition and
        # the implicit "stay" outcome. For unseen decision-stage exposure the
        # posterior is just the prior and is explicitly flagged below.
        outcomes = ["stay", *choices.values()]
        observed_total = exposures[stage]
        denominator = observed_total + 0.5 * len(outcomes)
        estimates[stage] = {
            "exposureTrials": observed_total,
            "observedTransitionCounts": {name: events.get(name, 0) for name in choices.values()},
            "posteriorMeanProbabilities": {
                name: (events.get(name, 0) + 0.5) / denominator for name in choices.values()
            },
            "posteriorMeanStayProbability": (exposures["stay:" + stage] + 0.5) / denominator,
            "dataSupported": observed_total > 0,
            "appliedProbabilities": {
                name: ((events.get(name, 0) + 0.5) / denominator
                       if observed_total > 0 else (0.30 if name == "appeal_filed" else 0.0))
                for name in choices.values()
            },
            "appliedBasis": ("Jeffreys-smoothed estimate from the observed 2017 thread and exposure"
                             if observed_total > 0 else "No historical exposure; retained the demo's 0.30 appeal assumption"),
        }
    return {
        "method": "Discrete weekly legal-process stage transitions; symmetric Dirichlet(0.5) over each stage's outgoing transitions and implicit stay outcome.",
        "observedThreads": len(grouped),
        "leftTruncatedThreads": left_truncated,
        "unsupportedTransitions": [],
        "sameWeekTransitionPolicy": "Reject; weekly scheduler supports at most one stage advance per week",
        "censoringAssumptionVerified": False,
        "populationCalibrated": False,
        "chains": chains,
        "stages": estimates,
        "limitations": [
            "Only one dated Fillon legal thread provides transition exposure in this window.",
            "The right-censored charged stage assumes the reviewed thread would have been observed if it advanced; source coverage is incomplete.",
            "Decision-to-appeal has no observed at-risk exposure, so its parameter is prior-only.",
            "These smoothed hazards are exploratory and should not be treated as population legal-process rates.",
        ],
    }


def build_report(*, events=None, output=None, mode="development", panel=None) -> dict[str, object]:
    events = events or EVENTS
    selected = select_occurrences(events, "fr-presidential-2017", START, END, mode=mode, panel=panel)
    campaign = [row for row in selected if row["mapping"]["generationMode"] == "campaign_dependent"]
    planned = [row for row in selected if row["mapping"]["generationMode"] == "planned_sequence"]
    planned_arrivals = [row for row in planned if row["mapping"]["eventType"] not in FOLLOW_UP]
    campaign_counts = Counter(row["mapping"]["eventType"] for row in campaign)
    planned_counts = Counter(row["mapping"]["eventType"] for row in planned_arrivals)
    campaign_alpha = float(_select_type_alpha(campaign_counts, CAMPAIGN_TYPES)["selectedConcentrationPerType"])
    planned_alpha = float(_select_type_alpha(planned_counts, PLANNED_ARRIVAL_TYPES)["selectedConcentrationPerType"])
    legal_fit = _legal_transition_fit(selected)
    report = {
        "schemaVersion": 3,
        "defaultSimulation": {
            "arrivalParameterMode": "posterior",
            "samplingUnit": "One independent Gamma rate and Dirichlet type vector per stream per full path",
            "pointConfigurationRole": "Posterior means retained for explicit point-mode comparisons",
            "legalTransitions": "Exploratory point means; appeal remains the retained 0.30 assumption",
        },
        "fitMode": mode,
        "selectedOccurrenceIds": [r["occurrenceId"] for r in selected],
        "estimand": "Observed annotation intensity; demo request rate is an uncorrected proxy, not a fitted emitted-event intensity",
        "historicallyValidated": False,
        "status": "separate_scope_posterior_mean_calibration_from_incomplete_annotations",
        "campaign": "French presidential election 2017",
        "window": {"start": START.isoformat(), "end": END.isoformat(), "weeks": WEEKS},
        "observation": {
            "acceptedSupportedOccurrences": len(selected),
            "campaignDependentAnnotations": len(campaign),
            "plannedSequenceAnnotationsIncludingFollowUps": len(planned),
            "plannedArrivalAnnotations": len(planned_arrivals),
            "legalFollowUpAnnotationsExcludedFromArrivalRate": len(planned) - len(planned_arrivals),
            "completeHistoricalTrail": False,
            "independentReviewComplete": False,
            "zeroEventWeeksVerified": False,
        },
        "rateAndTypeProfiles": {
            "campaign_dependent": {
                "rate": _posterior_rate(len(campaign)),
                "typeMix": _type_mix(campaign_counts, CAMPAIGN_TYPES, campaign_alpha),
            },
            "planned_sequence_arrivals": {
                "rate": _posterior_rate(len(planned_arrivals)),
                "typeMix": _type_mix(planned_counts, PLANNED_ARRIVAL_TYPES, planned_alpha),
                "followUpsAreNotArrivals": True,
            },
        },
        "legalTransitions": legal_fit,
        "demoConfiguration": {
            "campaignDependent": {
                "eventsPerWeek": (len(campaign) + 0.5) / WEEKS,
                "eventTypeProbabilities": _type_mix(campaign_counts, CAMPAIGN_TYPES, campaign_alpha)["posteriorMeanProbabilities"],
                "typePriorConcentrationPerType": campaign_alpha,
            },
            "plannedSequenceArrivals": {
                "eventsPerWeek": (len(planned_arrivals) + 0.5) / WEEKS,
                "eventTypeProbabilities": _type_mix(planned_counts, PLANNED_ARRIVAL_TYPES, planned_alpha)["posteriorMeanProbabilities"],
                "typePriorConcentrationPerType": planned_alpha,
            },
            "legalTransitions": {
                "openedToInvestigation": legal_fit["stages"]["opened"]["appliedProbabilities"]["investigation_opened"],
                "openedToDecision": legal_fit["stages"]["opened"]["appliedProbabilities"]["decision_issued"],
                "investigationToDecision": legal_fit["stages"]["investigation"]["appliedProbabilities"]["decision_issued"],
                "investigationToCharge": legal_fit["stages"]["investigation"]["appliedProbabilities"]["charge_issued"],
                "chargedToDecision": legal_fit["stages"]["charged"]["appliedProbabilities"]["decision_issued"],
                "decisionToAppeal": legal_fit["stages"]["decision"]["appliedProbabilities"]["appeal_filed"],
            },
        },
        "interpretation": [
            "The fitted point parameters are posterior means for the accepted annotation process, not estimates of complete historical incidence.",
            "Campaign-dependent and planned-sequence arrival rates and categorical mixes are fitted separately.",
            "Planned legal follow-ups are excluded from the exogenous-arrival rate and handled by their separate thread transition model.",
            "No independent source-frame review has established that annotation-free weeks are true zeros.",
        ],
    }
    (output or OUT).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = build_report()
    print(json.dumps({
        "status": result["status"],
        "observation": result["observation"],
        "profiles": {scope: {
            "rate": profile["rate"],
            "typeProbabilities": profile["typeMix"]["posteriorMeanProbabilities"],
        } for scope, profile in result["rateAndTypeProfiles"].items()},
        "legalTransitions": result["legalTransitions"],
    }, indent=2, ensure_ascii=False))
