"""Conserving registered-voter opinion transitions.

This module is deliberately separate from the historical additive opinion
pilot in :mod:`transition`. Matrices describe where each prior-choice group
goes; every update is a single row-stochastic transition, with no clipping,
normalization, or hidden redistribution.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping, Sequence


ROW_TOLERANCE = 1e-10
UNMODELED_OTHER_POLICY_PREFIX = "unmodeled_other_fixed_zero"
ShareVector = Mapping[str, float]
TransferMatrix = Mapping[str, Mapping[str, float]]


class InfeasibleAggregateImpact(ValueError):
    """A valid aggregate contrast cannot be applied to the current shares."""


@dataclass(frozen=True, slots=True)
class TransitionResult:
    """A state update plus enough detail to explain every share movement."""

    shares: dict[str, float]
    effective_matrix: dict[str, dict[str, float]]
    contributions: dict[str, dict[str, float]]
    net_change: dict[str, float]
    active_choices: frozenset[str]
    label: str


def identity_matrix(choices: Sequence[str]) -> dict[str, dict[str, float]]:
    """Return the explicit zero-persuasion matrix over ``choices``."""
    keys = _choice_keys(choices)
    return {source: {destination: float(source == destination) for destination in keys}
            for source in keys}


def apply_aggregate_delta(
    shares: ShareVector,
    delta: Mapping[str, float],
    active_choices: Sequence[str],
    *,
    choices: Sequence[str] | None = None,
    tolerance: float = ROW_TOLERANCE,
    label: str = "precomputed_obsv_mean",
) -> dict[str, object]:
    """Apply an already population-level share-change vector.

    This is deliberately separate from a transfer matrix: an aggregate obsv
    contrast does not identify prior-choice destinations. The vector must cover
    the complete opinion universe, conserve mass, and leave all active shares
    within bounds. No clipping, renormalization, reach multiplication, or
    source-row reconstruction is performed.
    """
    keys = _choice_keys(choices if choices is not None else tuple(shares))
    active = _active_keys(keys, active_choices)
    before = _validated_shares(shares, keys, active, tolerance=tolerance)
    if not isinstance(delta, Mapping) or set(delta) != set(keys):
        raise ValueError("aggregate impact delta must contain exactly one value for every choice")
    clean_delta: dict[str, float] = {}
    for choice in keys:
        try:
            value = float(delta[choice])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"aggregate impact delta for {choice!r} must be numeric") from exc
        if not math.isfinite(value):
            raise ValueError(f"aggregate impact delta for {choice!r} must be finite")
        if choice not in active and value != 0:
            raise ValueError(f"aggregate impact delta moves inactive choice {choice!r}")
        clean_delta[choice] = value
    if abs(math.fsum(clean_delta.values())) > tolerance:
        raise ValueError("aggregate impact delta must conserve total share")
    after = {choice: before[choice] + clean_delta[choice] for choice in keys}
    for choice, value in after.items():
        if value < -tolerance or value > 1 + tolerance:
            raise InfeasibleAggregateImpact(f"aggregate impact makes share for {choice!r} infeasible: {value:.17g}")
        if choice not in active and value != 0:
            raise ValueError(f"aggregate impact gives inactive choice {choice!r} nonzero share")
    # Tolerance is for floating point arithmetic only, never for correcting a
    # substantive infeasibility.
    if any(value < 0 or value > 1 for value in after.values()):
        raise InfeasibleAggregateImpact("aggregate impact produced a share outside [0, 1]")
    if abs(math.fsum(after.values()) - 1.0) > tolerance:
        raise ValueError("aggregate impact did not preserve the share simplex")
    return {
        "shares": after,
        "delta": clean_delta,
        "netChange": clean_delta,
        "activeChoices": sorted(active),
        "label": label,
    }


def scale_unmodeled_other_delta(
    delta: Mapping[str, float], shares: Mapping[str, float], *, treatment: object,
) -> tuple[dict[str, float], float]:
    """Scale a represented-choice response when its source fixed `other` at 0.

    This assumes the baseline's `other` share is unaffected by the modeled
    event. Legacy impacts without this provenance keep their original scale.
    """
    if not isinstance(treatment, str) or not treatment.startswith(UNMODELED_OTHER_POLICY_PREFIX):
        return dict(delta), 1.0
    other = float(shares.get("other", 0.0))
    if not math.isfinite(other) or not 0 <= other <= 1:
        raise ValueError("other share must be finite and in [0, 1]")
    represented = 1.0 - other
    return {choice: float(value) * represented for choice, value in delta.items()}, represented


def validate_matrix(
    matrix: TransferMatrix,
    choices: Sequence[str],
    active_choices: Sequence[str],
    *,
    tolerance: float = ROW_TOLERANCE,
) -> dict[str, dict[str, float]]:
    """Validate and copy a full-universe row-stochastic matrix.

    Every source row is required. Rows for inactive sources must be identity;
    active-source rows may send mass only to active destinations. Values are
    never repaired or normalized.
    """
    keys = _choice_keys(choices)
    active = _active_keys(keys, active_choices)
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")
    if not isinstance(matrix, Mapping) or set(matrix) != set(keys):
        raise ValueError("matrix must contain exactly one row for every choice")

    copied: dict[str, dict[str, float]] = {}
    for source in keys:
        row = matrix[source]
        if not isinstance(row, Mapping) or set(row) != set(keys):
            raise ValueError(f"matrix row {source!r} must contain every choice exactly once")
        values: dict[str, float] = {}
        for destination in keys:
            try:
                value = float(row[destination])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"matrix value {source!r}->{destination!r} must be numeric") from exc
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"matrix value {source!r}->{destination!r} must be finite and non-negative")
            if source in active and destination not in active and value != 0:
                raise ValueError(f"active row {source!r} transfers to inactive destination {destination!r}")
            if source not in active and value != float(source == destination):
                raise ValueError(f"inactive source row {source!r} must be identity")
            values[destination] = value
        total = math.fsum(values.values())
        if abs(total - 1.0) > tolerance:
            raise ValueError(f"matrix row {source!r} must sum to 1 (got {total:.17g})")
        copied[source] = values
    return copied


def apply_transfer(
    shares: ShareVector,
    matrix: TransferMatrix,
    exposure: Mapping[str, float],
    active_choices: Sequence[str],
    *,
    choices: Sequence[str] | None = None,
    tolerance: float = ROW_TOLERANCE,
    label: str = "custom",
) -> TransitionResult:
    """Apply one ordinary-event matrix to exposed prior-choice groups.

    ``exposure[source]`` is the fraction of that source group reached. The
    effective transition blends the unexposed identity path with the selected
    conditional matrix. Contributions are ``pre-share * effective[i,j]``.
    """
    keys = _choice_keys(choices if choices is not None else tuple(shares))
    active = _active_keys(keys, active_choices)
    before = _validated_shares(shares, keys, active, tolerance=tolerance)
    if not isinstance(exposure, Mapping) or set(exposure) != set(keys):
        raise ValueError("exposure must contain one reach value for every choice")
    conditional = validate_matrix(matrix, keys, active, tolerance=tolerance)
    identity = identity_matrix(keys)
    reach: dict[str, float] = {}
    effective: dict[str, dict[str, float]] = {}
    for source in keys:
        try:
            value = float(exposure[source])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"exposure for {source!r} must be numeric") from exc
        if not math.isfinite(value) or value < 0 or value > 1:
            raise ValueError(f"exposure for {source!r} must be between 0 and 1")
        if source not in active and value != 0:
            raise ValueError(f"inactive source {source!r} must have zero exposure")
        reach[source] = value
        effective[source] = {
            destination: (1 - value) * identity[source][destination]
            + value * conditional[source][destination]
            for destination in keys
        }
    return _apply_effective(before, effective, keys, active, label=label, tolerance=tolerance)


def mild_favorable_matrix(
    choices: Sequence[str], active_choices: Sequence[str], beneficiary: str,
) -> dict[str, dict[str, float]]:
    """Build the explicitly illustrative 1% favorable preset."""
    keys = _choice_keys(choices)
    active = _active_keys(keys, active_choices)
    _require_active(beneficiary, active, "beneficiary")
    result = identity_matrix(keys)
    for source in active:
        if source != beneficiary and source not in {"abstention", "other"}:
            result[source][source] = 0.99
            result[source][beneficiary] = 0.01
    return result


def mild_unfavorable_matrix(
    choices: Sequence[str],
    active_choices: Sequence[str],
    affected: str,
    shares: ShareVector,
) -> dict[str, dict[str, float]]:
    """Build the illustrative 1% unfavorable preset using current candidate shares.

    The 1% leaving the affected candidate is allocated proportionally among
    other active candidates. Abstention and ``other`` remain unchanged.
    """
    keys = _choice_keys(choices)
    active = _active_keys(keys, active_choices)
    _require_active(affected, active, "affected candidate")
    candidates = tuple(key for key in keys if key in active and key not in {"abstention", "other"})
    others = tuple(key for key in candidates if key != affected)
    if not others:
        raise ValueError("mild_unfavorable requires another active candidate")
    before = _validated_shares(shares, keys, active)
    total = math.fsum(before[key] for key in others)
    if total <= 0:
        raise ValueError("mild_unfavorable has no positive-share candidate destination")
    result = identity_matrix(keys)
    result[affected] = {key: 0.0 for key in keys}
    result[affected][affected] = 0.99
    for destination in others:
        result[affected][destination] = 0.01 * before[destination] / total
    return result


def neutral_withdrawal_row(
    shares: ShareVector,
    choices: Sequence[str],
    active_choices: Sequence[str],
    departing: str,
) -> dict[str, float]:
    """Return the visible proportional default for a withdrawal row."""
    keys = _choice_keys(choices)
    active = _active_keys(keys, active_choices)
    _require_active(departing, active, "departing candidate")
    if departing in {"abstention", "other"}:
        raise ValueError("only a candidate choice can be withdrawn")
    before = _validated_shares(shares, keys, active)
    destinations = tuple(key for key in keys if key in active and key != departing)
    denominator = math.fsum(before[key] for key in destinations)
    if not destinations or denominator <= 0:
        raise ValueError("neutral withdrawal row has no positive eligible destination; supply an edited row")
    row = {key: 0.0 for key in keys}
    for destination in destinations:
        row[destination] = before[destination] / denominator
    return row


def apply_withdrawal(
    shares: ShareVector,
    departing: str,
    active_choices: Sequence[str],
    *,
    row: Mapping[str, float] | None = None,
    choices: Sequence[str] | None = None,
    tolerance: float = ROW_TOLERANCE,
) -> TransitionResult:
    """Route a candidate's share once, then mark the candidate inactive.

    If ``row`` is omitted, the row is generated from the neutral proportional
    default immediately before the withdrawal. A supplied row must explicitly
    include every choice, with zero for the departing/inactive choices.
    """
    keys = _choice_keys(choices if choices is not None else tuple(shares))
    active_before = _active_keys(keys, active_choices)
    _require_active(departing, active_before, "departing candidate")
    if departing in {"abstention", "other"}:
        raise ValueError("only a candidate choice can be withdrawn")
    before = _validated_shares(shares, keys, active_before, tolerance=tolerance)
    destinations = tuple(key for key in keys if key in active_before and key != departing)
    selected_row = dict(row) if row is not None else neutral_withdrawal_row(
        before, keys, active_before, departing,
    )
    if set(selected_row) != set(keys):
        raise ValueError("withdrawal row must contain every choice exactly once")
    clean_row: dict[str, float] = {}
    for destination in keys:
        try:
            value = float(selected_row[destination])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"withdrawal row value for {destination!r} must be numeric") from exc
        if not math.isfinite(value) or value < 0:
            raise ValueError("withdrawal row values must be finite and non-negative")
        if destination not in destinations and value != 0:
            raise ValueError(f"withdrawal row transfers to ineligible destination {destination!r}")
        clean_row[destination] = value
    total = math.fsum(clean_row.values())
    if abs(total - 1.0) > tolerance:
        raise ValueError(f"withdrawal row must sum to 1 (got {total:.17g})")

    matrix = identity_matrix(keys)
    matrix[departing] = clean_row
    # Apply while the departing candidate is active, then deactivate it.
    intermediate = _apply_effective(
        before, matrix, keys, active_before, label="withdrawal", tolerance=tolerance,
    )
    active_after = frozenset(active_before - {departing})
    # The departing row's eligible-destination check guarantees its mass is zero.
    if abs(intermediate.shares[departing]) > tolerance:
        raise ValueError("withdrawal did not remove the departing choice share")
    return TransitionResult(
        shares=intermediate.shares,
        effective_matrix=intermediate.effective_matrix,
        contributions=intermediate.contributions,
        net_change=intermediate.net_change,
        active_choices=active_after,
        label="neutral_proportional_default" if row is None else "custom_withdrawal",
    )


def activate_candidate(
    shares: ShareVector,
    candidate: str,
    active_choices: Sequence[str],
    *,
    choices: Sequence[str] | None = None,
    tolerance: float = ROW_TOLERANCE,
) -> TransitionResult:
    """Activate a predeclared candidate without inventing support."""
    keys = _choice_keys(choices if choices is not None else tuple(shares))
    active = _active_keys(keys, active_choices)
    if candidate not in keys or candidate in {"abstention", "other"}:
        raise ValueError(f"unknown candidate choice {candidate!r}")
    if candidate in active:
        raise ValueError(f"candidate {candidate!r} is already active")
    before = _validated_shares(shares, keys, active, tolerance=tolerance)
    if before[candidate] != 0:
        raise ValueError("inactive candidate must have zero share before activation")
    after_active = frozenset(active | {candidate})
    identity = identity_matrix(keys)
    return TransitionResult(
        shares=before,
        effective_matrix=identity,
        contributions={source: {destination: before[source] * identity[source][destination]
                                for destination in keys}
                       for source in keys},
        net_change={key: 0.0 for key in keys},
        active_choices=after_active,
        label="candidate_activation_zero_support",
    )


def _apply_effective(
    before: dict[str, float],
    effective: dict[str, dict[str, float]],
    keys: tuple[str, ...],
    active: frozenset[str],
    *,
    label: str,
    tolerance: float,
) -> TransitionResult:
    contributions: dict[str, dict[str, float]] = {
        source: {destination: before[source] * effective[source][destination]
                 for destination in keys}
        for source in keys
    }
    after = {destination: math.fsum(contributions[source][destination] for source in keys)
             for destination in keys}
    if any(not math.isfinite(value) or value < 0 for value in after.values()):
        raise ValueError("transition produced a non-finite or negative share")
    if abs(math.fsum(after.values()) - 1.0) > tolerance:
        raise ValueError("transition did not conserve registered-voter mass")
    # This catches a bad reducer without masking it by correction.
    for destination in keys:
        if destination not in active and after[destination] != 0:
            raise ValueError(f"transition assigned share to inactive choice {destination!r}")
    return TransitionResult(
        shares=after,
        effective_matrix=effective,
        contributions=contributions,
        net_change={key: after[key] - before[key] for key in keys},
        active_choices=active,
        label=label,
    )


def _validated_shares(
    shares: ShareVector,
    keys: tuple[str, ...],
    active: frozenset[str],
    *,
    tolerance: float = ROW_TOLERANCE,
) -> dict[str, float]:
    if not isinstance(shares, Mapping) or set(shares) != set(keys):
        raise ValueError("shares must contain every choice exactly once")
    result: dict[str, float] = {}
    for key in keys:
        try:
            value = float(shares[key])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"share for {key!r} must be numeric") from exc
        if not math.isfinite(value) or value < 0 or value > 1:
            raise ValueError(f"share for {key!r} must be finite and between 0 and 1")
        if key not in active and value != 0:
            raise ValueError(f"inactive choice {key!r} must have zero share")
        result[key] = value
    total = math.fsum(result.values())
    if abs(total - 1.0) > tolerance:
        raise ValueError(f"registered-voter shares must sum to 1 (got {total:.17g})")
    return result


def _choice_keys(choices: Sequence[str]) -> tuple[str, ...]:
    if not isinstance(choices, Sequence) or isinstance(choices, (str, bytes)):
        raise TypeError("choices must be a sequence of ids")
    keys = tuple(choices)
    if not keys or any(not isinstance(key, str) or not key for key in keys):
        raise ValueError("choice ids must be non-empty strings")
    if len(set(keys)) != len(keys):
        raise ValueError("choice ids must be unique")
    if not {"abstention", "other"}.issubset(keys):
        raise ValueError("choice universe must include 'abstention' and 'other'")
    return keys


def _active_keys(keys: tuple[str, ...], active_choices: Sequence[str]) -> frozenset[str]:
    active = frozenset(active_choices)
    if not {"abstention", "other"}.issubset(active):
        raise ValueError("'abstention' and 'other' must always be active")
    if not active.issubset(keys):
        raise ValueError(f"active choices are outside the choice universe: {sorted(active - set(keys))}")
    return active


def _require_active(choice: str, active: frozenset[str], label: str) -> None:
    if choice not in active:
        raise ValueError(f"{label} {choice!r} must be active")

