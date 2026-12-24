"""Shared state-valid campaign options; opportunities/details belong to the scenario."""
from __future__ import annotations

from typing import Callable, Mapping, Sequence

from scripts.trajectories.ontology import (
    CampaignState, CandidateStatus, EventTemplate, build_event,
    generated_occurrence_id, generation_key_for_slot, same_event_identity, apply_event, InvalidEvent,
)

Details = Callable[[str, tuple[str, ...], tuple[str, ...], int], Mapping[str, object] | None]


def campaign_options(
    state: CampaignState, week: int, *, path_id: str,
    contest_id: str, primary_contest_id: str,
    opportunities: Sequence[EventTemplate] = (), details: Details | None = None,
    solo_interviews: bool = False,
) -> list[EventTemplate]:
    """Offer directed actions and supplied fixtures, filtering rules and identity.

    This function does not infer a historical opportunity schedule. Callers must
    explicitly supply debate/primary fixtures and disclose retrospective inputs.
    """
    candidates = sorted(state.candidates)
    active = [a for a in candidates if state.status(a) == CandidateStatus.ACTIVE]
    standby = [a for a in candidates if state.status(a) == CandidateStatus.STANDBY]
    options = list(opportunities)

    def offer(kind, actors, targets=(), **default):
        supplied = details(kind, actors, targets, week) if details else None
        data = dict(default if supplied is None else supplied)
        slot = f"{kind}:{':'.join(actors)}:{':'.join(targets)}"
        key = generation_key_for_slot(path_id=path_id, week_index=week, slot=slot)
        event = build_event(kind, actors=actors, targets=targets, details=data,
            occurrence_id=generated_occurrence_id(key), generation_key=key, week_index=week)
        options.append(event)
        return event

    for actor in active:
        offer("campaign_visit", (actor,), visit_id=f"visit-{actor}-week-{week}", location_id="lyon")
        offer("proposal", (actor,), proposal_id=f"proposal-{actor}-week-{week}",
              policy_area_id=f"education:{actor}", summary="School renovation programme")
        offer("withdrawal", (actor,))
        offer("statement", (actor,), claim_id=f"claim-{actor}-week-{week}",
              statement_kind="policy_position", policy_area_id="education")
        if solo_interviews:
            offer("campaign_interview", (actor,), interview_id=f"campaign-interview-{actor}-week-{week}",
                  program_id="campaign-broadcast", medium="television")
    if active and not solo_interviews:
        if not any(str(event.event_type) == "campaign_interview" for event in options):
            interview = offer("campaign_interview", tuple(active),
                interview_id=f"campaign-interviews-week-{week}",
                program_id="campaign-broadcast", medium="television")
            fixture_key, _ = same_event_identity(interview, week)
            if fixture_key in state.same_event_keys:
                options.remove(interview)
    for actor in standby:
        if f"declined_candidacy:{actor}:{contest_id}" not in state.facts:
            offer("candidacy", (actor,), contest_id=contest_id)
            offer("non_candidacy", (actor,), contest_id=contest_id)
    for actor in candidates:
        offer("primary_candidacy", (actor,), contest_id=primary_contest_id)
        for target in active:
            if actor == target:
                continue
            offer("endorsement", (actor,), (target,))
            offer("agreement_ratified", (actor,), (target,),
                  agreement_id=f"agreement-{actor}-{target}", contest_id=contest_id)
            if actor in active:
                offer("withdrawal_with_endorsement", (actor,), (target,))

    valid = []
    for event in options:
        if event.week_index != week:
            raise ValueError("Opportunity must belong to the requested week")
        if set(event.actors + event.targets) - state.candidates:
            continue
        if event.requires - state.facts or event.forbids & state.facts:
            continue
        if str(event.event_type) in {"primary_result", "debate"}:
            try:
                apply_event(state, event, week_index=week)
            except InvalidEvent:
                continue
        if event.occurrence_id in state.occurrence_ids or event.generation_key in state.generation_keys:
            continue
        key, fingerprint = same_event_identity(event, week)
        if key in state.same_event_keys:
            if fingerprint not in state.same_event_fingerprints:
                raise ValueError(f"Conflicting opportunity identity: {key}")
            continue
        valid.append(event)
    return valid
