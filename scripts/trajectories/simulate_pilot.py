"""Run a 500-path mechanics demonstration from the bundled snapshot inputs."""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import random
from statistics import mean, median
from typing import Any, Mapping, Sequence

from scripts.trajectories.event_priors import EventParameterScope, EventRateModel
from scripts.trajectories.trajectory_engine import simulate_one_path
from scripts.trajectories.occurrence_records import content_hash


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATHS = 500
DEFAULT_WEEKS = 20
DEFAULT_SEED = 20261206


def load_pilot_inputs(root: Path = ROOT) -> tuple[dict[str, float], EventRateModel, dict[str, tuple[dict[str, float], ...]], dict[str, Any]]:
    snapshot = json.loads((root / "data/generated/snapshot.json").read_text(encoding="utf-8"))
    event_rate_report = json.loads((root / "data/trajectories/current-event-rate-pilot.json").read_text(encoding="utf-8"))
    impact_grid = json.loads((root / "data/trajectories/obsv-impact-grid-exploratory.json").read_text(encoding="utf-8"))
    snapshot_hash = snapshot.get("dataHash")
    if not snapshot_hash or any(value != snapshot_hash for value in (
        event_rate_report.get("source", {}).get("dataHash"),
        impact_grid.get("source", {}).get("snapshotDataHash"),
    )):
        raise ValueError("snapshot, event-rate report, and impact grid must have matching source hashes")
    identity_hash = event_rate_report.get("identity", {}).get("groupingHash")
    if not identity_hash or identity_hash != impact_grid.get("identity", {}).get("groupingHash"):
        raise ValueError("event-rate report and impact grid must use identical occurrence grouping")
    policy_path = root / "data/trajectories/feed-observation-policy.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    if content_hash(policy) != event_rate_report.get("source", {}).get("observationPolicyHash"):
        raise ValueError("event-rate report is stale relative to the observation policy")
    model = EventRateModel.from_dict(event_rate_report["parameters"])
    if model.scope != EventParameterScope.MIXED_FEED:
        raise ValueError("the mechanics pilot requires the descriptive mixed-feed rate model")

    vectors: dict[str, tuple[dict[str, float], ...]] = {}
    for category, cell in impact_grid["cells"].items():
        rows = cell.get("occurrenceImpactVectors", [])
        vectors[category] = tuple(dict(row["delta"]) for row in rows)
    if not vectors or any(not rows for rows in vectors.values()):
        raise ValueError("impact grid must provide occurrence-level joint candidate vectors")
    if set(vectors) != set(model.event_types):
        raise ValueError("event-rate and impact-grid categories must match exactly")

    analyses_dir = root / "data/generated/analyses"
    events = sorted(snapshot.get("events", []), key=lambda row: row["occurredAt"], reverse=True)
    initial_shares = None
    baseline_source = None
    for event in events:
        path = analyses_dir / f"{event['id']}.json"
        if not path.exists():
            continue
        analysis = json.loads(path.read_text(encoding="utf-8"))
        contrast = analysis.get("contrasts", {}).get("global_1", {})
        levels = contrast.get("candidateLevels", {})
        if not levels:
            continue
        shares = {str(candidate): float(level["before"]) for candidate, level in levels.items()}
        if set(shares) != set(next(iter(vectors.values()))[0]):
            continue
        if any(not math.isfinite(value) or value < 0 for value in shares.values()):
            continue
        if not math.isclose(sum(shares.values()), 1.0, rel_tol=0.0, abs_tol=1e-8):
            continue
        initial_shares = shares
        baseline_source = {
            "eventId": event["id"],
            "eventDate": event["occurredAt"],
            "analysisFile": path.name,
            "evidenceGrade": contrast.get("evidenceGrade"),
            "matchedCount": contrast.get("matchedCount"),
            "sampledCount": contrast.get("sampledCount"),
            "baselineDefinition": "global_1 candidateLevels.before; poll re-anchored synthetic persona baseline",
            "analysisContentHash": content_hash(analysis),
        }
        break
    if initial_shares is None:
        raise ValueError("no latest global candidate baseline matches the impact grid")
    sources = {
        "snapshotGeneratedAt": snapshot.get("generatedAt"),
        "snapshotDataHash": snapshot.get("dataHash"),
        "eventRateStatus": event_rate_report["status"],
        "eventRateWindow": event_rate_report["source"],
        "impactGridStatus": impact_grid["status"],
        "impactGridSource": impact_grid["source"],
        "baseline": baseline_source,
        "inputContentHashes": {"eventRateReport": content_hash(event_rate_report),
                               "impactGrid": content_hash(impact_grid),
                               "snapshot": content_hash(snapshot), "observationPolicy": content_hash(policy)},
        "identity": event_rate_report["identity"],
        "countDiagnostics": event_rate_report.get("countDiagnostics"),
    }
    return initial_shares, model, vectors, sources


def run_pilot(
    *,
    path_count: int = DEFAULT_PATHS,
    weeks: int = DEFAULT_WEEKS,
    seed: int = DEFAULT_SEED,
    root: Path = ROOT,
) -> dict[str, Any]:
    if path_count < 1 or weeks < 1:
        raise ValueError("path_count and weeks must be positive")
    initial_shares, model, impact_vectors, sources = load_pilot_inputs(root)
    master_rng = random.Random(seed)
    paths: list[dict[str, Any]] = []
    for index in range(path_count):
        sampled_parameters = model.sample_parameters(master_rng)
        paths.append(simulate_one_path(
            initial_shares=initial_shares,
            sampled_events=sampled_parameters,
            impact_vectors=impact_vectors,
            weeks=weeks,
            seed=master_rng.randrange(0, 2**63),
        ))

    scenarios = ("no_effect", "permanent", "week_only")
    weekly_summary = {
        scenario: [
            {
                "week": week + 1,
                "shares": {
                    candidate: {
                        "mean": mean(path[scenario][week][candidate] for path in paths),
                        "p05": _quantile([path[scenario][week][candidate] for path in paths], 0.05),
                        "median": _quantile([path[scenario][week][candidate] for path in paths], 0.5),
                        "p95": _quantile([path[scenario][week][candidate] for path in paths], 0.95),
                    }
                    for candidate in initial_shares
                },
            }
            for week in range(weeks)
        ]
        for scenario in scenarios
    }
    event_category_counts: Counter[str] = Counter()
    final_paths = []
    for index, path in enumerate(paths):
        event_category_counts.update(path["eventsByCategory"])
        final_paths.append({
            "path": index,
            "eventCount": path["eventCount"],
            "eventsByWeek": path["eventsByWeek"],
            "eventsByCategory": path["eventsByCategory"],
            "permanentFinal": path["permanent"][-1],
            "weekOnlyFinal": path["week_only"][-1],
            "noEffectFinal": path["no_effect"][-1],
            "boundCorrections": path["boundCorrections"],
        })
    top_two = {
        scenario: {
            candidate: sum(candidate in _top_two(path[scenario][-1], exclude="abstention") for path in paths) / path_count
            for candidate in initial_shares if candidate != "abstention"
        }
        for scenario in scenarios
    }
    event_counts = [path["eventCount"] for path in paths]
    result = {
        "schemaVersion": 2,
        "status": "mechanics_demo_not_forecast",
        "forecastReady": False,
        "seed": seed,
        "pathCount": path_count,
        "weeks": weeks,
        "worldCount": 1,
        "parameterSampling": "one Gamma-Poisson event rate and one Dirichlet type mix drawn and held fixed per path",
        "opinionSensitivityCases": {
            "no_effect": "unchanged initial baseline; identical horizon; no opinion shocks",
            "permanent": "scale=1; each sampled global candidate shift enters persistent base",
            "week_only": "scale=1; each sampled global candidate shift expires before the following week",
        },
        "initialShares": initial_shares,
        "sources": sources,
        "limitations": [
            "Exploratory mechanics run; no calibration or forecast claim.",
            "Event counts describe the repository's published feed window, not complete political news incidence.",
            "Impact vectors are unvalidated LLM-generated global persona hypotheses; resampling is between-story variation only.",
            "Raw snapshot categories are sampled without ballot-state transitions; candidate lineup stays fixed in this run.",
            "Memory cases are assumptions, not upper/lower bounds on outcomes: signed shocks and clipping can reverse their order.",
            "No poll-observation updates are applied during the simulated horizon.",
            "Singleton feed rows remain unaudited occurrence proxies; repeated uncoded story groups are excluded.",
        ],
        "eventCountSummary": {
            "meanPerPath": mean(event_counts),
            "medianPerPath": median(event_counts),
            "p05PerPath": _quantile(event_counts, 0.05),
            "p95PerPath": _quantile(event_counts, 0.95),
            "meanPerWeek": sum(event_counts) / (path_count * weeks),
            "typeCounts": dict(sorted(event_category_counts.items())),
        },
        "topTwoFrequencies": top_two,
        "weeklySummary": weekly_summary,
        "pathFinals": final_paths,
        "illustrativePaths": [
            {
                "path": index,
                "eventsByWeek": paths[index]["eventsByWeek"],
                "eventsByCategory": paths[index]["eventsByCategory"],
                "permanent": paths[index]["permanent"],
                "weekOnly": paths[index]["week_only"],
                "noEffect": paths[index]["no_effect"],
            }
            for index in range(min(3, path_count))
        ],
    }
    # Diagnose the stored assumptions; do not tune decay or bounds to hide drift.
    denominator = model.total_occurrences + len(model.event_types) / 2
    mean_event_delta = {
        candidate: sum(
            (model.event_type_counts.get(kind, 0) + 0.5) / denominator
            * mean(vector[candidate] for vector in impact_vectors[kind])
            for kind in model.event_types
        ) for candidate in initial_shares
    }
    rate_mean = (model.total_occurrences + 0.5) / model.campaign_weeks
    result["realismDiagnostics"] = {
        "expectedWeeklyDeltaBeforeClipping": {key: value * rate_mean for key, value in mean_event_delta.items()},
        "categoryMeanAbstentionDeltas": {
            kind: mean(vector["abstention"] for vector in vectors)
            for kind, vectors in impact_vectors.items()
        } if "abstention" in initial_shares else {},
        "boundCorrections": {
            scenario: {
                key: (max(path["boundCorrections"][scenario][key] for path in paths)
                      if key == "max_component_correction"
                      else sum(path["boundCorrections"][scenario][key] for path in paths))
                for key in ("base_corrections", "reported_corrections", "max_component_correction")
            } for scenario in ("permanent", "week_only")
        },
        "interpretation": "Structural diagnostics only; no causal validation and no post-hoc centering or decay tuning.",
    }
    if "abstention" in initial_shares:
        all_positive = all(value > 0 for value in result["realismDiagnostics"]["categoryMeanAbstentionDeltas"].values())
        result["realismDiagnostics"]["allCategoryMeansIncreaseAbstention"] = all_positive
        result["realismDiagnostics"]["abstentionMeans"] = {
            "initial": initial_shares["abstention"],
            **{scenario: weekly_summary[scenario][-1]["shares"]["abstention"]["mean"] for scenario in scenarios},
        }
        result["realismDiagnostics"]["warning"] = (
            "Every category mean increases abstention. Repeated additive shocks create systematic drift; "
            "permanent outputs fail a campaign-realism check and remain stress-test results."
            if all_positive else "Impact outputs remain unvalidated; absence of this drift flag is not validation."
        )
    return result


def main() -> None:
    result = run_pilot()
    output = ROOT / "data/trajectories/pilot-simulation-run.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {output.relative_to(ROOT)}: {result['pathCount']} paths × {result['weeks']} weeks; "
        f"mean={result['eventCountSummary']['meanPerWeek']:.2f} events/week"
    )


def _top_two(shares: Mapping[str, float], *, exclude: str) -> set[str]:
    return set(sorted((choice for choice in shares if choice != exclude), key=shares.get, reverse=True)[:2])


def _quantile(values: Sequence[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


if __name__ == "__main__":
    main()
