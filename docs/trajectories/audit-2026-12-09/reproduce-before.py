"""ARCHIVED: requires the pre-fix implementation hashes in evidence.json.

Read-only historical calibration audit; generated reports go to temporary files.

Run from any directory with Python 3.11+: python3 /path/to/this/reproduce.py
Use --output PATH to save JSON evidence. No canonical input/output is rewritten.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
EVENTS = ROOT / "data/trajectories/historical/events"
BENCH = EVENTS / "benchmark"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def crps_from_pmf(pmf, observed):
    cumulative = 0.0
    score = 0.0
    for k, probability in enumerate(pmf):
        cumulative += probability
        score += (cumulative - int(k >= observed)) ** 2
    return score


def poisson_pmf(mean, limit=300):
    import math
    probability = math.exp(-mean)
    values = [probability]
    for k in range(1, limit):
        probability *= mean / k
        values.append(probability)
    return values


def predictive_pmf(shape, exposure, limit=300):
    # Gamma(shape, rate=exposure) mixed with a one-week Poisson count.
    p = exposure / (exposure + 1)
    probability = p ** shape
    values = [probability]
    for k in range(1, limit):
        probability *= (shape + k - 1) / k * (1 - p)
        values.append(probability)
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    from scripts.trajectories import historical_parameter_fit as fit
    from scripts.trajectories import historical_count_fit as count
    from scripts.trajectories import historical_actor_state_eligibility as actor
    from scripts.trajectories import historical_trail_replay as replay
    from scripts.trajectories import historical_path_likelihood as likelihood
    from scripts.trajectories import build_france_2017_daily_counts as daily
    from scripts.trajectories import expand_historical_windows as expansion
    from scripts.trajectories import reconcile_election_wcep as reconcile
    from scripts.trajectories import event_demo as demo
    from scripts.trajectories.event_priors import SampledEventParameters
    from scripts.trajectories.ontology import CampaignState, apply_event, build_event
    from scripts.trajectories.sequential_events import simulate_campaign_week

    result = {"auditDate": "2026-12-09", "scope": "local working tree; not independent historical coding"}
    result["pythonVersion"] = sys.version
    from scripts.trajectories.historical_benchmark import check_bundle
    bundle = check_bundle()
    result["benchmarkCheck"] = {"counts": bundle["counts"], "readiness": bundle["readiness"]}
    result["gitHead"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    # Hash audited logic and inputs; HEAD alone does not identify this untracked prototype.
    paths = sorted((ROOT / "scripts/trajectories").glob("*.py"))
    paths += [EVENTS / "annotations/occurrences.json", EVENTS / "annotations/publisher-verifications.json",
              BENCH / "counting-policy-france-2017-20-week.json", BENCH / "france-2017-20-week-actor-exposure.json",
              BENCH / "france-2017-20-week-weekly-canonical-counts.csv",
              EVENTS / "france-candidates.jsonl"]
    result["inputSha256"] = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    original_hashes = {p: digest(p) for p in BENCH.iterdir() if p.is_file()}
    original_annotations = digest(EVENTS / "annotations/occurrences.json")
    rows = load(EVENTS / "annotations/occurrences.json")["occurrences"]
    result["allAnnotations"] = {
        "count": len(rows), "supported": sum(r["mapping"]["status"] == "supported" for r in rows),
        "independentPending": sum(r["review"].get("independentStatus") != "accepted" for r in rows),
    }
    result["windows"] = {}
    for year, ballot in ((2007, date(2007, 4, 22)), (2012, date(2012, 4, 22)),
                         (2017, date(2017, 4, 23)), (2022, date(2022, 4, 10))):
        end = date.fromordinal(ballot.toordinal() - 1)
        start = date.fromordinal(ballot.toordinal() - 140)
        selected = [r for r in rows if r["campaignId"] == f"fr-presidential-{year}"
                    and start.isoformat() <= r["occurred"]["startDate"] <= end.isoformat()]
        supported = [r for r in selected if r["mapping"]["status"] == "supported"]
        campaign = sum(r["mapping"]["generationMode"] == "campaign_dependent" for r in supported)
        followups = sum(r["mapping"]["eventType"] in fit.FOLLOW_UP for r in supported)
        planned = len(supported) - campaign - followups
        result["windows"][str(year)] = {
            "start": start.isoformat(), "end": end.isoformat(), "days": 140,
            "annotations": len(selected), "supported": len(supported), "campaign": campaign,
            "plannedArrivals": planned, "legalFollowups": followups,
            "positiveDays": len({r["occurred"]["startDate"] for r in supported}),
        }

    with tempfile.TemporaryDirectory(prefix="observatoire-historical-audit-") as temp:
        destination = Path(temp)
        bench = destination / "benchmark"
        bench.mkdir()
        for name in ("annotations", "campaigns.json"):
            (destination / name).symlink_to(EVENTS / name)
        for name in ("prepared-replay-inputs.jsonl", "france-2017-20-week-actor-exposure.json",
                     "wcep-2017-20-week-canonical-crosswalk.jsonl"):
            (bench / name).symlink_to(BENCH / name)
        fit.OUT = bench / "france-2017-20-week-fitted-parameters.json"
        parameters = fit.build_report()
        actor.OUT = bench / "france-2017-20-week-actor-state-eligibility.json"
        actors = actor.build_report()
        replay.OUT = destination
        replayed = replay.build_report()
        daily.BENCH = bench
        with redirect_stdout(io.StringIO()):
            daily.main()
        count.WEEKLY = bench / "france-2017-20-week-weekly-canonical-counts.csv"
        count.PARAMETERS = fit.OUT
        count.OUTPUT = bench / "france-2017-20-week-count-fit-diagnostic.json"
        counts = count.build_report()
        likelihood.BENCHMARK = bench
        likelihood.OUT = bench / "historical-2017-20-week-generator-likelihood.json"
        likelihood.build_report()
        expansion.BENCHMARK = bench
        expansion.build()
        reconcile.BENCHMARK = bench
        reconcile.main()
        generated = [p for p in bench.iterdir() if p.is_file() and not p.is_symlink()]
        result["regeneratedArtifacts"] = {
            p.name: {"matchesSavedBytes": p.read_bytes() == (BENCH / p.name).read_bytes(),
                     "sha256": digest(p)} for p in sorted(generated)
        }
        result["ruleReplay"] = {"accepted": len(replayed["trace"]),
                                "allAccepted": replayed["allRulesAccepted"]}
        result["actorAudit"] = actors["basis"]
        result["scores"] = {}
        for stream, data in counts["streams"].items():
            observed = data["observation"]["weeklyAnnotationCounts"]
            old = statistics.mean(crps_from_pmf(poisson_pmf(count.SCOPES[stream]["oldRate"]), y)
                                  for y in observed)
            new = statistics.mean(crps_from_pmf(predictive_pmf(sum(observed) - y + .5, 19), y)
                                  for y in observed)
            result["scores"][stream] = {
                "rebuiltMonteCarlo": data["leaveOneWeekOut"]["meanWeeklyCountCRPS"],
                "independentCdfSum": {"previousDemo": old, "posteriorRefit": new,
                                     "CRPSS": 1 - new / old},
            }
        result["profileMeans"] = {k: v["eventsPerWeek"] for k, v in parameters["demoConfiguration"].items()
                                  if "eventsPerWeek" in v}

        # Demonstrate that excluded review status is not respected by the fitter.
        altered = load(EVENTS / "annotations/occurrences.json")
        target = next(r for r in altered["occurrences"] if r["campaignId"] == "fr-presidential-2017"
                      and fit.START.isoformat() <= r["occurred"]["startDate"] <= fit.END.isoformat()
                      and r["mapping"]["generationMode"] == "campaign_dependent")
        target["review"]["status"] = "excluded"
        altered_events = destination / "altered"
        (altered_events / "annotations").mkdir(parents=True)
        (altered_events / "annotations/occurrences.json").write_text(json.dumps(altered))
        fit.EVENTS = altered_events
        altered_fit = fit.build_report()
        result["excludedReviewProbe"] = {
            "excludedOccurrenceId": target["occurrenceId"],
            "beforeCampaignCount": parameters["observation"]["campaignDependentAnnotations"],
            "afterCampaignCount": altered_fit["observation"]["campaignDependentAnnotations"],
            "expectedAfterExclusion": parameters["observation"]["campaignDependentAnnotations"] - 1,
        }
        target["review"]["status"] = "agent_checked"
        extra = json.loads(json.dumps(target))
        extra["occurrenceId"] = "audit:synthetic-extra-occurrence"
        altered["occurrences"].append(extra)
        (altered_events / "annotations/occurrences.json").write_text(json.dumps(altered))
        updated = fit.build_report()
        result["importTimeProfileProbe"] = {
            "newlyWrittenProfileCampaignRate": updated["demoConfiguration"]["campaignDependent"]["eventsPerWeek"],
            "alreadyImportedDemoCampaignRate": demo.run_demo()["parameters"]["campaignDependent"]["eventsPerWeek"],
            "basis": "Synthetic added row in temporary fixture; same import-before-build order as calibration runner",
        }

    state = CampaignState.initial({"ada": "active", "benoit": "active", "chloe": "standby"})
    demo_pairs = {(e.actors, e.targets) for e in demo._valid_events(state, 0)
                  if str(e.event_type) == "withdrawal_with_endorsement"}
    audit_pairs = actor._option_pairs("withdrawal_with_endorsement", state, set(state.candidates), "unused", [])
    result["optionBuilderDivergence"] = {
        "demoPairs": sorted(demo_pairs), "auditPairs": sorted(audit_pairs),
        "missingFromDemo": sorted(audit_pairs - demo_pairs),
    }
    endorsed = apply_event(state, build_event("endorsement", actors=("ada",), targets=("benoit",),
                           occurrence_id="prior", generation_key="prior", week_index=0))
    option = next(e for e in demo._valid_events(endorsed, 1) if str(e.event_type) == "withdrawal_with_endorsement")
    try:
        apply_event(endorsed, option)
        result["invalidOptionProbe"] = "unexpectedly accepted"
    except ValueError as exc:
        result["invalidOptionProbe"] = {"error": type(exc).__name__, "message": str(exc)}

    params = SampledEventParameters(demo.CAMPAIGN_PARAMETERS["eventsPerWeek"],
                                    demo.CAMPAIGN_PARAMETERS["eventTypeProbabilities"])
    failures = []
    requested = emitted = 0
    for seed in range(200):
        rng = random.Random(seed)
        current = state
        for week in range(20):
            try:
                outcome = simulate_campaign_week(current, params, demo._valid_events,
                    lambda _s, _k, choices, chooser: chooser.choice(list(choices)), rng, week_index=week)
                current = outcome.state
                requested += outcome.requested_count
                emitted += len(outcome.events)
            except ValueError as exc:
                failures.append({"seed": seed, "week": week, "error": str(exc)})
                break
    result["campaignSamplerStressProbe"] = {
        "seeds": 200, "weeksPerPath": 20, "parameters": "current posterior means",
        "fixture": "three fictional demo actors; campaign stream only; diagnostic, not history",
        "failedPaths": len(failures), "failures": failures,
        "successfulWeekRequests": requested, "successfulWeekEmissions": emitted,
    }
    # A missing output profile must not prevent a runner from generating that profile.
    probe = '''from pathlib import Path
original = Path.read_text
def read(self, *args, **kwargs):
    if self.name == "france-2017-20-week-fitted-parameters.json":
        raise FileNotFoundError("audit simulated missing generated profile")
    return original(self, *args, **kwargs)
Path.read_text = read
import scripts.trajectories.calibrate_france_2017
'''
    child = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, text=True, capture_output=True)
    result["cleanBuildImportProbe"] = {"exitCode": child.returncode, "stderr": child.stderr}
    result["canonicalArtifactsUnchanged"] = all(digest(p) == h for p, h in original_hashes.items())
    result["annotationsUnchanged"] = digest(EVENTS / "annotations/occurrences.json") == original_annotations
    if not result["canonicalArtifactsUnchanged"] or not result["annotationsUnchanged"]:
        raise RuntimeError("Audit changed original artifacts")
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
