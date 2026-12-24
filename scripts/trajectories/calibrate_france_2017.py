"""Rebuild or check the complete provisional calibration dependency graph."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile

from scripts.trajectories import build_france_2017_daily_counts as daily
from scripts.trajectories import historical_parameter_fit as fitting
from scripts.trajectories import historical_count_fit as counts
from scripts.trajectories import historical_actor_state_eligibility as actors
from scripts.trajectories import historical_trail_replay as replay
from scripts.trajectories import historical_path_likelihood as likelihood
from scripts.trajectories import historical_emission_diagnostic as emissions
from scripts.trajectories import expand_historical_windows as expansion
from scripts.trajectories import reconcile_election_wcep as reconciliation
from scripts.trajectories import historical_sparse_count_comparison as sparse_counts

ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
MANIFEST = "france-2017-calibration-run.json"
CODE_DEPENDENCIES = (
    "build_france_2017_daily_counts.py",
    "calibrate_france_2017.py",
    "campaign_options.py",
    "event_demo.py",
    "event_priors.py",
    "event_threads.py",
    "expand_historical_windows.py",
    "historical_actor_state_eligibility.py",
    "historical_benchmark.py",
    "historical_count_fit.py",
    "historical_emission_diagnostic.py",
    "historical_enrichment.py",
    "historical_events.py",
    "historical_parameter_fit.py",
    "historical_path_likelihood.py",
    "historical_selection.py",
    "historical_sparse_count_comparison.py",
    "historical_trail_replay.py",
    "ontology.py",
    "path_simulation.py",
    "reconcile_election_wcep.py",
    "scheduled_sequences.py",
    "sequential_events.py",
    "sparse_count_model.py",
)
INPUTS = (
    "annotations/occurrences.json", "annotations/actors.json", "annotations/publisher-verifications.json",
    "annotations/adjudications.json", "campaigns.json", "evaluation-policy.json", "source-panel.json",
    "manifest.json", "source-probes.json", "enrichment-manifest.json", "france-candidates.jsonl",
    "global-context.jsonl.gz", "bnf-source-catalogue.jsonl.gz", "gdelt-candidate-actor-clusters-2017-window.jsonl",
    "benchmark/observation-protocol-v2.json",
    "benchmark/counting-policy-france-2017-20-week.json", "benchmark/counting-policy-presidential-20-week-v2.json",
    "benchmark/wcep-summary-review-decisions-v2.json", "benchmark/wcep-2017-20-week-canonical-crosswalk.jsonl",
    "benchmark/france-2017-20-week-actor-exposure.json",
)


def digest(path):
    value = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def fingerprints(events):
    code_root = Path(__file__).parent
    return {
        "inputs": {name: digest(events / name) for name in INPUTS},
        "code": {name: digest(code_root / name) for name in CODE_DEPENDENCIES},
    }


def check_calibration(events=EVENTS, output_dir=None):
    output_dir = output_dir or events / "benchmark"
    manifest = json.loads((output_dir / MANIFEST).read_text())
    current = fingerprints(events)
    for group in ("inputs", "code"):
        if manifest[group] != current[group]:
            raise ValueError(f"Stale calibration {group}; rebuild with data:calibrate-france-2017")
    for name, expected in manifest["outputs"].items():
        if digest(output_dir / name) != expected:
            raise ValueError(f"Stale calibration output: {name}")
    return manifest


def run_calibration(events=EVENTS, output_dir=None, *, mode="development", panel=None,
                    emission_replicates=emissions.REPLICATES):
    events = Path(events)
    output_dir = Path(output_dir) if output_dir else events / "benchmark"
    output_dir.mkdir(parents=True, exist_ok=True)
    before = fingerprints(events)
    with tempfile.TemporaryDirectory(prefix="calibration-", dir=output_dir.parent) as temp:
        stage = Path(temp)
        with redirect_stdout(io.StringIO()):
            daily.main(events=events, benchmark=stage)
        if panel is not None:
            (stage / "independent-count-panel.snapshot.json").write_text(json.dumps(panel, ensure_ascii=False, indent=2) + "\n")
        parameters = fitting.build_report(events=events, output=stage / fitting.OUT.name, mode=mode, panel=panel)
        count_report = counts.build_report(parameters=parameters,
            weekly=stage / counts.WEEKLY.name, output=stage / counts.OUTPUT.name)
        sparse_counts.build_report(parameters=parameters, weekly=stage / counts.WEEKLY.name,
            output=stage / sparse_counts.OUT.name, rollout_replicates=emission_replicates)
        actor_report = actors.build_report(events=events, benchmark=events / "benchmark",
            parameters=parameters, output=stage / actors.OUT.name)
        replay_report = replay.build_report(events=events, benchmark=stage, parameters=parameters)
        likelihood.build_report(events=events, benchmark=stage, parameters=parameters, output=stage / likelihood.OUT.name)
        emitted = emissions.build_report(events=events, parameters=parameters,
            output=stage / "france-2017-20-week-emission-diagnostic.json", replicates=emission_replicates)
        expansion.build(events=events, benchmark=stage)
        reconciliation.main(events=events, benchmark=stage)
        selected_ids = parameters["selectedOccurrenceIds"]
        for name in ("france-2017-20-week-daily-canonical-counts.manifest.json", actors.OUT.name, counts.OUTPUT.name, sparse_counts.OUT.name):
            artifact = json.loads((stage / name).read_text())
            if artifact["selectedOccurrenceIds"] != selected_ids:
                raise ValueError(f"Selection differs across derived artifacts: {name}")
        if before != fingerprints(events):
            raise ValueError("Calibration inputs changed during rebuild")
        status = ["# Current historical calibration status", "", "Generated by `npm run data:calibrate-france-2017`.", "",
                  "**Development annotation calibration; historically validated: false.**", "",
                  "Default demo: Gamma rate and Dirichlet type draws once per stream per full path; explicit point mode retains mean parameters for comparisons. Legal transitions retain exploratory point assumptions.", "",
                  f"Canonical 2017 window: {len(selected_ids)} supported occurrences; oracle replay {len(replay_report['trace'])}/{len(selected_ids)}.",
                  f"Shared-builder actor eligibility: {actor_report['basis']['eventsWithPositiveTypeSupportAndExactActorTargetOption']}/{actor_report['basis']['historicalCampaignEventsChecked']}.", "",
                  "| Stream | Annotation proxy/week | Old CRPS | Posterior refit CRPS | CRPSS |", "| --- | ---: | ---: | ---: | ---: |"]
        for name, data in count_report["streams"].items():
            score = data["leaveOneWeekOut"]
            status.append(f"| {name} | {data['updatedDemoParameters']['eventsPerWeek']:.3f} | {score['meanWeeklyCountCRPS']['previousDemo']:.6f} | {score['meanWeeklyCountCRPS']['posteriorRefit']:.6f} | {score['countCRPSSkillVsPreviousDemo']:.6f} |")
        status += ["", "CRPS above scores the unconstrained annotation-count baseline using deterministic CDF sums; it does not score state-thinned emissions.",
                   "", f"The separate executable campaign diagnostic completed {emitted['replicatesPerModel']} paths per model with {emitted['failedPaths']} failures. Its roster/opportunities are retrospective and its annotation comparison is in sample.",
                   "", "Independent source review, complete observation coverage, legal population exposure and held-out campaign validation remain pending.",
                   "", "The two 2022 France 2 interview fixtures map to campaign_interview; they remain pending independent occurrence review. Calendar milestones excluded by policy are not ontology gaps."]
        status += ["", "Option 1 is an opt-in sparse count-regression experiment; the default remains the Gamma–Poisson baseline. See [chronological comparison](france-2017-option1-comparison.md). These scores use only earlier annotation weeks and are separate from the leave-one-week-out scores above."]
        (stage / "calibration-status.md").write_text("\n".join(status) + "\n")
        manifest = {"schemaVersion": 1, "status": "provisional_annotation_calibration_rebuilt",
            "fitMode": mode, "historicallyValidated": False, "heldOutCampaigns": [],
            "selectedOccurrenceIds": selected_ids, **before,
            "settings": {"countSeed": counts.SEED, "replicatesPerCountHoldout": counts.REPLICATES_PER_HOLDOUT,
                         "fullCountPathReplicates": counts.FULL_PATH_REPLICATES, "emissionReplicatesPerModel": emission_replicates,
                         "option1FirstForecastWeek": sparse_counts.FIRST_FORECAST_WEEK,
                         "option1PriorScale": sparse_counts.PRIOR_SD, "option1SlopeGrid": list(sparse_counts.SLOPE_GRID),
                         "option1RolloutReplicatesPerModel": emission_replicates},
            "outputs": {p.name: digest(p) for p in sorted(stage.iterdir()) if p.is_file()},
            "sourceEvidence": "Structured input snapshots pinned; original publisher content and independent review are not certified by these hashes",
            "rawArchiveRequirement": "Exact acquisition replay requires separately retained raw caches and receipts; no new network retrieval in calibration"}
        for path in stage.iterdir():
            path.replace(output_dir / path.name)
        (output_dir / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return check_calibration(events, output_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, default=EVENTS)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--check", action="store_true", help="Read-only input/code/output freshness verification")
    parser.add_argument("--mode", choices=("development", "validated_counts"), default="development")
    parser.add_argument("--panel", type=Path, help="Independent complete daily count panel required for validated_counts")
    args = parser.parse_args()
    panel = json.loads(args.panel.read_text()) if args.panel else None
    result = (check_calibration(args.events, args.output_dir) if args.check else
              run_calibration(args.events, args.output_dir, mode=args.mode, panel=panel))
    print(json.dumps({"status": result["status"], "fitMode": result["fitMode"],
        "historicallyValidated": result["historicallyValidated"],
        "selectedOccurrences": len(result["selectedOccurrenceIds"]), "outputsChecked": len(result["outputs"])}, indent=2))


if __name__ == "__main__":
    main()
