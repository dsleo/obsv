"""Generate immutable exploratory 2017 paths and compare counts in-sample."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import statistics
from datetime import date

from scripts.trajectories.event_demo import PARAMETER_PROFILE_PATH, run_demo
from scripts.trajectories.historical_selection import FOLLOW_UP, select_occurrences
from scripts.trajectories.ontology import EVENT_FAMILIES, PLANNED_SEQUENCE_FAMILIES

ROOT = Path(__file__).resolve().parents[2]
EVENTS_DIR = ROOT / "data/trajectories/historical/events"
START_YEAR = "2016-12-04"
END_YEAR = "2017-04-22"
WEEKS = 20
AGENT_PROPOSALS_PATH = EVENTS_DIR / "completion/agent-tuning-2026-12-16/historical-occurrence-proposals.json"


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def event_counts(run: dict) -> tuple[Counter, Counter]:
    by_type: Counter = Counter()
    by_scope: Counter = Counter()
    for week in run["weeksTrace"]:
        for field in ("planned", "sampled"):
            for event in week[field]:
                kind = event["type"]
                mode = "campaign_dependent" if field == "sampled" else "planned_sequence"
                by_type[(mode, kind)] += 1
                by_scope[mode] += 1
    return by_type, by_scope


def _type_profile(counts: Counter, declared_types: list[str], concentration: float) -> dict:
    observed = {kind: int(counts[kind]) for kind in declared_types}
    total = sum(observed.values())
    denominator = total + concentration * len(declared_types)
    posterior = {kind: observed[kind] + concentration for kind in declared_types}
    probabilities = {kind: posterior[kind] / denominator for kind in declared_types}
    return {
        "observedAnnotationCounts": observed,
        "selectedConcentrationPerType": concentration,
        "posteriorConcentrationParameters": posterior,
        "posteriorMeanProbabilities": probabilities,
        "empiricalFrequencies": {kind: (observed[kind] / total if total else 0.0) for kind in declared_types},
        "priorStrengthRetained": True,
    }


def _agent_proposal_profile(profile: dict, proposal_path: Path) -> tuple[dict, list[dict], list[dict]]:
    artifact = json.loads(proposal_path.read_text(encoding="utf-8"))
    in_window = [row for row in artifact["events"]
                 if row.get("campaignId") == "fr-presidential-2017"
                 and START_YEAR <= row.get("proposedDate", "") <= END_YEAR]
    eligible = [row for row in in_window if row.get("exploratoryReplayEligible") is True]
    excluded = [row for row in in_window if row.get("exploratoryReplayEligible") is not True]
    if len(eligible) != 47 or len(excluded) != 2:
        raise ValueError(f"expected 47 eligible and two excluded 2017-window proposals, got {len(eligible)} and {len(excluded)}")
    campaign_counts: Counter = Counter()
    arrival_counts: Counter = Counter()
    for row in eligible:
        kind = row.get("proposedEventType")
        if not isinstance(kind, str) or kind not in EVENT_FAMILIES:
            raise ValueError(f"eligible proposal has unknown event type: {row.get('occurrenceId')}")
        family = EVENT_FAMILIES[kind]
        if family in PLANNED_SEQUENCE_FAMILIES:
            if kind not in FOLLOW_UP:
                arrival_counts[kind] += 1
        else:
            campaign_counts[kind] += 1

    tuned = json.loads(json.dumps(profile))
    streams = tuned["rateAndTypeProfiles"]
    demo = tuned["demoConfiguration"]
    for key, counts, config_key in (("campaign_dependent", campaign_counts, "campaignDependent"),
                                    ("planned_sequence_arrivals", arrival_counts, "plannedSequenceArrivals")):
        stream = streams[key]
        rate = stream["rate"]
        total = sum(counts.values())
        window = WEEKS
        rate["observedAnnotationCount"] = total
        rate["windowWeeks"] = window
        rate["posteriorParameters"] = {"shape": total + 0.5, "rate": window, "scale": 1 / window}
        rate["posteriorMeanPerWeek"] = (total + 0.5) / window
        mix = stream["typeMix"]
        declared_types = list(mix["observedAnnotationCounts"])
        concentration = float(mix["selectedConcentrationPerType"])
        if set(counts) - set(declared_types):
            raise ValueError(f"agent proposals introduce unsupported types: {sorted(set(counts) - set(declared_types))}")
        mix.update(_type_profile(counts, declared_types, concentration))
        demo[config_key]["eventsPerWeek"] = rate["posteriorMeanPerWeek"]
        demo[config_key]["eventTypeProbabilities"] = mix["posteriorMeanProbabilities"]
    tuned["agentTuningSensitivity"] = {
        "status": "agent_tuned_in_sample_sensitivity",
        "artifactId": artifact.get("artifactId"),
        "eligibleOccurrenceCount": len(eligible),
        "excludedOccurrenceIds": [row.get("occurrenceId") for row in excluded],
        "rateFitEligible": False,
        "priorStrengthsRetained": {
            "campaignRatePrior": "Gamma(shape=0.5, rate=0) Jeffreys rate prior",
            "plannedArrivalRatePrior": "Gamma(shape=0.5, rate=0) Jeffreys rate prior",
            "campaignTypeDirichletConcentrationPerType": streams["campaign_dependent"]["typeMix"]["selectedConcentrationPerType"],
            "plannedTypeDirichletConcentrationPerType": streams["planned_sequence_arrivals"]["typeMix"]["selectedConcentrationPerType"],
        },
    }
    return tuned, eligible, excluded


def build_experiment(*, output: Path, paths: int = 100, seed: int = 2027,
                     parameter_mode: str = "posterior", parameter_source: str = "canonical") -> dict:
    if paths < 1:
        raise ValueError("paths must be positive")
    if parameter_mode not in {"posterior", "point"}:
        raise ValueError("parameter_mode must be posterior or point")
    if parameter_source not in {"canonical", "agent-proposals"}:
        raise ValueError("parameter_source must be canonical or agent-proposals")
    profile = json.loads(PARAMETER_PROFILE_PATH.read_text(encoding="utf-8"))
    proposal_rows = []
    excluded_rows = []
    if parameter_source == "agent-proposals":
        profile, proposal_rows, excluded_rows = _agent_proposal_profile(profile, AGENT_PROPOSALS_PATH)
        occurrences = proposal_rows
    else:
        occurrences = select_occurrences(
            EVENTS_DIR, "fr-presidential-2017",
            date.fromisoformat(START_YEAR),
            date.fromisoformat(END_YEAR),
            mode="development",
        )
    observed: Counter = Counter()
    observed_scope: Counter = Counter()
    for row in occurrences:
        if parameter_source == "agent-proposals":
            kind = row["proposedEventType"]
        else:
            kind = row["mapping"]["eventType"]
        mode = "planned_sequence" if EVENT_FAMILIES[kind] in PLANNED_SEQUENCE_FAMILIES else "campaign_dependent"
        observed[(mode, kind)] += 1
        observed_scope[mode] += 1

    # Create output only after inputs are validated and mark interrupted runs.
    output.mkdir(parents=True, exist_ok=False)
    marker = output / "INCOMPLETE.json"
    marker.write_text(json.dumps({"status": "incomplete_exploratory_path_run", "firstSeed": seed, "pathCount": paths}) + "\n", encoding="utf-8")
    simulated: list[Counter] = []
    simulated_scope: list[Counter] = []
    path_files = []
    for index in range(paths):
        path_seed = seed + index
        run = run_demo(profile, seed=path_seed, weeks=WEEKS, parameter_mode=parameter_mode)
        counts, scope_counts = event_counts(run)
        simulated.append(counts)
        simulated_scope.append(scope_counts)
        serialized = json.dumps(run, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        filename = f"path-{path_seed}.json"
        with (output / filename).open("xb") as handle:
            handle.write(serialized)
            handle.write(b"\n")
        path_files.append({
            "file": filename,
            "seed": path_seed,
            "sha256": sha256(serialized + b"\n").hexdigest(),
            "eventCount": sum(scope_counts.values()),
            "campaignDependentCount": scope_counts["campaign_dependent"],
            "plannedSequenceCount": scope_counts["planned_sequence"],
        })

    keys = sorted(set(observed) | {key for counts in simulated for key in counts})
    type_summary = []
    for mode, kind in keys:
        samples = [counts[(mode, kind)] for counts in simulated]
        type_summary.append({
            "generationMode": mode,
            "eventType": kind,
            "observedAnnotationCount": observed[(mode, kind)],
            "simulatedCountMean": statistics.fmean(samples),
            "simulatedCountP05": quantile(samples, .05),
            "simulatedCountP50": quantile(samples, .5),
            "simulatedCountP95": quantile(samples, .95),
            "fractionPathsAtLeastObservedCount": sum(value >= observed[(mode, kind)] for value in samples) / paths,
        })
    total_observed = len(occurrences)
    total_samples = [sum(counts.values()) for counts in simulated]
    scope_summary = {}
    for mode in ("campaign_dependent", "planned_sequence"):
        values = [counts[mode] for counts in simulated_scope]
        scope_summary[mode] = {
            "observedAnnotationCount": observed_scope[mode],
            "simulatedCountMean": statistics.fmean(values),
            "simulatedCountP05": quantile(values, .05),
            "simulatedCountP50": quantile(values, .5),
            "simulatedCountP95": quantile(values, .95),
            "fractionPathsAtLeastObservedCount": sum(v >= observed_scope[mode] for v in values) / paths,
        }

    summary = {
        "schemaVersion": 1,
        "status": "exploratory_in_sample_annotation_proxy_path_experiment",
        "label": "2017 annotation-proxy paths compared with the same 2017 annotations used for parameter fitting",
        "releaseReady": False,
        "analyticalReadiness": "not_established",
        "campaign": "fr-presidential-2017",
        "window": {"start": START_YEAR, "end": END_YEAR, "inclusiveDays": 140, "weeks": WEEKS},
        "simulation": {"pathCount": paths, "firstSeed": seed, "lastSeed": seed + paths - 1,
                       "parameterMode": parameter_mode, "parameterSource": parameter_source,
                       "pathGenerator": "event_demo.run_demo"},
        "provenance": {
            "fittedParameterProfile": str(PARAMETER_PROFILE_PATH.relative_to(ROOT)),
            "fittedParameterProfileSha256": digest(PARAMETER_PROFILE_PATH),
            "occurrenceAnnotations": "data/trajectories/historical/events/annotations/occurrences.json",
            "occurrenceAnnotationsSha256": digest(EVENTS_DIR / "annotations/occurrences.json"),
            "eventDemoSourceSha256": digest(ROOT / "scripts/trajectories/event_demo.py"),
            "experimentSourceSha256": digest(Path(__file__)),
            **({"agentOccurrenceProposals": str(AGENT_PROPOSALS_PATH.relative_to(ROOT)),
                "agentOccurrenceProposalsSha256": digest(AGENT_PROPOSALS_PATH),
                "agentExcludedOccurrenceIds": [row.get("occurrenceId") for row in excluded_rows]}
               if parameter_source == "agent-proposals" else {}),
        },
        "observedAnnotationCount": total_observed,
        "agentTuningSensitivity": profile.get("agentTuningSensitivity"),
        "simulatedTotalEventCount": {
            "observedAnnotationCount": total_observed,
            "simulatedMean": statistics.fmean(total_samples),
            "simulatedP05": quantile(total_samples, .05),
            "simulatedP50": quantile(total_samples, .5),
            "simulatedP95": quantile(total_samples, .95),
            "fractionPathsAtLeastObservedCount": sum(value >= total_observed for value in total_samples) / paths,
        },
        "scopeSummary": scope_summary,
        "perTypeSummary": type_summary,
        "paths": path_files,
        "limitations": [
            ("Agent-tuned parameter sensitivity and comparison use the same 47 eligible proposal rows; this is an in-sample tuning experiment, not a validated rate fit." if parameter_source == "agent-proposals" else "The fitted parameters and comparison observations use the same incomplete 2017 annotations; this is in-sample and is not a held-out score."),
            ("The 47 agent-eligible proposals are an incomplete, agent-coded subset; two Bayrou joint-announcement rows are excluded and no proposal is promoted to canonical annotation." if parameter_source == "agent-proposals" else "The 49 supported annotations are an incomplete lower bound, not a complete historical event census; zero-event weeks are not verified."),
            "Generated actors and scenarios are fictional demo choices. This experiment evaluates event counts and ontology types, not candidate-specific opinion changes.",
            "The profile's rates are annotation proxies. Requested events may be thinned by actor eligibility and state constraints before emission.",
            "No independent historical review or prospective election validation is established by this experiment.",
        ],
    }
    summary_bytes = json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")
    with (output / "summary.json").open("xb") as handle:
        handle.write(summary_bytes)
        handle.write(b"\n")
    marker.unlink()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new output directory; existing directories are never overwritten")
    parser.add_argument("--paths", type=int, default=100)
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument("--parameter-mode", choices=("posterior", "point"), default="posterior")
    parser.add_argument("--parameter-source", choices=("canonical", "agent-proposals"), default="canonical",
                        help="use the canonical fitted profile or an agent-coded proposal sensitivity")
    args = parser.parse_args()
    summary = build_experiment(output=args.output, paths=args.paths, seed=args.seed,
                               parameter_mode=args.parameter_mode, parameter_source=args.parameter_source)
    print(f"Wrote {summary['simulation']['pathCount']} immutable paths to {args.output}")
    print(f"Observed annotation count {summary['observedAnnotationCount']}; simulated median {summary['simulatedTotalEventCount']['simulatedP50']}")


if __name__ == "__main__":
    main()
