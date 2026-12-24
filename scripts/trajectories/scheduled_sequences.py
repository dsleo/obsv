"""Simulate scheduled legal processes and public-context arrivals.

The original default draws an exogenous full-horizon schedule before Week 0.
One-week calls with an offset also support parameters computed from preceding
event history. In either mode only the current week's events reach the campaign
state, reusing the existing thread and ontology invariants.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Callable, Mapping

from scripts.trajectories.event_priors import EventParameterScope, SampledEventParameters
from scripts.trajectories.event_threads import (
    EventThread, ThreadedCampaignState, ThreadedEvent, advance_thread, start_thread,
)
from scripts.trajectories.ontology import (
    CampaignState, EVENT_FAMILIES, PLANNED_SEQUENCE_FAMILIES,
    build_event, generated_occurrence_id, generation_key_for_slot,
)


# Follow-up legal transitions come from the stage Markov chain, not raw Poisson arrivals.
# disqualification_permitted requires an active candidate and stays an explicit legal trigger.
ALLOWED_EXOGENOUS_ARRIVALS = frozenset({
    "context",
    "context:economy",
    "context:institutional",
    "context:justice",
    "context:security",
    "context:social",
    "judicial",
    "judicial_matter_opened",
    "inquiry_opened",
})

LegalActorSelector = Callable[[CampaignState, random.Random], str]
ContextDetailsBuilder = Callable[[str, int, int, random.Random], Mapping[str, object]]


# Assumed shortest delays. A stage counts from the previous one; a judgment counts from the opening.
MIN_WEEKS = {"investigation_opened": 2, "charge_issued": 3, "decision_issued": 12, "appeal_filed": 1}


@dataclass(frozen=True, slots=True)
class LegalStageTransitions:
    """Weekly stage-advance probabilities along LEGAL_EVENT_FLOW.

    Any remaining probability mass keeps a case in its current stage; cases may
    stay unresolved through the end of the horizon.
    """

    opened_to_investigation: float = 0.0
    opened_to_decision: float = 0.0
    investigation_to_decision: float = 0.0
    decision_to_appeal: float = 0.0
    evidence: str = "assumption"
    basis: str = "Explicit demonstration/scenario assumption; not historically fitted"
    investigation_to_charge: float = 0.0
    charged_to_decision: float = 0.0
    # Campaign scenarios only: one matter per candidate, and MIN_WEEKS between stages.
    realistic_timing: bool = False

    def __post_init__(self) -> None:
        probs = (
            self.opened_to_investigation,
            self.opened_to_decision,
            self.investigation_to_decision,
            self.decision_to_appeal,
            self.investigation_to_charge,
            self.charged_to_decision,
        )
        if any(not math.isfinite(p) or not 0.0 <= p <= 1.0 for p in probs):
            raise ValueError("legal stage transition probabilities must be finite and in [0, 1]")
        if self.opened_to_investigation + self.opened_to_decision > 1.0:
            raise ValueError("opened_to_investigation + opened_to_decision cannot exceed 1")
        if self.investigation_to_charge + self.investigation_to_decision > 1.0:
            raise ValueError("investigation_to_charge + investigation_to_decision cannot exceed 1")
        if not self.evidence.strip() or not self.basis.strip():
            raise ValueError("legal transition parameters require non-empty evidence and basis")


@dataclass(frozen=True, slots=True)
class ExogenousSchedule:
    """Simulated exogenous scheduled events indexed by campaign week."""

    weeks: int
    by_week: Mapping[int, tuple[ThreadedEvent, ...]]
    opened_threads: tuple[str, ...]
    evidence: str

    def events_for_week(self, week: int) -> tuple[ThreadedEvent, ...]:
        return self.by_week.get(week, ())


def simulate_exogenous_schedule(
    initial_state: ThreadedCampaignState,
    exogenous_parameters: SampledEventParameters,
    legal_transitions: LegalStageTransitions,
    rng: random.Random,
    *,
    weeks: int,
    path_id: str,
    start_week: int = 0,
    select_legal_actor: LegalActorSelector | None = None,
    build_context_details: ContextDetailsBuilder | None = None,
) -> ExogenousSchedule:
    """Generate a schedule for ``[start_week, start_week + weeks)``.

    The default retains full-horizon, exogenous scheduling. A one-week call with
    an explicit offset also supports history-conditioned arrival parameters;
    callers carry the applied thread state into the following week's call.

    1. Advances any legal-process threads already open in ``initial_state``.
    2. For each week in the requested interval, draws Poisson arrivals from
       ``exogenous_parameters`` (public context, broad judicial, inquiries, or
       newly opened legal cases).
    3. Every newly opened legal case immediately evolves across remaining weeks
       weeks in that interval under ``legal_transitions``.
    """
    if not isinstance(weeks, int) or weeks < 1:
        raise ValueError("weeks must be a positive integer")
    if type(start_week) is not int or start_week < 0:
        raise ValueError("start_week must be a non-negative integer")
    end_week = start_week + weeks
    if not path_id or not path_id.strip():
        raise ValueError("path_id must be non-empty")
    if exogenous_parameters.scope != EventParameterScope.PLANNED_SEQUENCE:
        raise ValueError("exogenous schedule simulation requires planned_sequence scope parameters")

    declared = set(exogenous_parameters.event_type_probabilities)
    disallowed = declared - ALLOWED_EXOGENOUS_ARRIVALS
    if disallowed:
        raise ValueError(
            f"exogenous arrivals must be in {sorted(ALLOWED_EXOGENOUS_ARRIVALS)}; got {sorted(disallowed)}"
        )
    needs_actor = any(
        exogenous_parameters.event_type_probabilities.get(kind, 0.0) > 0
        for kind in ("judicial_matter_opened", "inquiry_opened")
    )
    if needs_actor and select_legal_actor is None:
        raise ValueError("select_legal_actor is required when legal arrival types have positive probability")

    by_week: dict[int, list[ThreadedEvent]] = {week: [] for week in range(start_week, end_week)}
    opened_threads: list[str] = []
    known_inquiries = {
        fact.removeprefix("inquiry_open:")
        for fact in initial_state.campaign.facts
        if fact.startswith("inquiry_open:")
    }

    def _evolve_legal_thread(thread: EventThread, start_week: int) -> None:
        current = thread
        opened = thread.last_occurrence_week
        for week in range(start_week, end_week):
            if current.stage == "appeal":
                break
            draw = rng.random()
            next_event_type: str | None = None
            next_stage: str | None = None
            if current.stage == "opened":
                if draw < legal_transitions.opened_to_investigation:
                    next_event_type, next_stage = "investigation_opened", "investigation"
                elif draw < legal_transitions.opened_to_investigation + legal_transitions.opened_to_decision:
                    next_event_type, next_stage = "decision_issued", "decision"
            elif current.stage == "investigation":
                if draw < legal_transitions.investigation_to_decision:
                    next_event_type, next_stage = "decision_issued", "decision"
                elif draw < legal_transitions.investigation_to_decision + legal_transitions.investigation_to_charge:
                    next_event_type, next_stage = "charge_issued", "charged"
            elif current.stage == "charged":
                if draw < legal_transitions.charged_to_decision:
                    next_event_type, next_stage = "decision_issued", "decision"
            elif current.stage == "decision":
                if draw < legal_transitions.decision_to_appeal:
                    next_event_type, next_stage = "appeal_filed", "appeal"
            if next_event_type is None or next_stage is None:
                continue
            since = opened if next_event_type == "decision_issued" else current.last_occurrence_week
            if legal_transitions.realistic_timing and since is not None and week - since < MIN_WEEKS[next_event_type]:
                continue
            key = generation_key_for_slot(
                path_id=path_id, week_index=week, slot=f"thread:{current.thread_id}:{next_stage}",
            )
            occ_id = generated_occurrence_id(key)
            ev = build_event(
                next_event_type,
                actors=current.participants,
                occurrence_id=occ_id,
                generation_key=key,
                week_index=week,
                details={"matter_id": current.thread_id},
            )
            wrapped = advance_thread(ev, current, stage=next_stage, available_from_week=week)
            by_week[week].append(wrapped)
            current = EventThread(
                thread_id=current.thread_id,
                family=current.family,
                stage=next_stage,
                participants=current.participants,
                occurrence_count=current.occurrence_count + 1,
                last_occurrence_id=occ_id,
                last_occurrence_week=week,
            )

    known_matters = {name for thread in initial_state.threads if thread.family == "legal_process"
                     for name in thread.participants}

    # 1. Evolve already-open threads without moving backwards in absolute week.
    for thread in initial_state.threads:
        if thread.family == "legal_process" and thread.stage in {"opened", "investigation", "charged", "decision"}:
            next_week = start_week if thread.last_occurrence_week is None else max(start_week, thread.last_occurrence_week + 1)
            if next_week < end_week:
                _evolve_legal_thread(thread, next_week)

    # 2. Sample arrivals across the requested absolute-week interval.
    all_types = set(exogenous_parameters.event_type_probabilities)
    for week in range(start_week, end_week):
        count = exogenous_parameters.sample_event_count(rng)
        for slot in range(count):
            kind = exogenous_parameters.sample_event_type(all_types, rng)
            if kind is None:
                break
            family = EVENT_FAMILIES[kind]
            assert family in PLANNED_SEQUENCE_FAMILIES
            key = generation_key_for_slot(path_id=path_id, week_index=week, slot=f"exo:{kind}:{slot}")
            occ_id = generated_occurrence_id(key)
            if kind == "judicial_matter_opened":
                actor = select_legal_actor(initial_state.campaign, rng)
                if legal_transitions.realistic_timing and actor in known_matters:
                    continue
                known_matters.add(actor)
                thread_id = f"case-{path_id}-w{week}-{slot}"
                ev = build_event(
                    kind, actors=(actor,), occurrence_id=occ_id, generation_key=key,
                    week_index=week, details={"matter_id": thread_id},
                )
                wrapped = start_thread(
                    ev, thread_id=thread_id, family="legal_process", stage="opened",
                    participants=(actor,), available_from_week=week,
                )
                by_week[week].append(wrapped)
                opened_threads.append(thread_id)
                _evolve_legal_thread(
                    EventThread(
                        thread_id=thread_id, family="legal_process", stage="opened",
                        participants=(actor,), occurrence_count=1,
                        last_occurrence_id=occ_id, last_occurrence_week=week,
                    ),
                    week + 1,
                )
            elif kind == "inquiry_opened":
                actor = select_legal_actor(initial_state.campaign, rng)
                if actor in known_inquiries:
                    continue
                known_inquiries.add(actor)
                thread_id = f"inquiry-{actor}-w{week}-{slot}"
                ev = build_event(
                    kind, actors=(actor,), occurrence_id=occ_id, generation_key=key,
                    week_index=week, details={"matter_id": thread_id},
                )
                by_week[week].append(start_thread(
                    ev, thread_id=thread_id, family="legal_process", stage="unclassified",
                    participants=(actor,), available_from_week=week,
                ))
            elif kind == "judicial":
                thread_id = f"judicial-{path_id}-w{week}-{slot}"
                ev = build_event(
                    kind, actors=(), occurrence_id=occ_id, generation_key=key,
                    week_index=week, details={"matter_id": thread_id},
                )
                by_week[week].append(start_thread(
                    ev, thread_id=thread_id, family="legal_process", stage="unclassified",
                    available_from_week=week,
                ))
            else:
                details = (
                    dict(build_context_details(kind, week, slot, rng))
                    if build_context_details is not None
                    else {
                        "context_id": f"{kind.replace(':', '-')}-{path_id}-w{week}-{slot}",
                        "summary": f"Simulated {kind} event",
                    }
                )
                ev = build_event(
                    kind, actors=(), occurrence_id=occ_id, generation_key=key,
                    week_index=week, details=details,
                )
                thread_id = ev.subject_id or f"context-{path_id}-w{week}-{slot}"
                by_week[week].append(start_thread(
                    ev, thread_id=thread_id, family="public_context", stage="reported",
                    available_from_week=week,
                ))

    return ExogenousSchedule(
        weeks=weeks,
        by_week={week: tuple(items) for week, items in by_week.items()},
        opened_threads=tuple(opened_threads),
        evidence=f"{legal_transitions.evidence}: {legal_transitions.basis}",
    )
