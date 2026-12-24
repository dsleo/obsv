"""Weekly sequential event draws that re-check campaign validity after each event."""
from __future__ import annotations

from dataclasses import dataclass, replace
import random
from typing import Callable, Sequence

from scripts.trajectories.event_priors import EventParameterScope, SampledEventParameters
from scripts.trajectories.ontology import (
    CampaignState, EventTemplate, InvalidEvent, PROCESS_EVENT_TYPES, apply_event, same_event_identity,
)


@dataclass(frozen=True, slots=True)
class WeeklyEvents:
    requested_count: int
    events: tuple[EventTemplate, ...]
    state: CampaignState
    unavailable_type_count: int = 0
    exhausted_slots: int = 0
    duplicate_options_suppressed: int = 0

    def diagnostics(self) -> dict[str, int]:
        return {"requested": self.requested_count, "emitted": len(self.events),
                "unavailableType": self.unavailable_type_count, "exhaustedSlots": self.exhausted_slots,
                "duplicateOptionsSuppressed": self.duplicate_options_suppressed}


EventOptions = Callable[[CampaignState, int], Sequence[EventTemplate]]
EventSelector = Callable[[CampaignState, str, Sequence[EventTemplate], random.Random], EventTemplate]
AppliedEventHook = Callable[[CampaignState, EventTemplate, CampaignState], None]


def simulate_campaign_week(
    state: CampaignState,
    campaign_parameters: SampledEventParameters,
    valid_events: EventOptions,
    select_instance: EventSelector,
    rng: random.Random,
    *,
    week_index: int,
    on_applied_event: AppliedEventHook | None = None,
) -> WeeklyEvents:
    """Draw one week's count, then draw/apply events one by one.

    ``valid_events`` must return valid, identified instances for the supplied state
    and week. It is called again after every transition. ``select_instance`` owns
    the within-type actor/context distribution; no uniform-candidate assumption is
    hidden here. Types are drawn from the full mix and an unavailable type leaves
    its slot unused (Poisson thinning), so unavailable types never inflate
    remaining event rates. If no valid event remains, unused slots are skipped;
    the requested count is never redrawn. Generated instances require stable
    occurrence IDs and idempotency keys. Previously accepted IDs/keys are filtered
    before selection, so a callback that reoffers an occurrence cannot apply it
    twice. Distinct recurring events need distinct stable keys.
    """
    if campaign_parameters.scope != EventParameterScope.CAMPAIGN_DEPENDENT:
        raise ValueError("weekly event generation requires campaign-dependent parameters")
    disallowed = set(campaign_parameters.event_type_probabilities) & PROCESS_EVENT_TYPES
    if disallowed:
        raise ValueError(
            f"legal-process stage transitions must enter via planned sequences, not weekly sampling: {sorted(disallowed)}"
        )
    if not isinstance(week_index, int) or week_index < 0:
        raise ValueError("week_index must be a non-negative integer")
    requested = campaign_parameters.sample_event_count(rng)
    current = state
    applied: list[EventTemplate] = []
    unavailable = exhausted = duplicates = 0
    for slot in range(requested):
        options = list(valid_events(current, week_index))
        for event in options:
            if not event.occurrence_id or not event.generation_key:
                raise ValueError("sampled events require occurrence_id and generation_key")
        options = [replace(event, week_index=week_index) if event.week_index is None else event for event in options]
        offered = len(options)
        options = _deduplicate_event_options(options, week_index)
        options = [
            event for event in options
            if event.occurrence_id not in current.occurrence_ids
            and event.generation_key not in current.generation_keys
            and _same_event_option_is_new(current, event, week_index)
        ]
        duplicates += offered - len(options)
        if not options:
            exhausted = requested - slot
            break
        by_type: dict[str, list[EventTemplate]] = {}
        for event in options:
            kind = str(event.event_type)
            by_type.setdefault(kind, []).append(event)
        kind = campaign_parameters.sample_event_type(set(campaign_parameters.event_type_probabilities), rng)
        if kind is None:
            exhausted = requested - slot
            break
        if kind not in by_type:
            unavailable += 1
            continue
        instances = by_type[kind]
        event = select_instance(current, kind, instances, rng)
        if event not in instances:
            raise ValueError("select_instance returned an event outside the valid options")
        before_event = current
        current = apply_event(current, event, week_index=week_index)
        if on_applied_event is not None:
            on_applied_event(before_event, event, current)
        applied.append(event)
    return WeeklyEvents(requested, tuple(applied), current, unavailable, exhausted, duplicates)


def _same_event_option_is_new(state: CampaignState, event: EventTemplate, week_index: int) -> bool:
    match_key, fingerprint = same_event_identity(event, week_index)
    if match_key is None or match_key not in state.same_event_keys:
        return True
    if fingerprint in state.same_event_fingerprints:
        return False
    raise InvalidEvent(f"Conflicting structured event for the same fixture: {event.subject_id}")


def _deduplicate_event_options(events: Sequence[EventTemplate], week_index: int) -> list[EventTemplate]:
    seen: dict[str, tuple[str, EventTemplate]] = {}
    unique: list[EventTemplate] = []
    for event in events:
        match_key, fingerprint = same_event_identity(event, week_index)
        if match_key is not None and match_key in seen:
            prior_fingerprint, _prior = seen[match_key]
            if fingerprint != prior_fingerprint:
                raise InvalidEvent(
                    f"Conflicting structured event options for the same fixture: {event.subject_id}"
                )
            continue
        if match_key is not None:
            seen[match_key] = (fingerprint, event)
        unique.append(event)
    return unique

