"""Small sequential Monte Carlo runner for the current offline pilot inputs.

Each path receives one event-rate/type parameter draw. It draws a weekly event
count once, then samples event categories and paired candidate vectors one at a
time. Two transparent opinion-memory endpoints are replayed on the same sampled
event sequence: fully permanent effects and effects that expire before the next
week. These are sensitivity cases, not calibrated presets.
"""
from __future__ import annotations

import random
from dataclasses import asdict
from typing import Any, Mapping, Sequence

from scripts.trajectories.event_priors import SampledEventParameters
from scripts.trajectories.transition import (
    EventImpact,
    OpinionParameters,
    OpinionState,
    OpinionDiagnostics,
    ShareBounds,
    TransferMatrix,
    advance_week,
)


def simulate_one_path(
    *,
    initial_shares: Mapping[str, float],
    sampled_events: SampledEventParameters,
    impact_vectors: Mapping[str, Sequence[Mapping[str, float]]],
    weeks: int,
    seed: int,
    transfer_matrix: TransferMatrix | None = None,
) -> dict[str, Any]:
    """Simulate one path with one fixed count/type draw and paired impact draws."""
    if weeks < 1:
        raise ValueError("weeks must be at least one")
    if not impact_vectors:
        raise ValueError("at least one event category with impact vectors is required")
    if set(sampled_events.event_type_probabilities) != set(impact_vectors):
        raise ValueError("event type mix and impact-vector categories must match exactly")
    choices = set(initial_shares)
    for category, vectors in impact_vectors.items():
        if not vectors:
            raise ValueError(f"category {category!r} has no impact vectors")
        if any(set(vector) != choices for vector in vectors):
            raise ValueError(f"impact candidate universe differs for {category!r}")
    if transfer_matrix is None:
        transfer_matrix = _uniform_transfer_matrix(tuple(initial_shares))
    bounds = ShareBounds(
        floors={choice: 0.0 for choice in choices},
        ceilings={choice: 1.0 for choice in choices},
    )
    permanent = OpinionState.from_shares(initial_shares)
    week_only = OpinionState.from_shares(initial_shares)
    permanent_series: list[dict[str, float]] = []
    week_only_series: list[dict[str, float]] = []
    no_effect_series: list[dict[str, float]] = []
    permanent_diagnostics = OpinionDiagnostics()
    week_only_diagnostics = OpinionDiagnostics()
    counts_by_week: list[int] = []
    counts_by_category: dict[str, int] = {category: 0 for category in impact_vectors}
    rng = random.Random(seed)
    valid_categories = set(impact_vectors)

    for _week in range(weeks):
        # The week-only case keeps an impact through its event week, then clears it.
        week_only = OpinionState(
            week_only.choices,
            week_only.base,
            (0.0,) * len(week_only.choices),
            week_only.active,
        )
        requested = sampled_events.sample_event_count(rng)
        week_impacts: list[Mapping[str, float]] = []
        for _slot in range(requested):
            category = sampled_events.sample_event_type(valid_categories, rng)
            if category is None:
                break
            vector = rng.choice(impact_vectors[category])
            week_impacts.append(vector)
            counts_by_category[category] += 1
        counts_by_week.append(len(week_impacts))
        permanent_events = tuple(EventImpact(vector, persistence=1.0) for vector in week_impacts)
        week_only_events = tuple(EventImpact(vector, persistence=0.0) for vector in week_impacts)
        params = OpinionParameters(scale=1.0, decay_rate=0.0)
        permanent = advance_week(permanent, permanent_events, params, bounds, transfer_matrix,
                                 diagnostics=permanent_diagnostics)
        week_only = advance_week(week_only, week_only_events, params, bounds, transfer_matrix,
                                 diagnostics=week_only_diagnostics)
        permanent_series.append(dict(permanent.registered_shares(bounds, transfer_matrix)))
        week_only_series.append(dict(week_only.registered_shares(bounds, transfer_matrix)))
        no_effect_series.append(dict(initial_shares))

    return {
        "weeks": weeks,
        "eventCount": sum(counts_by_week),
        "eventsByWeek": counts_by_week,
        "eventsByCategory": counts_by_category,
        "permanent": permanent_series,
        "week_only": week_only_series,
        "no_effect": no_effect_series,
        "boundCorrections": {"permanent": asdict(permanent_diagnostics),
                             "week_only": asdict(week_only_diagnostics)},
    }


def _uniform_transfer_matrix(choices: Sequence[str]) -> dict[str, dict[str, float]]:
    if len(choices) < 2 or len(set(choices)) != len(choices):
        raise ValueError("at least two unique choices are required for uniform transfers")
    matrix: dict[str, dict[str, float]] = {}
    probability = 1 / (len(choices) - 1)
    for source in choices:
        matrix[source] = {target: probability for target in choices if target != source}
    return matrix
