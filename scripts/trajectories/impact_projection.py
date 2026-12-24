"""Explicit roster conditioning for synthetic paired impact scenarios."""
from __future__ import annotations

import math
from typing import Mapping

from scripts.trajectories.opinion_transition import UNMODELED_OTHER_POLICY_PREFIX


def condition_paired_impact(
    impact: Mapping[str, object], shares: Mapping[str, float], active: set[str],
) -> tuple[dict[str, float], dict[str, object]]:
    """Condition both arms on active represented choices and bound the update.

    The unmodeled other share is left unchanged by the downstream scaling rule.
    This is a scenario assumption about an altered roster, not new OBSV evidence.
    """
    treatment = impact.get("otherChoiceTreatment")
    if not isinstance(treatment, str) or not treatment.startswith(UNMODELED_OTHER_POLICY_PREFIX):
        raise ValueError("roster conditioning requires the unmodeled-other policy")
    keys = set(shares)
    if not active <= keys or "other" not in active or "abstention" not in active:
        raise ValueError("invalid active roster for impact conditioning")
    control, event = impact.get("controlVector"), impact.get("eventVector")
    if not isinstance(control, Mapping) or not isinstance(event, Mapping):
        # Mean mode conditions the weighted mean arms of the same paired sample.
        pairs = impact.get("pairedContrasts")
        if not isinstance(pairs, list) or not pairs:
            raise ValueError("roster conditioning requires paired control and event arms")
        weight = math.fsum(float(p["weight"]) for p in pairs)
        if weight <= 0:
            raise ValueError("paired response weights must be positive")
        control = {k: math.fsum(float(p["weight"]) * float(p["controlVector"][k]) for p in pairs) / weight for k in keys}
        event = {k: math.fsum(float(p["weight"]) * float(p["eventVector"][k]) for p in pairs) / weight for k in keys}
    if set(control) != keys or set(event) != keys:
        raise ValueError("paired response choices do not match the scenario")
    if any(not math.isfinite(float(arm[k])) or float(arm[k]) < 0 for arm in (control, event) for k in keys):
        raise ValueError("paired response contains invalid shares")
    if any(abs(float(arm["other"])) > 1e-10 for arm in (control, event)):
        raise ValueError("unmodeled other must have zero share in both source arms")
    represented = active - {"other"}
    totals = [math.fsum(float(arm[k]) for k in represented) for arm in (control, event)]
    if min(totals) <= 0:
        raise ValueError("paired response has no mass on the active represented roster")
    delta = {k: (float(event[k]) / totals[1] - float(control[k]) / totals[0])
             if k in represented else 0.0 for k in keys}
    # Remove floating point summation residue from one represented choice.
    pivot = max(represented, key=lambda k: (float(control[k]) / totals[0], k))
    delta[pivot] -= math.fsum(delta.values())
    population_scale = 1 - float(shares["other"])
    if not 0 <= population_scale <= 1:
        raise ValueError("invalid other share")
    bound = 1.0
    for k in represented:
        change = delta[k] * population_scale
        if change < 0:
            bound = min(bound, float(shares[k]) / -change)
        elif change > 0:
            bound = min(bound, (1 - float(shares[k])) / change)
    bound = max(0.0, bound)
    scale = bound * (1 - 1e-12) if bound < 1 else 1.0
    return {k: v * scale for k, v in delta.items()}, {
        "method": "condition_paired_arms_on_active_roster_v1",
        "excludedChoices": sorted(keys - active),
        "controlRetainedMass": totals[0],
        "eventRetainedMass": totals[1],
        "feasibilityScale": scale,
        "assumption": "Condition synthetic arms on active represented choices; other remains fixed.",
    }
