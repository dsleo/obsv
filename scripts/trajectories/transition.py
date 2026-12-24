"""Minimal persistent-base / temporary-buzz opinion transition.

Shares are registered-voter shares on a simplex. Event deltas are paired,
zero-sum candidate-level shifts. The transfer matrix is consulted only when a
candidate withdraws or when bounds require routing clipped mass.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from types import MappingProxyType
from typing import Mapping, Sequence


TOLERANCE = 1e-10
TransferMatrix = Mapping[str, Mapping[str, float]]


@dataclass(slots=True)
class OpinionDiagnostics:
    """Count bound corrections; a conserved simplex alone does not imply realism."""

    base_corrections: int = 0
    reported_corrections: int = 0
    max_component_correction: float = 0.0

    def observe(self, raw: Mapping[str, float], corrected: Mapping[str, float], *, base: bool) -> None:
        correction = max(abs(raw[key] - corrected[key]) for key in raw)
        if correction > TOLERANCE:
            if base:
                self.base_corrections += 1
            else:
                self.reported_corrections += 1
            self.max_component_correction = max(self.max_component_correction, correction)


class InfeasibleShares(ValueError):
    """Raised when bounds and transfer links cannot preserve a unit simplex."""


@dataclass(frozen=True, slots=True)
class OpinionState:
    """Immutable base and zero-sum buzz vectors over a fixed choice universe."""

    choices: tuple[str, ...]
    base: tuple[float, ...]
    buzz: tuple[float, ...]
    active: frozenset[str]

    def __post_init__(self) -> None:
        if not self.choices or len(set(self.choices)) != len(self.choices):
            raise ValueError("choices must be non-empty and unique")
        if any(not choice for choice in self.choices):
            raise ValueError("choice ids must be non-empty")
        if len(self.base) != len(self.choices) or len(self.buzz) != len(self.choices):
            raise ValueError("base and buzz vectors must match choices")
        if not self.active or not self.active <= set(self.choices):
            raise ValueError("active choices must be a non-empty subset of choices")
        if any(not math.isfinite(value) for value in self.base + self.buzz):
            raise ValueError("opinion vectors must be finite")
        if any(value < -TOLERANCE for value in self.base):
            raise ValueError("base shares cannot be negative")
        if any(abs(self.base[i]) > TOLERANCE or abs(self.buzz[i]) > TOLERANCE
               for i, choice in enumerate(self.choices) if choice not in self.active):
            raise ValueError("inactive choices must have zero base and buzz")
        if not math.isclose(sum(self.base), 1.0, rel_tol=0.0, abs_tol=TOLERANCE):
            raise ValueError("base shares must sum to 1")
        if not math.isclose(sum(self.buzz), 0.0, rel_tol=0.0, abs_tol=TOLERANCE):
            raise ValueError("buzz shifts must sum to 0")

    @classmethod
    def from_shares(
        cls,
        shares: Mapping[str, float],
        *,
        active: frozenset[str] | set[str] | None = None,
    ) -> OpinionState:
        choices = tuple(sorted(shares))
        values = tuple(float(shares[choice]) for choice in choices)
        active_choices = frozenset(choices) if active is None else frozenset(active)
        return cls(choices, values, (0.0,) * len(choices), active_choices)

    @property
    def base_shares(self) -> Mapping[str, float]:
        return MappingProxyType(dict(zip(self.choices, self.base)))

    @property
    def buzz_shares(self) -> Mapping[str, float]:
        return MappingProxyType(dict(zip(self.choices, self.buzz)))

    def registered_shares(
        self,
        bounds: ShareBounds,
        transfer_matrix: TransferMatrix | None = None,
    ) -> Mapping[str, float]:
        """Return the bounded share view; the stored base remains a unit vector.

        Week updates reconcile the base itself to these bounds. This final view
        separately reconciles base plus temporary buzz, so clipping never breaks
        the internal base/buzz accounting.
        """
        raw = {choice: self.base[i] + self.buzz[i] for i, choice in enumerate(self.choices)}
        return MappingProxyType(_reconcile(raw, self.active, bounds, transfer_matrix))


@dataclass(frozen=True, slots=True)
class EventImpact:
    """One event's candidate-level shift and fraction retained in the base."""

    delta: Mapping[str, float]
    persistence: float

    def __post_init__(self) -> None:
        if not self.delta or any(not math.isfinite(float(value)) for value in self.delta.values()):
            raise ValueError("event impact must contain finite candidate shifts")
        if abs(sum(self.delta.values())) > TOLERANCE:
            raise ValueError("event impact must sum to zero")
        if not math.isfinite(self.persistence) or not 0 <= self.persistence <= 1:
            raise ValueError("persistence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class OpinionParameters:
    scale: float
    decay_rate: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.scale) or self.scale < 0:
            raise ValueError("scale must be finite and non-negative")
        if not math.isfinite(self.decay_rate) or self.decay_rate < 0:
            raise ValueError("decay_rate must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class ShareBounds:
    floors: Mapping[str, float]
    ceilings: Mapping[str, float]

    def __post_init__(self) -> None:
        if set(self.floors) != set(self.ceilings) or not self.floors:
            raise ValueError("floors and ceilings must define the same non-empty choice set")
        for choice in self.floors:
            floor = self.floors[choice]
            ceiling = self.ceilings[choice]
            if (not math.isfinite(floor) or not math.isfinite(ceiling)
                    or floor < 0 or ceiling > 1 or floor > ceiling):
                raise ValueError(f"invalid share bounds for {choice!r}")
        if sum(self.floors.values()) > 1 + TOLERANCE or sum(self.ceilings.values()) < 1 - TOLERANCE:
            raise ValueError("share bounds cannot contain a unit simplex")


def advance_week(
    state: OpinionState,
    events: Sequence[EventImpact],
    parameters: OpinionParameters,
    bounds: ShareBounds,
    transfer_matrix: TransferMatrix | None = None,
    *,
    diagnostics: OpinionDiagnostics | None = None,
) -> OpinionState:
    """Decay buzz once, then compose event effects in order.

    Bound corrections to the persistent base are routed through the transfer
    matrix. The final registered-share view is separately reconciled so a
    temporary buzz excursion cannot violate configured floors or ceilings.
    """
    _check_universe(state, bounds)
    base = dict(state.base_shares)
    buzz = {choice: value * math.exp(-parameters.decay_rate)
            for choice, value in state.buzz_shares.items()}
    for event in events:
        if set(event.delta) != set(state.choices):
            raise ValueError("event impact must cover the complete choice universe")
        for choice, delta in event.delta.items():
            if choice not in state.active and abs(delta) > TOLERANCE:
                raise ValueError(f"event impact assigns a shift to inactive choice {choice!r}")
        shock = {choice: parameters.scale * delta for choice, delta in event.delta.items()}
        raw_base = {
            choice: base[choice] + event.persistence * shock[choice]
            for choice in state.choices
        }
        base = _reconcile(raw_base, state.active, bounds, transfer_matrix)
        if diagnostics is not None:
            diagnostics.observe(raw_base, base, base=True)
        buzz = {
            choice: buzz[choice] + (1 - event.persistence) * shock[choice]
            for choice in state.choices
        }
    result = OpinionState(
        state.choices,
        tuple(base[choice] for choice in state.choices),
        tuple(buzz[choice] for choice in state.choices),
        state.active,
    )
    reported = result.registered_shares(bounds, transfer_matrix)
    if diagnostics is not None:
        raw_reported = {choice: base[choice] + buzz[choice] for choice in state.choices}
        diagnostics.observe(raw_reported, reported, base=False)
    return result


def withdraw_candidate(
    state: OpinionState,
    candidate: str,
    transfer_matrix: TransferMatrix,
) -> OpinionState:
    """Remove a choice and route its base and buzz mass to remaining choices."""
    if candidate not in state.active:
        raise ValueError(f"candidate {candidate!r} is not active")
    if len(state.active) == 1:
        raise InfeasibleShares("cannot withdraw the last active choice")
    return change_active_lineup(state, state.active - {candidate}, transfer_matrix)


def change_active_lineup(
    state: OpinionState,
    active_after: frozenset[str] | set[str],
    transfer_matrix: TransferMatrix,
    bounds: ShareBounds | None = None,
) -> OpinionState:
    """Apply withdrawals and activations simultaneously, then route departures.

    Transfer rows are masked against the final active lineup, so a newly
    activated substitute can receive the departing candidate's base and buzz.
    New choices begin with zero share unless a departing row routes mass to
    them. If ``bounds`` is provided, the resulting base is reconciled before the
    state is returned; otherwise only simplex accounting is guaranteed.
    """
    active_after = frozenset(active_after)
    if not active_after or not active_after <= set(state.choices):
        raise ValueError("active_after must be a non-empty subset of the choice universe")
    departing = state.active - active_after
    base = dict(state.base_shares)
    buzz = dict(state.buzz_shares)
    for candidate in sorted(departing):
        destinations = active_after
        departing_base = base[candidate]
        departing_buzz = buzz[candidate]
        base[candidate] = 0.0
        buzz[candidate] = 0.0
        if abs(departing_base) <= TOLERANCE and abs(departing_buzz) <= TOLERANCE:
            continue
        if not destinations:
            raise InfeasibleShares("cannot withdraw the last active choice")
        row = _transfer_row(transfer_matrix, candidate, destinations)
        if not row:
            raise InfeasibleShares(f"transfer row {candidate!r} has no newly active destination")
        for destination, weight in row.items():
            base[destination] += departing_base * weight
            buzz[destination] += departing_buzz * weight
    if bounds is not None:
        _check_universe(state, bounds)
        base = _reconcile(base, active_after, bounds, transfer_matrix)
    result = OpinionState(
        state.choices,
        tuple(base[choice] for choice in state.choices),
        tuple(buzz[choice] for choice in state.choices),
        active_after,
    )
    if bounds is not None:
        result.registered_shares(bounds, transfer_matrix)
    return result


def _check_universe(state: OpinionState, bounds: ShareBounds) -> None:
    if set(state.choices) != set(bounds.floors):
        raise ValueError("state and bounds must have identical choice ids")


def _reconcile(
    raw: Mapping[str, float],
    active: frozenset[str],
    bounds: ShareBounds,
    transfer_matrix: TransferMatrix | None,
) -> dict[str, float]:
    if set(raw) != set(bounds.floors):
        raise ValueError("share vector and bounds must have identical choice ids")
    if any(not math.isfinite(value) for value in raw.values()):
        raise ValueError("share vector must be finite")
    floors = {c: bounds.floors[c] if c in active else 0.0 for c in raw}
    ceilings = {c: bounds.ceilings[c] if c in active else 0.0 for c in raw}
    if sum(floors.values()) > 1 + TOLERANCE or sum(ceilings.values()) < 1 - TOLERANCE:
        raise InfeasibleShares("active choices cannot satisfy configured bounds")
    result = {c: min(ceilings[c], max(floors[c], raw[c])) for c in raw}
    residual = 1.0 - sum(result.values())
    if abs(residual) <= TOLERANCE:
        return result
    if transfer_matrix is None:
        raise InfeasibleShares("bounds require redistribution but no transfer matrix was supplied")

    if residual > 0:
        overflow = {c: max(raw[c] - ceilings[c], 0.0) for c in raw}
        remaining = residual
        while remaining > TOLERANCE:
            weights = {target: sum(
                overflow[source] * _transfer_row(transfer_matrix, source, active).get(target, 0.0)
                for source in active if overflow[source] > TOLERANCE
            ) for target in active if ceilings[target] - result[target] > TOLERANCE}
            remaining = _fill(result, weights, ceilings, remaining)
        return result

    underflow = {c: max(floors[c] - raw[c], 0.0) for c in raw}
    remaining = -residual
    while remaining > TOLERANCE:
        weights = {source: sum(
            underflow[target] * _transfer_row(transfer_matrix, source, active).get(target, 0.0)
            for target in active if underflow[target] > TOLERANCE
        ) for source in active if result[source] - floors[source] > TOLERANCE}
        remaining = _drain(result, weights, floors, remaining)
    return result


def _fill(result: dict[str, float], weights: Mapping[str, float], ceilings: Mapping[str, float], remaining: float) -> float:
    total_weight = sum(weights.values())
    if total_weight <= TOLERANCE:
        raise InfeasibleShares("transfer matrix has no eligible receiver capacity")
    amount = remaining
    changes = {choice: min(ceilings[choice] - result[choice], amount * weight / total_weight)
               for choice, weight in weights.items()}
    applied = sum(changes.values())
    if applied <= TOLERANCE:
        raise InfeasibleShares("transfer matrix could not absorb clipped mass")
    for choice, change in changes.items():
        result[choice] += change
    return max(0.0, remaining - applied)


def _drain(result: dict[str, float], weights: Mapping[str, float], floors: Mapping[str, float], remaining: float) -> float:
    total_weight = sum(weights.values())
    if total_weight <= TOLERANCE:
        raise InfeasibleShares("transfer matrix has no eligible donor capacity")
    changes = {choice: min(result[choice] - floors[choice], remaining * weight / total_weight)
               for choice, weight in weights.items()}
    applied = sum(changes.values())
    if applied <= TOLERANCE:
        raise InfeasibleShares("transfer matrix could not release clipped mass")
    for choice, change in changes.items():
        result[choice] -= change
    return max(0.0, remaining - applied)


def _transfer_row(matrix: TransferMatrix, source: str, eligible: frozenset[str]) -> dict[str, float]:
    row = matrix.get(source)
    if row is None:
        raise InfeasibleShares(f"transfer matrix has no row for source {source!r}")
    if any(not math.isfinite(weight) or weight < 0 for weight in row.values()):
        raise ValueError(f"invalid transfer weights in row {source!r}")
    if not math.isclose(sum(row.values()), 1.0, rel_tol=0.0, abs_tol=1e-8):
        raise ValueError(f"transfer row {source!r} must sum to 1")
    masked = {target: weight for target, weight in row.items()
              if target in eligible and target != source and weight > 0}
    total = sum(masked.values())
    if total <= TOLERANCE:
        return {}
    return {target: weight / total for target, weight in masked.items()}
