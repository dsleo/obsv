"""Check historical campaign-event actor/state options against the simulator.

This is an oracle opportunity audit: dates and actors are supplied by the
retrospective trail. It tests the generator's event templates and state rules,
not whether the model would forecast the same dates or actor choices.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
import json
import math
from pathlib import Path

from scripts.trajectories.event_demo import load_configuration
from scripts.trajectories.campaign_options import campaign_options
from scripts.trajectories.historical_selection import select_occurrences
from scripts.trajectories.ontology import (
    CampaignState, CandidateStatus, apply_event, build_event,
)


ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
BENCHMARK = EVENTS / "benchmark"
OUT = BENCHMARK / "france-2017-20-week-actor-state-eligibility.json"
WINDOW_START = date(2016, 12, 4)
WINDOW_END = date(2017, 4, 22)


def _week(day: str) -> int:
    return (date.fromisoformat(day) - WINDOW_START).days // 7


def build_report(*, events=None, benchmark=None, output=None, parameters=None):
    events = events or EVENTS
    benchmark = benchmark or BENCHMARK
    weights = load_configuration(parameters)["campaignDependent"]["eventTypeProbabilities"]
    exposure = json.loads((benchmark / "france-2017-20-week-actor-exposure.json").read_text(encoding="utf-8"))
    roster = set(exposure["rosterActorIds"])
    state = CampaignState.initial(
        {actor: CandidateStatus(info["statusAtWindowStart"])
         for actor, info in exposure["statusAtWindowStart"].items()},
        exposure["initialFacts"],
    )
    rows = select_occurrences(events, "fr-presidential-2017", WINDOW_START, WINDOW_END)
    rows.sort(key=lambda row: (row["occurred"]["startDate"],
                               row["sameDayOrder"] if row["sameDayOrder"] is not None else -1,
                               row["occurrenceId"]))
    schedule = exposure["scheduledEventsForEligibilityCheck"]
    results = []
    type_support = Counter()
    state_failures = []
    for row in rows:
        day = row["occurred"]["startDate"]
        kind = row["mapping"]["eventType"]
        mode = row["mapping"]["generationMode"]
        actors = tuple(row["actorIds"])
        targets = tuple(row["targetIds"])
        if mode != "campaign_dependent":
            continue
        type_has_positive_weight = weights.get(kind, 0) > 0
        event = build_event(
            kind, actors=actors, targets=targets,
            details=row["mapping"]["details"],
            occurrence_id=row["occurrenceId"],
            generation_key="historical-option-audit:" + row["occurrenceId"],
            week_index=_week(day),
        )
        opportunities = []
        if kind in {"primary_result", "debate"} and any(
            item["date"] == day and item["eventType"] == kind
            and tuple(item["actorIds"]) == actors for item in schedule
        ):
            opportunities.append(event)
        options = campaign_options(state, _week(day), path_id="historical-option-audit",
            contest_id="fr-presidential-2017",
            primary_contest_id=row["mapping"]["details"].get("contest_id", "left-primary-2017"),
            opportunities=opportunities,
            details=lambda k, a, t, w: row["mapping"]["details"]
                if k == kind and a == actors and t == targets else None)
        type_options = [e for e in options if str(e.event_type) == kind]
        option_pairs = {(e.actors, e.targets) for e in type_options}
        option_exists = any(e.actors == actors and e.targets == targets and e.details == event.details
                            for e in type_options)
        try:
            next_state = apply_event(state, event, week_index=_week(day))
            state_ok, state_error = True, None
        except (ValueError, KeyError) as exc:
            next_state = state
            state_ok, state_error = False, str(exc)
        supported = option_exists and type_has_positive_weight and state_ok
        type_support[kind] += int(supported)
        result = {
            "occurrenceId": row["occurrenceId"],
            "date": day,
            "weekIndex": _week(day),
            "eventType": kind,
            "actors": list(actors),
            "targets": list(targets),
            "preEventActorStatuses": {actor: state.status(actor).value for actor in actors + targets},
            "availableInstanceOptionsForType": len(option_pairs),
            "uniformActorTargetChoiceProbabilityGivenTypeAndDate": (
                1 / len(option_pairs) if option_pairs else 0.0
            ),
            "exactActorTargetOptionAvailable": option_exists,
            "positiveConfiguredTypeWeight": type_has_positive_weight,
            "ontologyPreconditionsPass": state_ok,
            "eligibleAndSupported": supported,
            "failure": state_error,
        }
        results.append(result)
        if not supported:
            state_failures.append(result)
        if state_ok:
            state = next_state

    report = {
        "schemaVersion": 2,
        "selectedOccurrenceIds": [r["occurrenceId"] for r in rows],
        "status": "retrospective_actor_state_opportunity_audit_not_forecast",
        "campaign": "French presidential election 2017",
        "window": {"start": WINDOW_START.isoformat(), "end": WINDOW_END.isoformat(), "weeks": 20},
        "basis": {
            "actorStateSource": "france-2017-20-week-actor-exposure.json",
            "optionTypes": sorted(weights),
            "historicalCampaignEventsChecked": len(results),
            "eventsWithPositiveTypeSupportAndExactActorTargetOption": sum(x["eligibleAndSupported"] for x in results),
            "byType": dict(sorted(type_support.items())),
            "optionBuilder": "campaign_options.campaign_options (shared with executable demo); scenario details and primary/debate opportunities remain retrospective.",
            "scheduleLeakage": exposure["scheduledOpportunityLimit"],
            "conditionalUniformActorTargetSelection": {
                "assumption": "After conditioning on each observed date and event type, the generator chooses uniformly among the currently valid actor/target instances returned by this audit's option builder.",
                "jointProbability": math.prod(
                    result["uniformActorTargetChoiceProbabilityGivenTypeAndDate"]
                    for result in results
                ),
                "jointLog10Probability": (None if state_failures else sum(
                    math.log10(result["uniformActorTargetChoiceProbabilityGivenTypeAndDate"])
                    for result in results
                    if result["uniformActorTargetChoiceProbabilityGivenTypeAndDate"] > 0
                )),
                "scope": "Actor/target selection factor only; conditions on observed types/dates, leaks scheduled primary/debate opportunities, and is not the full event-trail likelihood.",
            },
        },
        "failures": state_failures,
        "occurrences": results,
        "interpretation": [
            "Every reported option is conditional on the reconstructed event-scoped roster and its dated candidate statuses.",
            "This asks whether the pipeline could legally offer the observed actor/type combination at that date; it does not score how likely its date or actor selection was.",
            "Debates and primary results are scheduled opportunities, not exchangeable Poisson campaign arrivals.",
            "The actor roster and annotation set are incomplete, all labels await independent review, and schedule participants are read from the retrospective trail.",
        ],
    }
    (output or OUT).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    report = build_report()
    print(json.dumps({key: report["basis"][key] for key in (
        "historicalCampaignEventsChecked", "eventsWithPositiveTypeSupportAndExactActorTargetOption", "byType",
    )}, ensure_ascii=False, indent=2))
