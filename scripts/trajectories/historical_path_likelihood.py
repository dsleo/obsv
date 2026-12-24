"""Summarize what the fitted demo parameters imply for France 2017.

This is not a blind full-path forecast. It reports count and type lower-bound
probabilities under parameters fitted to the same incomplete window, plus
separate state and legal-transition diagnostics.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import json
import math
from pathlib import Path

from scripts.trajectories.event_demo import load_configuration
from scripts.trajectories.historical_selection import select_occurrences


ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
BENCHMARK = EVENTS / "benchmark"
OUT = BENCHMARK / "historical-2017-20-week-generator-likelihood.json"
START = date(2016, 12, 4)
END = date(2017, 4, 22)
WEEKS = 20
FOLLOW_UP = {"investigation_opened", "charge_issued", "decision_issued", "appeal_filed"}


def poisson_pmf(k: int, mean: float) -> float:
    if mean == 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-mean + k * math.log(mean) - math.lgamma(k + 1))


def poisson_cdf(k: int, mean: float) -> float:
    return sum(poisson_pmf(i, mean) for i in range(k + 1))


def poisson_at_least(k: int, mean: float) -> float:
    return 1.0 if k <= 0 else max(0.0, 1.0 - poisson_cdf(k - 1, mean))


def week_index(day: str) -> int:
    return (date.fromisoformat(day) - START).days // 7


def _stream_diagnostic(name, total, counts_by_week, parameters, count_fit):
    rate = float(parameters["eventsPerWeek"])
    mix = parameters["eventTypeProbabilities"]
    mean = rate * WEEKS
    positive_cells = [(kind, count) for week in counts_by_week for kind, count in week.items() if count > 0]
    typed_bound_probability = math.prod(
        poisson_at_least(count, rate * mix.get(kind, 0.0))
        for kind, count in positive_cells
    )
    result = count_fit["streams"][name]
    return {
        "observedArrivalLowerBound": total,
        "eventsPerWeek": rate,
        "typeProbabilities": mix,
        "expectedRequestedArrivalsOver20Weeks": mean,
        "probabilityExactlyObservedArrivalCount": poisson_pmf(total, mean),
        "probabilityAtLeastObservedArrivalLowerBound": poisson_at_least(total, mean),
        "typedWeeklyLowerBoundDominationProbabilityAtFittedPoint": typed_bound_probability,
        "positiveTypeWeekCells": len(positive_cells),
        "leaveOneWeekOutCRPS": result["leaveOneWeekOut"]["meanWeeklyCountCRPS"],
        "leaveOneWeekOutCRPSSVsPreviousDemo": result["leaveOneWeekOut"]["countCRPSSkillVsPreviousDemo"],
        "leaveOneOccurrenceOutTypeLogLoss": result["posteriorTypeDistribution"]["leaveOneOccurrenceOutMeanLogLoss"],
        "leaveOneOccurrenceOutTypeBrier": result["posteriorTypeDistribution"]["leaveOneOccurrenceOutMeanMulticategoryBrier"],
        "censoredCoveragePerInformativeWeek": result["leaveOneWeekOut"]["meanProbabilityMeetingPositiveTypeCountBoundsPerInformativeWeek"],
    }


def build_report(*, events=None, benchmark=None, parameters=None, output=None) -> dict:
    events = events or EVENTS
    benchmark = benchmark or BENCHMARK
    trail = select_occurrences(events, "fr-presidential-2017", START, END)
    parameter_fit = parameters or json.loads((benchmark / "france-2017-20-week-fitted-parameters.json").read_text())
    configuration = load_configuration(parameter_fit)
    demo = {"campaignDependent": configuration["campaignDependent"],
            "exogenous": {**configuration["plannedSequenceArrivals"], "legalTransitions": configuration["legalTransitions"]}}
    count_fit = json.loads((benchmark / "france-2017-20-week-count-fit-diagnostic.json").read_text())
    actor_audit = json.loads((benchmark / "france-2017-20-week-actor-state-eligibility.json").read_text())
    counts = Counter()
    weekly = {
        "campaign_dependent": [Counter() for _ in range(WEEKS)],
        "planned_sequence_arrivals": [Counter() for _ in range(WEEKS)],
    }
    campaign_rows = []
    planned_rows = []
    followup_counts = Counter()
    for row in trail:
        kind = row["mapping"]["eventType"]
        mode = row["mapping"]["generationMode"]
        counts[(mode, kind)] += 1
        if mode == "campaign_dependent":
            campaign_rows.append(row)
            weekly["campaign_dependent"][week_index(row["occurred"]["startDate"])][kind] += 1
        elif mode == "planned_sequence" and kind in FOLLOW_UP:
            followup_counts[kind] += 1
        elif mode == "planned_sequence":
            planned_rows.append(row)
            weekly["planned_sequence_arrivals"][week_index(row["occurred"]["startDate"])][kind] += 1

    campaign = _stream_diagnostic(
        "campaign_dependent", len(campaign_rows), weekly["campaign_dependent"],
        demo["campaignDependent"], count_fit,
    )
    planned = _stream_diagnostic(
        "planned_sequence_arrivals", len(planned_rows), weekly["planned_sequence_arrivals"],
        demo["exogenous"], count_fit,
    )

    transition_fit = parameter_fit["legalTransitions"]
    transition_parameters = demo["exogenous"]["legalTransitions"]
    legal_stages = transition_fit["stages"]
    transition_path_factor = math.prod(
        (1 - sum(stage["appliedProbabilities"].values())) **
            (stage["exposureTrials"] - sum(stage["observedTransitionCounts"].values()))
        * math.prod(stage["appliedProbabilities"][kind] ** n
                    for kind, n in stage["observedTransitionCounts"].items())
        for stage in legal_stages.values()
    )

    actor_factor = actor_audit["basis"]["conditionalUniformActorTargetSelection"]
    report = {
        "schemaVersion": 3,
        "selectedOccurrenceIds": [r["occurrenceId"] for r in trail],
        "countProbabilityScope": "Unconstrained annotation-proxy request counts, not state-thinned emissions",
        "historicallyValidated": False,
        "status": "historical_annotation_calibration_diagnostics_not_blind_full_path_forecast",
        "campaign": "French presidential election 2017",
        "window": {"start": START.isoformat(), "end": END.isoformat(), "inclusiveDays": (END - START).days + 1, "weeks": WEEKS},
        "target": {
            "supportedAnnotationCount": len(trail),
            "completeHistoricalTrail": False,
            "independentReviewComplete": False,
            "unannotatedDaysAreVerifiedZeros": False,
            "campaignDependentEvents": len(campaign_rows),
            "plannedSequenceArrivals": len(planned_rows),
            "plannedLegalFollowUps": sum(followup_counts.values()),
            "plannedLegalFollowUpTypeCounts": dict(sorted(followup_counts.items())),
        },
        "fittedDemo": {
            "configurationRole": "Posterior-mean reference diagnostic; default demo uses Gamma/Dirichlet draws",
            "parameterSource": "Posterior means fitted from this same France 2017 annotation window; exploratory in-sample calibration.",
            "campaignDependent": campaign,
            "plannedSequenceArrivals": planned,
            "legalTransitionProbabilities": transition_parameters,
            "legalTransitionCalibration": {
                "observedThreads": transition_fit["observedThreads"],
                "chains": transition_fit["chains"],
                "stageParameters": legal_stages,
                "conditionalProbabilityOfObservedLegalStagePathsUnderFittedHazards": transition_path_factor,
                "warning": "In-sample path factor from one thread; follow-up timing is treated as weekly, censoring assumes observed coverage, and the decision-to-appeal parameter is retained from the demo prior.",
            },
            "actorState": {
                "eventsWithValidTypeAndExactActorTargetOption": actor_audit["basis"]["eventsWithPositiveTypeSupportAndExactActorTargetOption"],
                "campaignEventsChecked": actor_audit["basis"]["historicalCampaignEventsChecked"],
                "conditionalUniformActorTargetFactor": actor_factor,
                "warning": "Conditions on observed types/dates and uses an incomplete retrospective actor registry; debate and primary schedules are taken from the target trail.",
            },
            "exactCompleteHistoricalPathProbability": None,
            "notComputedBecause": [
                "The trail is incomplete and annotation-free days are not verified zero-event periods.",
                "The actor registry is incomplete and the uniform actor-choice factor is not calibrated.",
                "Primary/debate opportunities and actor states are reconstructed retrospectively, not supplied as an as-of forecast input.",
                "Only one legal thread informs transition hazards, and details/order/time-of-day are not fully scored.",
            ],
        },
        "scopeAssessment": [
            "Campaign-dependent and planned-sequence arrivals are modeled as separate Poisson processes with separate categorical type mixes.",
            "Planned legal follow-ups are excluded from the planned-arrival Poisson process and use a separate stage transition model.",
            "A blind simulation from information available at the start of the window was not run; the current replay/calibration uses retrospective observations.",
        ],
    }
    (output or OUT).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    report = build_report()
    print(json.dumps({
        "status": report["status"],
        "target": report["target"],
        "campaignDependent": {
            key: report["fittedDemo"]["campaignDependent"][key]
            for key in ("expectedRequestedArrivalsOver20Weeks", "probabilityAtLeastObservedArrivalLowerBound", "typedWeeklyLowerBoundDominationProbabilityAtFittedPoint", "leaveOneWeekOutCRPS", "leaveOneWeekOutCRPSSVsPreviousDemo")
        },
        "plannedSequenceArrivals": {
            key: report["fittedDemo"]["plannedSequenceArrivals"][key]
            for key in ("expectedRequestedArrivalsOver20Weeks", "probabilityAtLeastObservedArrivalLowerBound", "typedWeeklyLowerBoundDominationProbabilityAtFittedPoint", "leaveOneWeekOutCRPS", "leaveOneWeekOutCRPSSVsPreviousDemo")
        },
        "legalTransitionPathFactor": report["fittedDemo"]["legalTransitionCalibration"]["conditionalProbabilityOfObservedLegalStagePathsUnderFittedHazards"],
    }, ensure_ascii=False, indent=2))
