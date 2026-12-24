"""Registered-voter baseline construction for conditional opinion scenarios.

Polls expressed as valid-vote intentions are not registered-voter shares. This
module converts them only when turnout and abstention assumptions are explicit.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import math
from typing import Mapping, Sequence


BASELINE_SCHEMA_VERSION = 2
SPECIAL_CHOICES = frozenset({"abstention", "other"})


@dataclass(frozen=True, slots=True)
class OpinionBaseline:
    """Complete registered-voter share vector and its declared provenance."""

    shares: Mapping[str, float]
    active_candidates: tuple[str, ...]
    inactive_candidates: tuple[str, ...]
    choice_universe_version: str
    metadata: Mapping[str, object]

    def to_dict(self) -> dict[str, object]:
        return {
            "schemaVersion": BASELINE_SCHEMA_VERSION,
            "shares": dict(self.shares),
            "activeCandidates": list(self.active_candidates),
            "inactiveCandidates": list(self.inactive_candidates),
            "choiceUniverseVersion": self.choice_universe_version,
            "shareBasis": "registered_voters",
            "metadata": dict(self.metadata),
        }


def from_registered_shares(
    shares: Mapping[str, float],
    *,
    active_candidates: Sequence[str],
    choice_universe_version: str,
    as_of: str,
    source_dates: Sequence[str] = (),
    field_dates: Sequence[str] = (),
    provenance: Mapping[str, object] | None = None,
    inactive_candidates: Sequence[str] = (),
    rounding_tolerance: float = 1e-10,
) -> OpinionBaseline:
    """Validate a complete direct registered-voter vector.

    A sum discrepancy may be assigned to ``other`` only when it is within the
    caller-declared tolerance. The adjustment is preserved in metadata.
    """
    active, inactive = _roster(active_candidates, inactive_candidates)
    _validate_common(choice_universe_version, as_of, rounding_tolerance)
    normalized_source_dates = _date_sequence(source_dates, "source_dates")
    normalized_field_dates = _date_sequence(field_dates, "field_dates")
    expected = set(active) | set(inactive) | set(SPECIAL_CHOICES)
    values = _finite_nonnegative_vector(shares, expected, "registered-voter shares")
    _require_inactive_zero(values, inactive)
    total = sum(values.values())
    if abs(total - 1.0) > rounding_tolerance:
        raise ValueError(
            f"registered-voter shares must sum to 1 within tolerance {rounding_tolerance:g}; got {total:.17g}"
        )
    adjustment = 1.0 - total
    if adjustment:
        if values["other"] + adjustment < 0:
            raise ValueError("rounding adjustment would make 'other' negative")
        values["other"] += adjustment

    metadata: dict[str, object] = {
        "asOf": as_of,
        "sourceDates": normalized_source_dates,
        "fieldDates": normalized_field_dates,
        "fieldDatesStatus": "provided" if normalized_field_dates else "unknown",
        "provenance": dict(provenance or {}),
        "roundingTolerance": rounding_tolerance,
        "roundingAdjustmentToOther": adjustment,
        "otherComponents": {"validOther": None, "nonValidIntention": None},
    }
    return OpinionBaseline(values, active, inactive, choice_universe_version, metadata)


def from_valid_vote_poll(
    valid_vote_shares: Mapping[str, float],
    *,
    valid_other: float,
    registered_valid_intention: float,
    registered_abstention: float,
    active_candidates: Sequence[str],
    choice_universe_version: str,
    as_of: str,
    source_dates: Sequence[str] = (),
    field_dates: Sequence[str] = (),
    provenance: Mapping[str, object] | None = None,
    inactive_candidates: Sequence[str] = (),
    valid_other_meaning: str,
    rounding_tolerance: float = 1e-10,
) -> OpinionBaseline:
    """Convert valid-vote intention fractions to the registered-voter basis.

    ``valid_vote_shares`` must contain every active candidate and no inactive
    or special choices. ``valid_other`` is the explicit valid-vote residual.
    The unaccounted registered-voter share is placed in ``other`` and retained
    separately in baseline metadata.
    """
    active, inactive = _roster(active_candidates, inactive_candidates)
    _validate_common(choice_universe_version, as_of, rounding_tolerance)
    normalized_source_dates = _date_sequence(source_dates, "source_dates")
    normalized_field_dates = _date_sequence(field_dates, "field_dates")
    if not isinstance(valid_other_meaning, str) or not valid_other_meaning.strip():
        raise ValueError("valid_other_meaning must explain the poll's valid_other residual")
    valid = _finite_nonnegative_vector(valid_vote_shares, set(active), "valid-vote poll shares")
    other_valid = _unit_interval(valid_other, "valid_other")
    total = sum(valid.values()) + other_valid
    if abs(total - 1.0) > rounding_tolerance:
        raise ValueError(
            f"valid-vote poll shares plus valid_other must sum to 1 within tolerance "
            f"{rounding_tolerance:g}; got {total:.17g}"
        )
    poll_rounding = 1.0 - total
    if other_valid + poll_rounding < 0:
        raise ValueError("poll rounding adjustment would make valid_other negative")
    other_valid += poll_rounding

    q = _unit_interval(registered_valid_intention, "registered_valid_intention")
    abstention = _unit_interval(registered_abstention, "registered_abstention")
    if q + abstention > 1.0:
        raise ValueError("registered_valid_intention + registered_abstention must be <= 1")
    nonvalid = 1.0 - q - abstention

    values = {candidate: q * share for candidate, share in valid.items()}
    values.update({candidate: 0.0 for candidate in inactive})
    values["abstention"] = abstention
    values["other"] = q * other_valid + nonvalid
    # Multiplication can introduce a last-bit discrepancy. Keep it bounded and
    # explicit in the metadata, just as for direct baseline input.
    vector_adjustment = 1.0 - sum(values.values())
    if abs(vector_adjustment) > max(rounding_tolerance, 1e-15):
        raise ValueError("converted registered-voter vector does not conserve mass")
    if values["other"] + vector_adjustment < 0:
        raise ValueError("conversion rounding adjustment would make 'other' negative")
    values["other"] += vector_adjustment

    metadata: dict[str, object] = {
        "asOf": as_of,
        "sourceDates": normalized_source_dates,
        "fieldDates": normalized_field_dates,
        "fieldDatesStatus": "provided" if normalized_field_dates else "unknown",
        "provenance": dict(provenance or {}),
        "roundingTolerance": rounding_tolerance,
        "roundingAdjustmentToValidOther": poll_rounding,
        "roundingAdjustmentToOther": vector_adjustment,
        "shareBasisInput": "valid_vote_intentions",
        "validOtherMeaning": valid_other_meaning.strip(),
        "registeredValidIntention": q,
        "registeredAbstention": abstention,
        "otherComponents": {
            "validOther": q * other_valid,
            "nonValidIntention": nonvalid,
        },
    }
    return OpinionBaseline(values, active, inactive, choice_universe_version, metadata)


def valid_vote_view(
    baseline: OpinionBaseline,
    *,
    valid_other_fraction: float | None,
) -> dict[str, float] | None:
    """Return active-candidate shares among valid votes, or ``None`` if absent.

    ``valid_other_fraction`` is an explicit assumption about the part of the
    registered-voter ``other`` mass that represents valid-vote choices.
    """
    if valid_other_fraction is None:
        return None
    fraction = _unit_interval(valid_other_fraction, "valid_other_fraction")
    valid_other_mass = fraction * baseline.shares["other"]
    denominator = sum(baseline.shares[c] for c in baseline.active_candidates) + valid_other_mass
    if denominator <= 0 or not math.isfinite(denominator):
        return None
    return {candidate: baseline.shares[candidate] / denominator
            for candidate in baseline.active_candidates}


def _roster(
    active_candidates: Sequence[str], inactive_candidates: Sequence[str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    active = tuple(active_candidates)
    inactive = tuple(inactive_candidates)
    if not active or any(not isinstance(value, str) or not value.strip() for value in active):
        raise ValueError("active_candidates must contain non-empty candidate IDs")
    if any(not isinstance(value, str) or not value.strip() for value in inactive):
        raise ValueError("inactive_candidates must contain non-empty candidate IDs")
    if len(set(active)) != len(active) or len(set(inactive)) != len(inactive):
        raise ValueError("candidate IDs must be unique within the roster")
    if set(active) & set(inactive):
        raise ValueError("a candidate cannot be both active and inactive")
    if (set(active) | set(inactive)) & SPECIAL_CHOICES:
        raise ValueError("candidate IDs cannot use reserved choice IDs")
    return active, inactive


def _validate_common(version: str, as_of: str, tolerance: float) -> None:
    if not isinstance(version, str) or not version.strip():
        raise ValueError("choice_universe_version must be non-empty")
    if not isinstance(as_of, str) or not as_of.strip():
        raise ValueError("as_of date/cutoff must be non-empty")
    try:
        parsed_as_of = date.fromisoformat(as_of)
    except ValueError as exc:
        raise ValueError("as_of must be an ISO calendar date (YYYY-MM-DD)") from exc
    if parsed_as_of.isoformat() != as_of:
        raise ValueError("as_of must use YYYY-MM-DD format")
    if not math.isfinite(float(tolerance)) or tolerance < 0:
        raise ValueError("rounding_tolerance must be finite and non-negative")


def _date_sequence(values: Sequence[str], label: str) -> list[str]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ValueError(f"{label} must be a sequence of ISO calendar dates")
    normalized = list(values)
    for value in normalized:
        if not isinstance(value, str):
            raise ValueError(f"{label} entries must be ISO calendar dates")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{label} entries must use YYYY-MM-DD format") from exc
        if parsed.isoformat() != value:
            raise ValueError(f"{label} entries must use YYYY-MM-DD format")
    return normalized


def _finite_nonnegative_vector(
    values: Mapping[str, float], expected_choices: set[str], label: str,
) -> dict[str, float]:
    if not isinstance(values, Mapping):
        raise ValueError(f"{label} must be a mapping")
    if set(values) != expected_choices:
        missing = sorted(expected_choices - set(values))
        extra = sorted(set(values) - expected_choices)
        raise ValueError(f"{label} must be complete (missing={missing}, extra={extra})")
    result: dict[str, float] = {}
    for choice, raw in values.items():
        value = float(raw)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{label}[{choice!r}] must be finite and non-negative")
        result[choice] = value
    return result


def _require_inactive_zero(values: Mapping[str, float], inactive: Sequence[str]) -> None:
    nonzero = [candidate for candidate in inactive if values[candidate] != 0]
    if nonzero:
        raise ValueError(f"inactive candidates must have zero share: {nonzero}")


def _unit_interval(value: float, label: str) -> float:
    result = float(value)
    if not math.isfinite(result) or not 0 <= result <= 1:
        raise ValueError(f"{label} must be finite and between 0 and 1")
    return result
