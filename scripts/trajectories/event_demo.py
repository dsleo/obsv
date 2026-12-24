"""A fictional, reproducible weekly event-generation example."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from scripts.trajectories.campaign_options import campaign_options
from scripts.trajectories.event_priors import EventParameterScope, EventRateModel, SampledEventParameters
from scripts.trajectories.event_threads import ThreadedCampaignState
from scripts.trajectories.ontology import (
    CampaignState, CandidateStatus, build_event, generated_occurrence_id,
    generation_key_for_slot,
)
from scripts.trajectories.path_simulation import simulate_week_with_planned_events
from scripts.trajectories.scheduled_sequences import (
    LegalStageTransitions, simulate_exogenous_schedule,
)


PATH_ID = "weekly-review-demo"
WEEKS = 4
PARAMETER_PROFILE_PATH = (
    Path(__file__).resolve().parents[2]
    / "data/trajectories/historical/events/benchmark/france-2017-20-week-fitted-parameters.json"
)


def load_profile(profile=None, *, path=None):
    """Resolve at call time so imports never depend on generated artifacts."""
    if profile is None:
        profile = json.loads((path or PARAMETER_PROFILE_PATH).read_text(encoding="utf-8"))
    return profile


def load_configuration(profile=None, *, path=None):
    profile = load_profile(profile, path=path)
    return profile.get("demoConfiguration", profile)


def _event(
    event_type: str, week: int, slot: str, actors: tuple[str, ...],
    targets: tuple[str, ...] = (), **details,
):
    key = generation_key_for_slot(path_id=PATH_ID, week_index=week, slot=slot)
    return build_event(
        event_type,
        actors=actors,
        targets=targets,
        details=details,
        occurrence_id=generated_occurrence_id(key),
        generation_key=key,
        week_index=week,
    )


def _valid_events(state: CampaignState, week: int):
    active = tuple(a for a in sorted(state.candidates) if state.status(a) == CandidateStatus.ACTIVE)
    opportunities = []
    if active:
        opportunities = [
            _event("debate", week, "debate", active, debate_id=f"debate-week-{week}",
                   format="multi-candidate debate"),
            _event("primary_result", week, "primary-result", (active[0],),
                   contest_id="demo-primary", outcome_id=f"result-week-{week}", round_id=str(week)),
        ]
    return campaign_options(state, week, path_id=PATH_ID, contest_id="demo-presidential-contest",
                            primary_contest_id="demo-primary", opportunities=opportunities)


def run_demo(profile=None, *, seed=7, weeks=WEEKS, parameter_mode="posterior", initial_candidates=None):
    if parameter_mode not in {"posterior", "point"}:
        raise ValueError("parameter_mode must be posterior or point")
    profile = load_profile(profile)
    configuration = load_configuration(profile)
    campaign_parameters_config = configuration["campaignDependent"]
    planned_parameters_config = configuration["plannedSequenceArrivals"]
    legal_parameters = configuration["legalTransitions"]
    horizon = weeks
    rng = random.Random(seed)
    state = ThreadedCampaignState(CampaignState.initial(initial_candidates or {
        "ada": "active", "benoit": "active", "chloe": "standby",
    }))
    # Draw once for each arrival stream, before generating any week, and keep
    # those parameters for the whole path. Scenario actors/details are fictional.
    if parameter_mode == "posterior":
        campaign_parameters = EventRateModel.from_fitted_profile(
            profile, EventParameterScope.CAMPAIGN_DEPENDENT).sample_parameters(rng)
        exogenous_parameters = EventRateModel.from_fitted_profile(
            profile, EventParameterScope.PLANNED_SEQUENCE).sample_parameters(rng)
    else:
        campaign_parameters = SampledEventParameters(
            campaign_parameters_config["eventsPerWeek"], campaign_parameters_config["eventTypeProbabilities"],
            EventParameterScope.CAMPAIGN_DEPENDENT)
        exogenous_parameters = SampledEventParameters(
            planned_parameters_config["eventsPerWeek"], planned_parameters_config["eventTypeProbabilities"],
            EventParameterScope.PLANNED_SEQUENCE)
    legal_transitions = LegalStageTransitions(
        opened_to_investigation=legal_parameters["openedToInvestigation"],
        opened_to_decision=legal_parameters["openedToDecision"],
        investigation_to_decision=legal_parameters["investigationToDecision"],
        decision_to_appeal=legal_parameters["decisionToAppeal"],
        investigation_to_charge=legal_parameters["investigationToCharge"],
        charged_to_decision=legal_parameters["chargedToDecision"],
        evidence="historical_annotation_fit",
        basis="Jeffreys-smoothed rates from the France 2017 20-week annotation fit; decision-to-appeal remains the prior demo assumption because no such transition is observed",
    )
    schedule = simulate_exogenous_schedule(
        state,
        exogenous_parameters,
        legal_transitions,
        rng,
        weeks=horizon,
        path_id=PATH_ID,
        select_legal_actor=lambda campaign, chooser: chooser.choice(sorted(campaign.candidates)),
    )
    weeks = []
    for week in range(horizon):
        due = schedule.events_for_week(week)
        result = simulate_week_with_planned_events(
            state,
            due,
            (week,) * len(due),
            campaign_parameters,
            _valid_events,
            lambda _state, _kind, choices, chooser: chooser.choice(list(choices)),
            rng,
            week_index=week,
        )
        state = result.state
        weeks.append({
            "week": week,
            "requestedCampaignEvents": result.sampled.requested_count,
            "campaignSampling": result.sampled.diagnostics(),
            "planned": [_event_record(item.event, "planned_sequence", order)
                        for order, item in enumerate(due)],
            "sampled": [_event_record(event, "campaign_dependent", len(due) + order)
                        for order, event in enumerate(result.sampled.events)],
            "activeCandidates": sorted(
                candidate for candidate in state.campaign.candidates
                if state.campaign.status(candidate) == CandidateStatus.ACTIVE
            ),
        })
    return {
        "status": "annotation_proxy_request_parameters_fictional_demo_not_historical_forecast",
        "estimand": "Annotation-derived rate/type posteriors used as provisional request parameters; emitted intensities are not calibrated.",
        "parameterMode": parameter_mode,
        "parameterUncertainty": {
            "arrivalRatesAndTypeMixes": "Gamma and Dirichlet draws held fixed per full path" if parameter_mode == "posterior" else "Fixed configured point values",
            "drawsPerStreamPerPath": 1 if parameter_mode == "posterior" else 0,
            "legalTransitions": "Exploratory point means; appeal remains the retained 0.30 assumption",
        },
        "seed": seed,
        "pathId": PATH_ID,
        "weeks": horizon,
        "parameters": {
            "exogenous": {
                "eventsPerWeek": exogenous_parameters.events_per_week,
                "eventTypeProbabilities": dict(exogenous_parameters.event_type_probabilities),
                "scope": exogenous_parameters.scope.value,
                "legalTransitions": {
                    "openedToInvestigation": legal_transitions.opened_to_investigation,
                    "openedToDecision": legal_transitions.opened_to_decision,
                    "investigationToDecision": legal_transitions.investigation_to_decision,
                    "investigationToCharge": legal_transitions.investigation_to_charge,
                    "chargedToDecision": legal_transitions.charged_to_decision,
                    "decisionToAppeal": legal_transitions.decision_to_appeal,
                },
                "evidence": schedule.evidence,
            },
            "campaignDependent": {
                "eventsPerWeek": campaign_parameters.events_per_week,
                "eventTypeProbabilities": dict(campaign_parameters.event_type_probabilities),
                "configuredEventTypes": sorted(campaign_parameters.event_type_probabilities),
                "scope": campaign_parameters.scope.value,
                "evidence": f"France 2017 annotation {parameter_mode} parameters; incomplete lower-bound annotations",
            },
        },
        "weeksTrace": weeks,
        "finalCandidateStatuses": {
            candidate: state.campaign.status(candidate).value
            for candidate in sorted(state.campaign.candidates)
        },
        "finalThreads": {
            thread.thread_id: thread.stage for thread in state.threads
        },
    }


def _event_record(event, origin: str, order: int):
    return {
        "week": event.week_index,
        "order": order,
        "type": str(event.event_type),
        "actors": event.actors,
        "targets": event.targets,
        "origin": origin,
        "occurrenceId": event.occurrence_id,
        "generationKey": event.generation_key,
        "subjectId": event.subject_id,
        "details": dict(event.details),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print the full weekly trace")
    parser.add_argument("--parameter-mode", choices=("posterior", "point"), default="posterior",
                        help="Sample rate/type posteriors once per path (default), or use point estimates")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--weeks", type=int, default=WEEKS)
    args = parser.parse_args()
    result = run_demo(seed=args.seed, weeks=args.weeks, parameter_mode=args.parameter_mode)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    print(f"FICTIONAL WEEKLY EVENT DEMO — {args.parameter_mode} arrival parameters; not a historical forecast\n")
    print("Week | scheduled exogenous              | requested | sampled campaign events | active")
    for week in result["weeksTrace"]:
        planned = ", ".join(item["type"] for item in week["planned"]) or "none"
        kinds = ", ".join(f"{item['type']}({','.join(item['actors'])})" for item in week["sampled"]) or "none"
        active = ", ".join(week["activeCandidates"])
        print(f"{week['week']:>4} | {planned:<32} | {week['requestedCampaignEvents']:>9} | {kinds} | {active}")
    print("\nUse --json for event identities, details and assumptions.")


if __name__ == "__main__":
    main()
