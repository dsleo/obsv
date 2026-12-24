"""Summarize deduplicated event-feed occurrences for a pooled rate prior."""
from __future__ import annotations

from collections import Counter
from datetime import date
import json
from pathlib import Path
import random
from statistics import mean, variance
from typing import Any, Mapping

from scripts.trajectories.event_priors import (
    EventGenerationMode, EventOccurrence, EventParameterScope, estimate_event_rates, _poisson,
)
from scripts.trajectories.occurrence_records import group_occurrences, identity_provenance, content_hash


def build_event_rate_report(
    snapshot: Mapping[str, Any], *, window_start: str, window_end: str,
    observation_policy: Mapping[str, Any] | None = None,
    predictive_replicates: int = 10000, seed: int = 778,
) -> dict[str, Any]:
    events = snapshot.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("snapshot must contain a non-empty events list")
    first_date, last_date = date.fromisoformat(window_start), date.fromisoformat(window_end)
    if last_date < first_date:
        raise ValueError("observation window must not be reversed")
    if observation_policy is not None and (
        observation_policy.get("schemaVersion") != 1
        or observation_policy.get("windowStart") != window_start
        or observation_policy.get("windowEnd") != window_end
        or observation_policy.get("identityPolicy") != "explicit-occurrence-or-singleton-row-v1"
    ):
        raise ValueError("observation policy must match exposure arguments and the implemented identity policy")
    groups, exclusions = group_occurrences(events)
    for row in events:
        if not first_date <= date.fromisoformat(row["occurredAt"][:10]) <= last_date:
            raise ValueError("snapshot event falls outside the declared observation window")
    occurrences: list[EventOccurrence] = []
    type_counts: Counter[str] = Counter()
    days = (last_date - first_date).days + 1
    weekly_counts = [0] * ((days + 6) // 7)
    for occurrence_id, rows in groups.items():
        category = rows[0]["category"]
        occurrences.append(EventOccurrence(
            occurrence_id, "observed_window", category, EventGenerationMode.UNCLASSIFIED,
        ))
        type_counts[category] += 1
        week = (date.fromisoformat(rows[0]["occurredAt"][:10]) - first_date).days // 7
        weekly_counts[week] += 1
    if not occurrences:
        raise ValueError("no usable occurrence proxies remain")
    campaign_weeks = days / 7
    model = estimate_event_rates(
        occurrences,
        campaign_weeks=campaign_weeks,
        event_types=tuple(sorted(type_counts)),
        scope=EventParameterScope.MIXED_FEED,
    )
    parameters = model.to_dict()
    parameters["eventRatePosterior"] = {
        "distribution": "Gamma",
        "shape": model.total_occurrences + 0.5,
        "rate": campaign_weeks,
        "meanEventsPerWeek": (model.total_occurrences + 0.5) / campaign_weeks,
        "prior": "Jeffreys shape 1/2; sampling uncertainty only, assumes a complete occurrence log",
    }
    parameters["typeMixPosterior"] = {
        "distribution": "Dirichlet",
        "concentrations": {kind: type_counts[kind] + 0.5 for kind in sorted(type_counts)},
        "prior": "Jeffreys 1/2 per observed type; unobserved event types require explicit inclusion",
    }
    diagnostics: dict[str, Any] = {
        "weeklyCounts": weekly_counts,
        "weeklyExposureDays": [min(7, days - 7 * week) for week in range(len(weekly_counts))],
        "note": "Check feed coverage and coding before attributing dispersion to political dynamics.",
    }
    # Compare like-for-like full weeks. A partial boundary week stays visible but
    # is not treated as a full exposure in the dispersion check.
    full_counts = weekly_counts[:days // 7]
    if len(full_counts) >= 2 and mean(full_counts) > 0:
        observed = variance(full_counts) / mean(full_counts)
        rng = random.Random(seed)
        extreme = 0
        if predictive_replicates < 1:
            raise ValueError("predictive_replicates must be positive")
        for _ in range(predictive_replicates):
            rate = rng.gammavariate(model.total_occurrences + 0.5, 1 / campaign_weeks)
            replica = [_poisson(rate, rng) for _ in full_counts]
            statistic = variance(replica) / mean(replica) if mean(replica) else 0.0
            extreme += statistic >= observed
        diagnostics.update({
            "fullWeekCount": len(full_counts), "varianceToMean": observed,
            "posteriorPredictiveUpperTail": extreme / predictive_replicates,
            "replicates": predictive_replicates, "seed": seed,
            "interpretation": "Model check, not a hypothesis-test p-value or a validated alternative model.",
        })
    return {
        "schemaVersion": 2,
        "status": "unaudited_feed_proxy_rate_not_political_incidence",
        "source": {
            "dataset": "data/generated/snapshot.json",
            "generatedAt": snapshot.get("generatedAt"),
            "dataHash": snapshot.get("dataHash"),
            "feedWindowStart": first_date.isoformat(),
            "feedWindowEnd": last_date.isoformat(),
            "windowBasis": "explicit inclusive exposure dates; collection completeness unverified",
            "observationPolicyHash": content_hash(observation_policy) if observation_policy is not None else None,
            "collectionProcess": "published public-news rows in the repository snapshot",
        },
        "identity": identity_provenance(groups, exclusions),
        "rawEventRows": len(events),
        "uniqueStoryCount": len({str(row.get("storyId") or row["id"]) for row in events}),
        "occurrenceCount": len(occurrences),
        "eventParameterScope": model.scope.value,
        "campaignWeeks": campaign_weeks,
        "eventsPerWeek": model.events_per_week,
        "eventTypeCounts": dict(sorted(type_counts.items())),
        "countDiagnostics": diagnostics,
        "parameters": parameters,
        "limitations": [
            "This is the observed feed's event rate, not the incidence of all politically relevant events.",
            "Event generation mode is unclassified; mixed_feed parameters cannot drive campaign-dependent event generation.",
            "Exposure is explicitly declared; collection completeness and editorial stability are unverified.",
            "The posterior quantifies Poisson/type-count uncertainty conditional on this log, not missing-event uncertainty.",
            "Raw snapshot categories still need a canonical ontology mapping before simulation use.",
        ],
    }


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    snapshot = json.loads((root / "data/generated/snapshot.json").read_text(encoding="utf-8"))
    policy = json.loads((root / "data/trajectories/feed-observation-policy.json").read_text(encoding="utf-8"))
    report = build_event_rate_report(snapshot, window_start=policy["windowStart"],
                                     window_end=policy["windowEnd"], observation_policy=policy)
    output = root / "data/trajectories/current-event-rate-pilot.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"{report['occurrenceCount']} occurrence proxies over {report['campaignWeeks']:.1f} weeks; "
        f"feed rate={report['eventsPerWeek']:.2f}/week; wrote {output.relative_to(root)}"
    )


if __name__ == "__main__":
    main()
