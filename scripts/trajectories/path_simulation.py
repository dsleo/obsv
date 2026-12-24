"""Compose fixed planned sequences with weekly campaign-dependent event draws."""
from __future__ import annotations

from dataclasses import dataclass, replace
import random
from typing import Sequence

from scripts.trajectories.event_priors import SampledEventParameters
from scripts.trajectories.event_threads import (
    AppliedThreadedSequence, ThreadedCampaignState, ThreadedEvent, apply_threaded_sequence,
)
from scripts.trajectories.ontology import CampaignState, EventTemplate, PLANNED_SEQUENCE_FAMILIES
from scripts.trajectories.sequential_events import (
    EventOptions, EventSelector, WeeklyEvents, simulate_campaign_week,
)


@dataclass(frozen=True, slots=True)
class PathWeek:
    """One week after its fixed plan and state-dependent draws have been applied."""

    planned: AppliedThreadedSequence
    sampled: WeeklyEvents
    state: ThreadedCampaignState


def simulate_week_with_planned_events(
    state: ThreadedCampaignState,
    planned_events: Sequence[ThreadedEvent],
    planned_week_indices: Sequence[int],
    campaign_parameters: SampledEventParameters,
    valid_events: EventOptions,
    select_instance: EventSelector,
    rng: random.Random,
    *,
    week_index: int,
) -> PathWeek:
    """Apply this week's fixed sequence before sampling campaign-dependent events.

    ``planned_events`` contains only independent occurrences scheduled for this
    week. The whole due set is checked and applied first. The weekly sampler then
    receives the resulting campaign state and refreshes valid options after each
    sampled event. A failed plan or event raises without mutating the input state.
    """
    if not isinstance(week_index, int) or week_index < 0:
        raise ValueError("week_index must be a non-negative integer")
    if len(planned_events) != len(planned_week_indices):
        raise ValueError("each planned occurrence requires one week_index")
    if any(week != week_index for week in planned_week_indices):
        raise ValueError("planned_week_indices must contain only this week's events")
    for item in planned_events:
        if item.family not in PLANNED_SEQUENCE_FAMILIES:
            allowed = ", ".join(sorted(PLANNED_SEQUENCE_FAMILIES))
            raise ValueError(
                f"planned_events only allows exogenous families ({allowed}); "
                f"{item.event.event_type} ({item.family}) must be sequentially sampled"
            )

    planned = apply_threaded_sequence(state, planned_events, planned_week_indices)
    sampled = simulate_campaign_week(
        planned.state.campaign,
        campaign_parameters,
        valid_events,
        select_instance,
        rng,
        week_index=week_index,
    )
    final_state = replace(planned.state, campaign=sampled.state)
    return PathWeek(planned=planned, sampled=sampled, state=final_state)
