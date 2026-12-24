"""Scope-aware event-rate estimation for trajectory sampling.

This pilot estimates occurrence rates only. It does not infer event impacts,
causality, or publisher exposure. Input event records must be deduplicated and
campaign_weeks must describe their observation window. Fitted rate and type-mix
parameters carry a scope; a mixed-feed estimate cannot drive campaign-dependent
event generation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import math
import random
from typing import Mapping, Sequence


# Knuth's algorithm is reliable and inexpensive at the observed rate (~22).
# Fail explicitly outside this prototype's range rather than silently underflow.
MAX_EVENTS_PER_WEEK = 100.0


class EventGenerationMode(StrEnum):
    """How an occurrence enters a simulated path or historical record."""

    CAMPAIGN_DEPENDENT = "campaign_dependent"
    PLANNED_SEQUENCE = "planned_sequence"
    UNCLASSIFIED = "unclassified"


class EventParameterScope(StrEnum):
    """Population represented by a fitted rate and event-type mix."""

    CAMPAIGN_DEPENDENT = "campaign_dependent"
    PLANNED_SEQUENCE = "planned_sequence"
    MIXED_FEED = "mixed_feed"


@dataclass(frozen=True, slots=True)
class EventOccurrence:
    """One deduplicated occurrence with its path-generation mode if known."""

    occurrence_id: str
    phase: str
    event_type: str
    generation_mode: EventGenerationMode = EventGenerationMode.UNCLASSIFIED

    def __post_init__(self) -> None:
        if not self.occurrence_id or not self.phase or not self.event_type:
            raise ValueError("occurrence_id, phase, and event_type must be non-empty")
        object.__setattr__(self, "generation_mode", EventGenerationMode(self.generation_mode))


@dataclass(frozen=True, slots=True)
class EventRateModel:
    """Occurrence counts and conjugate posterior for a declared event scope."""

    campaign_weeks: float
    total_occurrences: int
    event_type_counts: Mapping[str, int]
    event_types: tuple[str, ...]
    scope: EventParameterScope = EventParameterScope.MIXED_FEED
    type_prior_concentration: float = 0.5

    @property
    def rate_posterior(self) -> dict[str, float]:
        return {"shape": self.total_occurrences + 0.5, "rate": self.campaign_weeks,
                "scale": 1 / self.campaign_weeks}

    @property
    def type_posterior_concentrations(self) -> dict[str, float]:
        return {kind: self.event_type_counts.get(kind, 0) + self.type_prior_concentration
                for kind in self.event_types}

    @property
    def events_per_week(self) -> float:
        return self.total_occurrences / self.campaign_weeks

    @property
    def event_type_probabilities(self) -> Mapping[str, float]:
        if not self.total_occurrences:
            return {kind: 0.0 for kind in self.event_types}
        return {kind: self.event_type_counts.get(kind, 0) / self.total_occurrences
                for kind in self.event_types}

    def __post_init__(self) -> None:
        object.__setattr__(self, "scope", EventParameterScope(self.scope))
        if not math.isfinite(self.type_prior_concentration) or self.type_prior_concentration <= 0:
            raise ValueError("type_prior_concentration must be positive and finite")
        if self.campaign_weeks <= 0 or not math.isfinite(self.campaign_weeks):
            raise ValueError("campaign_weeks must be positive and finite")
        if self.total_occurrences < 0:
            raise ValueError("total_occurrences cannot be negative")
        if not self.event_types or len(set(self.event_types)) != len(self.event_types):
            raise ValueError("event_types must be non-empty and unique")
        if any(not kind for kind in self.event_types):
            raise ValueError("event type names must be non-empty")
        if set(self.event_type_counts) - set(self.event_types):
            raise ValueError("event_type_counts contains an undeclared event type")
        if any(not isinstance(count, int) or count < 0 for count in self.event_type_counts.values()):
            raise ValueError("event type counts must be non-negative integers")
        if sum(self.event_type_counts.values()) != self.total_occurrences:
            raise ValueError("event type counts must sum to total_occurrences")

    def sample_parameters(self, rng: random.Random) -> SampledEventParameters:
        """Draw one rate and type mix to hold fixed for a simulated trajectory.

        Uses a Jeffreys Gamma-Poisson rate prior (shape 1/2) and the configured
        symmetric Dirichlet concentration per type. This represents sampling
        uncertainty only; it cannot correct incomplete or inconsistently coded
        historical logs.
        """
        posterior = self.rate_posterior
        rate = rng.gammavariate(posterior["shape"], posterior["scale"])
        gamma_weights = {
            kind: rng.gammavariate(alpha, 1.0)
            for kind, alpha in self.type_posterior_concentrations.items()
        }
        total = sum(gamma_weights.values())
        probabilities = {kind: value / total for kind, value in gamma_weights.items()}
        return SampledEventParameters(rate, probabilities, self.scope)

    def to_dict(self) -> dict[str, object]:
        return {
            "schemaVersion": 4,
            "scope": self.scope.value,
            "campaignWeeks": self.campaign_weeks,
            "totalOccurrences": self.total_occurrences,
            "eventTypeCounts": dict(self.event_type_counts),
            "eventTypes": list(self.event_types),
            "typePriorConcentrationPerType": self.type_prior_concentration,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> EventRateModel:
        version = data.get("schemaVersion")
        if version not in {3, 4}:
            raise ValueError("unsupported event-rate schemaVersion")
        return cls(
            campaign_weeks=float(data["campaignWeeks"]),
            total_occurrences=int(data["totalOccurrences"]),
            event_type_counts={str(k): int(v) for k, v in _mapping(data, "eventTypeCounts").items()},
            event_types=tuple(str(v) for v in data["eventTypes"]),
            scope=EventParameterScope(data.get("scope", EventParameterScope.MIXED_FEED.value)),
            type_prior_concentration=float(data.get("typePriorConcentrationPerType", 0.5)),
        )

    @classmethod
    def from_fitted_profile(cls, profile: Mapping[str, object], scope: EventParameterScope | str) -> EventRateModel:
        """Recover the fitted posterior, never substitute a mean-only configuration."""
        if "rateAndTypeProfiles" not in profile:
            raise ValueError("Posterior sampling requires the full fitted profile; use explicit point mode for a mean-only configuration")
        scope = EventParameterScope(scope)
        keys = {EventParameterScope.CAMPAIGN_DEPENDENT: "campaign_dependent",
                EventParameterScope.PLANNED_SEQUENCE: "planned_sequence_arrivals"}
        if scope not in keys:
            raise ValueError("A fitted profile must declare a campaign or planned arrival stream")
        try:
            stream = _mapping(_mapping(profile, "rateAndTypeProfiles"), keys[scope])
            rate = _mapping(stream, "rate")
            mix = _mapping(stream, "typeMix")
            counts = dict(_mapping(mix, "observedAnnotationCounts"))
            return cls(campaign_weeks=float(rate["windowWeeks"]),
                total_occurrences=rate["observedAnnotationCount"], event_type_counts=counts,
                event_types=tuple(counts), scope=scope,
                type_prior_concentration=float(mix["selectedConcentrationPerType"]))
        except (KeyError, TypeError) as exc:
            raise ValueError("Posterior sampling requires the full fitted profile; use explicit point mode for a mean-only configuration") from exc


@dataclass(frozen=True, slots=True)
class SampledEventParameters:
    """One fixed event-rate and type-mix draw with an explicit data scope."""

    events_per_week: float
    event_type_probabilities: Mapping[str, float]
    scope: EventParameterScope = EventParameterScope.CAMPAIGN_DEPENDENT

    def __post_init__(self) -> None:
        object.__setattr__(self, "scope", EventParameterScope(self.scope))
        if not math.isfinite(self.events_per_week) or not 0 <= self.events_per_week <= MAX_EVENTS_PER_WEEK:
            raise ValueError(f"events_per_week must be finite and between 0 and {MAX_EVENTS_PER_WEEK}")
        probabilities = self.event_type_probabilities
        if (not probabilities or any(not kind or probability < 0 or not math.isfinite(probability)
                                     for kind, probability in probabilities.items())):
            raise ValueError("event type probabilities must be finite and non-negative")
        if not math.isclose(sum(probabilities.values()), 1.0, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError("event type probabilities must sum to 1")

    def sample_event_count(self, rng: random.Random) -> int:
        return _poisson(self.events_per_week, rng)

    def sample_event_type(
        self,
        currently_valid_types: set[str] | frozenset[str],
        rng: random.Random,
    ) -> str | None:
        """Draw one type; caller applies it and recomputes validity before next draw."""
        eligible = [(kind, probability) for kind, probability in self.event_type_probabilities.items()
                    if kind in currently_valid_types and probability > 0]
        if not eligible:
            return None
        types = [item[0] for item in eligible]
        weights = [item[1] for item in eligible]
        return _weighted_choice(types, weights, rng)


def estimate_event_rates(
    occurrences: Sequence[EventOccurrence],
    *,
    campaign_weeks: float,
    event_types: Sequence[str] | None = None,
    scope: EventParameterScope | str = EventParameterScope.MIXED_FEED,
    type_prior_concentration: float = 0.5,
) -> EventRateModel:
    """Estimate a pooled rate and type mix for the declared event scope.

    The pooled rate posterior is Gamma(N + 1/2, rate=W); the pooled type mix is
    Dirichlet(count_k + type_prior_concentration). Each trajectory draws one rate
    and one type mix and holds them fixed. The rate prior and type concentration
    are explicit conventions, not values learned from campaign history. Incomplete logs still
    make the resulting posterior overconfident about the true process. For a
    campaign-dependent fit, every input row must be source-coded; planned
    sequence rows are excluded and unclassified rows cause an error. The mixed
    feed scope is descriptive and is rejected by the weekly campaign sampler.
    """
    scope = EventParameterScope(scope)
    if scope not in {
        EventParameterScope.CAMPAIGN_DEPENDENT,
        EventParameterScope.PLANNED_SEQUENCE,
        EventParameterScope.MIXED_FEED,
    }:
        raise ValueError("event-rate scope must be campaign_dependent, planned_sequence, or mixed_feed")
    if scope in {EventParameterScope.CAMPAIGN_DEPENDENT, EventParameterScope.PLANNED_SEQUENCE} and event_types is None:
        raise ValueError(f"{scope.value} fitting requires the declared event types")
    if campaign_weeks <= 0 or not math.isfinite(campaign_weeks):
        raise ValueError("campaign_weeks must be positive and finite")
    ids: dict[str, EventOccurrence] = {}
    for event in occurrences:
        prior = ids.get(event.occurrence_id)
        if prior is not None and prior != event:
            raise ValueError(f"conflicting duplicate occurrence id {event.occurrence_id!r}")
        ids[event.occurrence_id] = event
    unique = tuple(ids.values())
    if scope in {EventParameterScope.CAMPAIGN_DEPENDENT, EventParameterScope.PLANNED_SEQUENCE}:
        if any(event.generation_mode == EventGenerationMode.UNCLASSIFIED for event in unique):
            raise ValueError(f"{scope.value} fitting requires generation_mode on every input occurrence")
        target_mode = (
            EventGenerationMode.CAMPAIGN_DEPENDENT
            if scope == EventParameterScope.CAMPAIGN_DEPENDENT
            else EventGenerationMode.PLANNED_SEQUENCE
        )
        unique = tuple(event for event in unique if event.generation_mode == target_mode)
    if not unique:
        raise ValueError("at least one deduplicated occurrence is required to estimate type mix")
    counts: dict[str, int] = {}
    for event in unique:
        counts[event.event_type] = counts.get(event.event_type, 0) + 1
    total = len(unique)
    declared_types = tuple(sorted(set(event_types or counts)))
    if not declared_types or set(counts) - set(declared_types):
        raise ValueError("event_types must include all observed types and at least one type")
    return EventRateModel(
        campaign_weeks=campaign_weeks,
        total_occurrences=total,
        event_type_counts=counts,
        event_types=declared_types,
        scope=scope,
        type_prior_concentration=type_prior_concentration,
    )


def _poisson(mean: float, rng: random.Random) -> int:
    """Knuth sampler; suitable for low weekly event rates."""
    if not math.isfinite(mean) or not 0 <= mean <= MAX_EVENTS_PER_WEEK:
        raise ValueError(f"Poisson mean must be between 0 and {MAX_EVENTS_PER_WEEK}")
    if mean == 0:
        return 0
    threshold = math.exp(-mean)
    product = 1.0
    count = 0
    while product > threshold:
        count += 1
        product *= rng.random()
    return count - 1


def _weighted_choice(values: Sequence[str], weights: Sequence[float], rng: random.Random) -> str:
    total = sum(weights)
    target = rng.random() * total
    cumulative = 0.0
    for value, weight in zip(values, weights):
        cumulative += weight
        if target < cumulative:
            return value
    return values[-1]


def _mapping(data: Mapping[str, object], key: str) -> Mapping[str, object]:
    value = data.get(key)
    if not isinstance(value, Mapping):
        raise ValueError("expected a JSON object")
    return value
