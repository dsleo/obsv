"""Chronological Option-1 comparison on incomplete 2017 annotation counts.

Primary scores are deterministic, expanding-window, next-week count forecasts.
Constrained rollouts separately exercise existing participant/thread mechanisms
with fictional actors; those rollouts do not validate historical incidence.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import random
import statistics
import tempfile

from scripts.trajectories import build_france_2017_daily_counts as daily
from scripts.trajectories import historical_parameter_fit as parameter_fit
from scripts.trajectories.event_demo import _event_record, _valid_events
from scripts.trajectories.event_priors import EventParameterScope, EventRateModel, SampledEventParameters
from scripts.trajectories.event_threads import ThreadedCampaignState
from scripts.trajectories.historical_count_fit import (
    SCOPES, WEEKLY, _cdf_crps, _crps, _predictive_pmf, _read_weekly,
)
from scripts.trajectories.historical_selection import PLANNED_TYPES
from scripts.trajectories.ontology import CampaignState
from scripts.trajectories.path_simulation import simulate_week_with_planned_events
from scripts.trajectories.scheduled_sequences import LegalStageTransitions, simulate_exogenous_schedule
from scripts.trajectories.sparse_count_model import (
    MODEL_FEATURES, PRIOR_SD, SLOPE_GRID, fit_prefix, weekly_features,
)


ROOT = Path(__file__).resolve().parents[2]
EVENTS = ROOT / "data/trajectories/historical/events"
OUT = EVENTS / "benchmark/france-2017-option1-comparison.json"
REPORT_NAME = "france-2017-option1-comparison.md"
FIRST_FORECAST_WEEK = 8
ROLLOUT_REPLICATES = 64
SEED = 20261210
STREAMS = tuple(SCOPES)


def _scores(pmf, observed):
    probability = pmf[observed] if observed < len(pmf) else 0.
    if probability <= 0:
        raise ValueError("Predictive log score has zero probability at the observation")
    return {"crps": _cdf_crps(pmf, observed), "negativeLogScore": -math.log(probability),
            "zeroBrier": (pmf[0] - int(observed == 0)) ** 2}


def _average_scores(records):
    return {key: statistics.mean(r[key] for r in records) for key in records[0]}


def _rollout(posteriors, type_models, legal_configuration, prefix, *, seed, end_week=20):
    """Draw coefficients/rates/mixes once; feed emitted history back each week."""
    rng = random.Random(seed)
    draws = {name: model.sample_parameters(rng) for name, model in posteriors.items()}
    mixes = {}
    for name, model in type_models.items():
        weights = {k: rng.gammavariate(alpha, 1.)
                   for k, alpha in model.type_posterior_concentrations.items()}
        mixes[name] = {k: value / sum(weights.values()) for k, value in weights.items()}
    legal = LegalStageTransitions(
        opened_to_investigation=legal_configuration["openedToInvestigation"],
        opened_to_decision=legal_configuration["openedToDecision"],
        investigation_to_decision=legal_configuration["investigationToDecision"],
        investigation_to_charge=legal_configuration["investigationToCharge"],
        charged_to_decision=legal_configuration["chargedToDecision"],
        decision_to_appeal=legal_configuration["decisionToAppeal"],
        evidence="retained_exploratory_legal_point_parameters",
        basis="Existing 2017 demo parameters retained for fictional wiring checks, not held-out legal forecasts",
    )
    state = ThreadedCampaignState(CampaignState.initial({
        "candidate_1": "active", "candidate_2": "active", "candidate_3": "standby",
    }))
    history = {name: list(counts) for name, counts in prefix.items()}
    if len({len(v) for v in history.values()}) != 1:
        raise ValueError("Arrival histories must align")
    trace = []
    for week in range(len(history[STREAMS[0]]), end_week):
        parameters = {}
        rates = {}
        # Both means use only preceding weeks, never this week's other stream.
        for name, other in (STREAMS, STREAMS[::-1]):
            features = weekly_features(history[name], history[other], week)
            rates[name] = draws[name].mean(features)
            parameters[name] = SampledEventParameters(rates[name], mixes[name], SCOPES[name]["scope"])
        schedule = simulate_exogenous_schedule(state, parameters[STREAMS[1]], legal, rng,
            weeks=1, start_week=week, path_id=f"option1-check-{seed}",
            select_legal_actor=lambda current, chooser: chooser.choice(sorted(current.candidates)))
        due = schedule.events_for_week(week)
        outcome = simulate_week_with_planned_events(state, due, (week,) * len(due),
            parameters[STREAMS[0]], _valid_events,
            lambda _state, _kind, choices, chooser: chooser.choice(list(choices)), rng, week_index=week)
        state = outcome.state
        arrivals = sum(str(item.event.event_type) in PLANNED_TYPES for item in due)
        history[STREAMS[0]].append(len(outcome.sampled.events))
        history[STREAMS[1]].append(arrivals)
        trace.append({"weekIndex": week, "arrivalMeans": rates,
            "campaignSampling": outcome.sampled.diagnostics(), "plannedArrivals": arrivals,
            "legalFollowups": len(due) - arrivals,
            "events": [_event_record(item.event, "planned_sequence", order) for order, item in enumerate(due)]
                      + [_event_record(event, "campaign_dependent", len(due) + order)
                         for order, event in enumerate(outcome.sampled.events)]})
    return {"seed": seed, "parameterDraws": {name: {
                "baselineRate": draw.baseline_rate,
                "coefficients": dict(zip(draw.feature_names, draw.coefficients)),
                "typeProbabilities": mixes[name]} for name, draw in draws.items()},
            "weekly": trace}


def _rollout_report(totals, scope_data, parameters, replicates):
    if type(replicates) is not int or replicates < 2:
        raise ValueError("At least two rollout replicates are required")
    origin = FIRST_FORECAST_WEEK
    prefix = {k: v[:origin] for k, v in totals.items()}
    type_models = {}
    for name in STREAMS:
        data = scope_data[name]
        counts = Counter()
        for week in data["counts"][:origin]:
            counts.update(week)
        config_key = "campaignDependent" if name == STREAMS[0] else "plannedSequenceArrivals"
        # Shared existing type priors are retained, not reselected by this experiment.
        alpha = parameters["demoConfiguration"][config_key]["typePriorConcentrationPerType"]
        type_models[name] = EventRateModel(origin, sum(counts.values()), dict(counts),
            tuple(data["types"]), SCOPES[name]["scope"], alpha)
    results = {}
    for model in ("baseline", "option1"):
        posteriors = {name: fit_prefix(totals[name], totals[other], origin, model=model)
                      for name, other in (STREAMS, STREAMS[::-1])}
        emitted = [[] for _ in range(20 - origin)]
        requested = [[] for _ in emitted]
        diagnostics = Counter()
        failures = []
        example = None
        for seed in range(SEED, SEED + replicates):
            try:
                path = _rollout(posteriors, type_models, parameters["demoConfiguration"]["legalTransitions"],
                                prefix, seed=seed)
            except (ValueError, OverflowError) as error:
                # Never replace a failed/unstable draw or score survivors as if complete.
                failures.append({"seed": seed, "error": str(error)})
                continue
            if example is None:
                example = path
            for index, week in enumerate(path["weekly"]):
                diagnostics.update(week["campaignSampling"])
                emitted[index].append(week["campaignSampling"]["emitted"])
                requested[index].append(week["campaignSampling"]["requested"])
        observed = totals[STREAMS[0]][origin:]
        results[model] = {"attemptedPaths": replicates, "failedPaths": failures,
            "completedPaths": replicates - len(failures), "samplingTotals": dict(diagnostics),
            "meanEmittedCampaignEventsPerPath": sum(map(sum, emitted)) / replicates if not failures else None,
            "meanWeeklyCampaignEmittedCRPS": statistics.mean(_crps(v, y) for v, y in zip(emitted, observed)) if not failures else None,
            "meanWeeklyCampaignRequestedCRPS": statistics.mean(_crps(v, y) for v, y in zip(requested, observed)) if not failures else None,
            "examplePath": example}
    return {"status": "fictional_state_conditional_count_history_wiring_and_stress_check",
        "forecastOriginWeekIndex": origin, "horizonWeeks": 20 - origin, "seedBase": SEED,
        "parameterDrawUnit": "One coefficient vector, baseline rate and Dirichlet type mix per stream per whole path",
        "historyUpdate": "Use emitted campaign events and planned new arrivals; exclude legal follow-ups",
        "scoreScope": "Campaign emissions versus incomplete annotations, with fictional actor state; descriptive only",
        "limitations": ["Fictional placeholder roster and demo opportunities, not reconstructed historical state",
                        "Legal point probabilities retained from the full-window calibration; not an out-of-sample legal evaluation",
                        "Existing type-prior concentrations retained; type forecasting is not evaluated here",
                        "Annotations used as request-rate proxies; validity thinning changes emitted distributions",
                        "No known fixture migration or new participant preference model in this experiment"],
        "models": results}


def build_report(*, weekly=WEEKLY, parameters, output=OUT, rollout_replicates=ROLLOUT_REPLICATES):
    rows, scope_data, followups = _read_weekly(Path(weekly))
    totals = {name: [sum(week.values()) for week in data["counts"]]
              for name, data in scope_data.items()}
    records = {name: {model: [] for model in (*MODEL_FEATURES, "baseline_all_prefix")}
               for name in STREAMS}
    folds = []
    for cutoff in range(FIRST_FORECAST_WEEK, len(rows)):
        fold = {"forecastWeekIndex": cutoff, "weekStart": rows[cutoff]["week_start"],
                "trainingTargetWeekIndices": list(range(1, cutoff)), "streams": {}}
        for name, other in (STREAMS, STREAMS[::-1]):
            features = weekly_features(totals[name], totals[other], cutoff)
            observed = totals[name][cutoff]
            forecasts = {}
            for model in (*MODEL_FEATURES, "baseline_all_prefix"):
                if model == "baseline_all_prefix":
                    pmf = _predictive_pmf(sum(totals[name][:cutoff]) + .5, cutoff, limit=512)
                    mean = (sum(totals[name][:cutoff]) + .5) / cutoff
                else:
                    posterior = fit_prefix(totals[name], totals[other], cutoff, model=model)
                    pmf = posterior.predictive_pmf(features)
                    mean = posterior.predictive_mean(features)
                score = _scores(pmf, observed)
                records[name][model].append(score)
                forecasts[model] = {"mean": mean, "probabilityZero": pmf[0],
                    "probabilityOne": pmf[1], "probabilityTwo": pmf[2],
                    "probabilityThreeOrMore": max(0., 1 - sum(pmf[:3])), "scores": score}
            fold["streams"][name] = {"observedAnnotationCount": observed,
                "featuresFromEarlierWeeks": features, "forecasts": forecasts}
        folds.append(fold)
    summaries = {name: {model: _average_scores(scores) for model, scores in models.items()}
                 for name, models in records.items()}
    comparisons = {}
    for name, scores in summaries.items():
        comparisons[name] = {"crpsSkillVsMatchedBaseline": 1 - scores["option1"]["crps"] / scores["baseline"]["crps"],
            "crpsSkillVsOperationalBaseline": 1 - scores["option1"]["crps"] / scores["baseline_all_prefix"]["crps"],
            "crpsSkillVsCalendarOnly": 1 - scores["option1"]["crps"] / scores["calendar_only"]["crps"],
            "weeksWithLowerCRPSThanMatchedBaseline": sum(a["crps"] < b["crps"] for a, b in zip(
                records[name]["option1"], records[name]["baseline"]))}
    # Predeclared sensitivity checks; never select a scale from these scores.
    sensitivity = {}
    for prior_sd in (.2, .5):
        sensitivity[str(prior_sd)] = {}
        for name, other in (STREAMS, STREAMS[::-1]):
            scores = []
            for cutoff in range(FIRST_FORECAST_WEEK, len(rows)):
                posterior = fit_prefix(totals[name], totals[other], cutoff, prior_sd=prior_sd)
                scores.append(_scores(posterior.predictive_pmf(weekly_features(totals[name], totals[other], cutoff)),
                                      totals[name][cutoff]))
            sensitivity[str(prior_sd)][name] = _average_scores(scores)
    report = {"schemaVersion": 1, "status": "exploratory_chronological_annotation_count_comparison",
        "historicallyValidated": False, "recommendedDefault": "baseline",
        "promotionReason": "One incomplete development campaign cannot establish historical or cross-campaign validity",
        "selectedOccurrenceIds": parameters["selectedOccurrenceIds"],
        "data": {"campaignId": "fr-presidential-2017", "weeks": len(rows),
            "annotationCounts": {name: sum(values) for name, values in totals.items()},
            "legalFollowupsExcluded": followups,
            "coverageStatuses": sorted({r["coverage_status"] for r in rows}),
            "target": "Counts of collected supported annotations, not complete event incidence",
            "zeroInterpretation": "Zero collected annotations; never certified as a true event-free week"},
        "evaluation": {"method": "Expanding-window next-week prediction; no shuffled or leave-future-in training",
            "firstForecastWeekIndex": FIRST_FORECAST_WEEK, "lastForecastWeekIndex": 19,
            "scoredWeeksPerStream": len(folds), "heldOutCampaigns": [],
            "training": "Condition on week zero; fit likelihood targets weeks 1 through forecastWeekIndex-1",
            "operationalBaseline": "baseline_all_prefix uses every preceding week, including week zero, with Gamma(N+0.5, rate=W)",
            "matchedBaseline": "baseline uses identical training targets to regressions, with the same Jeffreys rate prior",
            "metrics": "Discrete CRPS, negative log predictive probability, Brier score for zero; lower is better",
            "hyperparameterSelection": "None on scored weeks; primary scale/grid/features/origin fixed before running",
            "asOfLimit": "Count chronology only: first-known timestamps and independent source coverage remain unverified",
            "dependence": "The 12 scored weeks are within one campaign, not 12 independent elections"},
        "model": {"likelihood": "N_w | lambda,beta ~ Poisson(lambda * exp(x_w beta))",
            "ratePrior": "p(lambda) proportional to lambda^(-1/2), conditional on each slope vector",
            "conditionalRatePosterior": "Gamma(sum(training counts)+0.5, rate=sum(exp(x_w beta)))",
            "slopePrior": "Independent finite masses proportional to exp(-beta^2/(2*s^2)); not a continuous Gaussian",
            "slopeGrid": list(SLOPE_GRID), "primaryPriorScale": PRIOR_SD,
            "features": {"calendar": "(week_index-9.5)/10 for the fixed 20-week window",
                         "recent_own": "log(1 + mean of own preceding up-to-four weekly counts))",
                         "previous_other": "log(1 + other arrival family's previous-week count))"},
            "inference": "Exact enumeration of the declared finite slope model and analytic rate integration",
            "fitSummaries": {name: fit_prefix(totals[name], totals[other], len(rows)).summary()
                             for name, other in (STREAMS, STREAMS[::-1])}},
        "scores": summaries, "comparisons": comparisons,
        "priorSensitivityNotForSelection": sensitivity, "folds": folds,
        "rollouts": _rollout_report(totals, scope_data, parameters, rollout_replicates),
        "provenance": {"weeklyCountSHA256": sha256(Path(weekly).read_bytes()).hexdigest(),
            "parameterProfileSHA256": sha256(json.dumps(parameters, sort_keys=True).encode()).hexdigest(),
            "codeSHA256": {name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                for name in ("sparse_count_model.py", "historical_sparse_count_comparison.py", "scheduled_sequences.py")}},
    }
    output = Path(output)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    (output.parent / REPORT_NAME).write_text(render_markdown(report))
    return report


def render_markdown(report):
    text = ["# Option 1: chronological annotation-count comparison", "",
        "**Exploratory; historically validated: false. Default generator remains the Gamma–Poisson baseline.**", "",
        "Generated by `npm run data:compare-option1`. Full inputs, per-week predictions, coefficient summaries, sensitivity checks and example event paths are in the adjacent JSON file.", "",
        "Twenty 2017 annotation weeks; forecast weeks 8–19 (zero-based), 12 scores per stream. Fit only preceding targets; week zero seeds history. Missing discovery is not corrected. Zero annotations are not verified zero incidence.", "",
        "## Next-week predictive scores", "",
        "Lower is better. The matched baseline omits the conditioning week from its likelihood; the operational baseline uses all preceding weeks, matching the current Gamma–Poisson estimator. Neither baseline uses future weeks.", "",
        "| Stream | Model | CRPS | Negative log score | Zero Brier |",
        "| --- | --- | ---: | ---: | ---: |"]
    for name, models in report["scores"].items():
        for model, values in models.items():
            text.append(f"| {name} | {model} | {values['crps']:.6f} | {values['negativeLogScore']:.6f} | {values['zeroBrier']:.6f} |")
    text += ["", "## Increment from history", "",
             "Positive CRPS skill means improvement. Calendar-only separates campaign timing from event-history effects.", "",
             "| Stream | vs matched baseline | vs operational baseline | vs calendar only | Better weeks vs matched |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for name, values in report["comparisons"].items():
        text.append(f"| {name} | {values['crpsSkillVsMatchedBaseline']:.1%} | {values['crpsSkillVsOperationalBaseline']:.1%} | {values['crpsSkillVsCalendarOnly']:.1%} | {values['weeksWithLowerCRPSThanMatchedBaseline']}/12 |")
    text += ["", "## Prior sensitivity (not model selection)", "",
             "| Slope prior scale | Stream | CRPS |", "| ---: | --- | ---: |"]
    for scale, streams in report["priorSensitivityNotForSelection"].items():
        for name, values in streams.items():
            text.append(f"| {scale} | {name} | {values['crps']:.6f} |")
    text += ["", "## Constrained path checks", "",
             "The following are fictional-state, 12-week conditional rollouts from week 8. They reuse participant/ontology/legal rules, draw uncertain parameters once per path, and feed generated history back into the next week. They are not historical forecast scores. Request-rate proxies still undergo eligibility thinning.", "",
             "| Model | Completed paths | Failed paths | Mean emitted campaign events/path | Emitted weekly CRPS (descriptive) |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for model, values in report["rollouts"]["models"].items():
        mean = values["meanEmittedCampaignEventsPerPath"]
        crps = values["meanWeeklyCampaignEmittedCRPS"]
        text.append(f"| {model} | {values['completedPaths']} | {len(values['failedPaths'])} | {mean if mean is not None else 'unscored'} | {crps if crps is not None else 'unscored'} |")
    text += ["", "## Decision and limits", "",
        "Retain the baseline as the default. These are counts of incomplete annotations in one development campaign, with unresolved as-of availability. A numerical gain here cannot establish a general historical generator. Type mixes and participant preferences were not learned anew; opinion impacts and causal responses were not fitted. No pretrained model was installed or run.", "",
        "The regression uses an explicit finite shrinkage prior and integrates rate uncertainty; it does not plug in posterior-mean coefficients. The calendar-only ablation and prior sensitivities must accompany any claim about history. Fix observation coverage, reconstruct additional campaigns, and test entire held-out campaigns before promotion."]
    return "\n".join(text) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--rollout-replicates", type=int, default=ROLLOUT_REPLICATES)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Standalone runs rebuild their inputs from canonical records in isolation.
    with tempfile.TemporaryDirectory(prefix="option1-inputs-") as temp:
        stage = Path(temp)
        with redirect_stdout(io.StringIO()):
            daily.main(events=EVENTS, benchmark=stage)
        parameters = parameter_fit.build_report(events=EVENTS, output=stage / "parameters.json")
        report = build_report(weekly=stage / WEEKLY.name, parameters=parameters,
                              output=args.output, rollout_replicates=args.rollout_replicates)
    print(json.dumps({"status": report["status"], "recommendedDefault": report["recommendedDefault"],
        "scores": report["scores"], "comparisons": report["comparisons"],
        "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
