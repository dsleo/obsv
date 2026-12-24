"""Evaluate separate arrival-rate and event-type models on France 2017.

This compares the prior demo assumptions with leave-one-week-out posterior
refits for campaign-dependent events and planned-sequence arrivals. Legal
follow-ups are omitted from arrival counts because they use a separate stage
transition process. The target is an incomplete annotation lower bound.
"""
from __future__ import annotations

from collections import Counter
import csv
from datetime import date, timedelta
import json
import math
from pathlib import Path
import random
import statistics

from scripts.trajectories.event_priors import (
    EventGenerationMode, EventOccurrence, EventParameterScope, EventRateModel,
    SampledEventParameters, estimate_event_rates,
)


ROOT = Path(__file__).resolve().parents[2]
BENCHMARK = ROOT / "data/trajectories/historical/events/benchmark"
WEEKLY = BENCHMARK / "france-2017-20-week-weekly-canonical-counts.csv"
PARAMETERS = BENCHMARK / "france-2017-20-week-fitted-parameters.json"
OUTPUT = BENCHMARK / "france-2017-20-week-count-fit-diagnostic.json"
SEED = 20171204
REPLICATES_PER_HOLDOUT = 8_000
FULL_PATH_REPLICATES = 30_000
FOLLOW_UP = {"investigation_opened", "charge_issued", "decision_issued", "appeal_filed"}

SCOPES = {
    "campaign_dependent": {
        "prefix": "campaign__",
        "mode": EventGenerationMode.CAMPAIGN_DEPENDENT,
        "scope": EventParameterScope.CAMPAIGN_DEPENDENT,
        "oldRate": 2.0,
        "types": (
            "campaign_visit", "campaign_interview", "proposal", "withdrawal", "withdrawal_with_endorsement",
            "endorsement", "debate", "agreement_ratified", "primary_candidacy",
            "primary_result", "statement", "non_candidacy", "candidacy",
        ),
    },
    "planned_sequence_arrivals": {
        "prefix": "planned_sequence__",
        "mode": EventGenerationMode.PLANNED_SEQUENCE,
        "scope": EventParameterScope.PLANNED_SEQUENCE,
        "oldRate": 0.75,
        "types": (
            "context:economy", "context:institutional", "context:justice",
            "context:security", "context:social", "judicial_matter_opened",
        ),
    },
}


def _read_weekly(path=None):
    with (path or WEEKLY).open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != 20 or any(int(r["day_count"]) != 7 for r in rows):
        raise ValueError("Expected twenty complete weekly bins")
    for index, row in enumerate(rows):
        expected_start = date(2016, 12, 4) + timedelta(days=7 * index)
        if row["week_start"] != expected_start.isoformat() or row["week_end"] != (expected_start + timedelta(days=6)).isoformat():
            raise ValueError("Weekly dates conflict with the declared 2017 window")
        if int(row["week_index"]) != index:
            raise ValueError("Non-contiguous weekly bins")
        if any(int(value) < 0 for key, value in row.items() if "__" in key):
            raise ValueError("Negative typed count")
    by_scope = {}
    for name, config in SCOPES.items():
        types = config["types"]
        counts = []
        for row in rows:
            counts.append({kind: int(row.get(
                "context__context_" + kind.removeprefix("context:")
                if kind.startswith("context:") else config["prefix"] + kind,
                0,
            )) for kind in types})
        by_scope[name] = {"types": types, "counts": counts}
    # Legal follow-ups are transition observations, not Poisson arrivals.
    followups = {
        kind: sum(int(row.get("planned_sequence__" + kind, 0)) for row in rows)
        for kind in sorted(FOLLOW_UP)
    }
    for index, row in enumerate(rows):
        campaign = sum(by_scope["campaign_dependent"]["counts"][index].values())
        planned = sum(by_scope["planned_sequence_arrivals"]["counts"][index].values())
        follow = sum(int(row.get("planned_sequence__" + kind, 0)) for kind in FOLLOW_UP)
        if campaign != int(row["campaign_dependent_lower_bound"]) or campaign + planned + follow != int(row["canonical_total_lower_bound"]):
            raise ValueError("Typed counts do not reconcile with canonical totals; unknown type or stale table")
    return rows, by_scope, followups


def _occurrences(counts, types, mode, week_indices=None):
    selected = range(len(counts)) if week_indices is None else week_indices
    records = []
    for week in selected:
        for kind in types:
            for instance in range(counts[week].get(kind, 0)):
                records.append(EventOccurrence(
                    occurrence_id=f"{mode.value}:w{week}:{kind}:{instance}",
                    phase="campaign",
                    event_type=kind,
                    generation_mode=mode,
                ))
    return records


def _fit(counts, types, mode, scope, train_weeks, type_prior_concentration):
    records = _occurrences(counts, types, mode, train_weeks)
    if not records:
        return EventRateModel(float(len(train_weeks)), 0, {}, tuple(types), scope, type_prior_concentration)
    return estimate_event_rates(
        records,
        campaign_weeks=float(len(train_weeks)),
        event_types=types,
        scope=scope,
        type_prior_concentration=type_prior_concentration,
    )


def _crps(samples, observed):
    ordered = sorted(samples)
    size = len(ordered)
    first = sum(abs(value - observed) for value in ordered) / size
    second = sum((2 * i - size - 1) * value for i, value in enumerate(ordered, 1)) / (size * size)
    return first - second


def _poisson_pmf(mean, limit=300):
    probability = math.exp(-mean)
    values = [probability]
    for k in range(1, limit):
        probability *= mean / k
        values.append(probability)
    return values


def _predictive_pmf(shape, exposure, limit=300):
    p = exposure / (exposure + 1)
    probability = p ** shape
    values = [probability]
    for k in range(1, limit):
        probability *= (shape + k - 1) / k * (1 - p)
        values.append(probability)
    return values


def _cdf_crps(pmf, observed):
    cumulative = score = 0.0
    for k in range(max(len(pmf), observed + 1)):
        cumulative += pmf[k] if k < len(pmf) else 0.
        score += (cumulative - int(k >= observed)) ** 2
    if cumulative < 1 - 1e-10:
        raise ValueError("Predictive support truncates material probability mass")
    return score


def _draw_week(params, rng, types):
    count = params.sample_event_count(rng)
    drawn = Counter()
    valid = set(types)
    for _ in range(count):
        kind = params.sample_event_type(valid, rng)
        if kind is not None:
            drawn[kind] += 1
    return count, drawn


def _poisson_at_least(k, mean):
    if k <= 0:
        return 1.0
    probability = math.exp(-mean)
    cdf = probability
    for value in range(1, k):
        probability *= mean / value
        cdf += probability
    return max(0.0, min(1.0, 1.0 - cdf))


def _select_type_alpha(counts, types):
    counts_by_type = Counter()
    for week in counts:
        counts_by_type.update(week)
    labels = [kind for kind in types for _ in range(counts_by_type.get(kind, 0))]
    if len(labels) < 2:
        return 0.5
    best_alpha, best_loss = 0.5, float("inf")
    for alpha in (0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0):
        losses = []
        for observed in labels:
            probability = (counts_by_type[observed] - 1 + alpha) / (len(labels) - 1 + alpha * len(types))
            losses.append(-math.log(probability))
        loss = statistics.mean(losses)
        if loss < best_loss:
            best_alpha, best_loss = alpha, loss
    return best_alpha


def _type_distribution_scores(counts, types, alpha):
    observations = [kind for week in counts for kind, n in week.items() for _ in range(n)]
    type_counts = Counter(observations)
    log_scores, brier_scores = [], []
    for observed in observations:
        left_out = type_counts.copy()
        left_out[observed] -= 1
        denominator = len(observations) - 1 + alpha * len(types)
        probabilities = {kind: (left_out.get(kind, 0) + alpha) / denominator for kind in types}
        log_scores.append(-math.log(probabilities[observed]))
        brier_scores.append(sum((probabilities[kind] - (1.0 if kind == observed else 0.0)) ** 2
                                for kind in types))
    alpha_total = len(observations) + alpha * len(types)
    posterior_means = {kind: (type_counts.get(kind, 0) + alpha) / alpha_total for kind in types}
    return {
        "annotationLabelCount": len(observations),
        "counts": {kind: type_counts.get(kind, 0) for kind in types},
        "typePriorConcentrationPerType": alpha,
        "posteriorMeanProbabilities": posterior_means,
        "leaveOneOccurrenceOutMeanLogLoss": statistics.mean(log_scores) if log_scores else None,
        "leaveOneOccurrenceOutMeanMulticategoryBrier": statistics.mean(brier_scores) if brier_scores else None,
        "uniformReferenceMeanLogLoss": math.log(len(types)),
        "uniformReferenceMeanMulticategoryBrier": 1 - 1 / len(types),
        "scoreScope": "Conditional type-choice score for collected annotations; it does not correct for incomplete event discovery.",
    }


def _evaluate_scope(name, rows, scope_data, configured_profile, rng):
    config = SCOPES[name]
    types = scope_data["types"]
    counts = scope_data["counts"]
    observed_totals = [sum(week.values()) for week in counts]
    previous_rate = config["oldRate"]
    previous_mix = {kind: 1 / len(types) for kind in types}
    previous_params = SampledEventParameters(previous_rate, previous_mix, config["scope"])
    configured = configured_profile["plannedSequenceArrivals" if name == "planned_sequence_arrivals" else "campaignDependent"]
    type_alpha = float(configured["typePriorConcentrationPerType"])

    base_count_crps, refit_count_crps, point_count_crps = [], [], []
    base_type_crps = {kind: [] for kind in types}
    refit_type_crps = {kind: [] for kind in types}
    base_censored_probs, refit_censored_probs = [], []
    week_results = []
    for heldout in range(len(rows)):
        training = [week for week in range(len(rows)) if week != heldout]
        fold_type_alpha = _select_type_alpha([counts[week] for week in training], types)
        model = _fit(counts, types, config["mode"], config["scope"], training, fold_type_alpha)
        base_total_draws, refit_total_draws = [], []
        base_type_draws = {kind: [] for kind in types}
        refit_type_draws = {kind: [] for kind in types}
        positive = [(kind, counts[heldout].get(kind, 0)) for kind in types
                    if counts[heldout].get(kind, 0) > 0]
        base_probability = math.prod(
            _poisson_at_least(n, previous_rate * previous_mix[kind])
            for kind, n in positive
        )
        refit_probabilities = []
        for _ in range(REPLICATES_PER_HOLDOUT):
            n, typed = _draw_week(previous_params, rng, types)
            base_total_draws.append(n)
            for kind in types:
                base_type_draws[kind].append(typed[kind])
            sampled = model.sample_parameters(rng)
            n, typed = _draw_week(sampled, rng, types)
            refit_total_draws.append(n)
            for kind in types:
                refit_type_draws[kind].append(typed[kind])
            refit_probabilities.append(math.prod(
                _poisson_at_least(n_observed,
                                  sampled.events_per_week * sampled.event_type_probabilities.get(kind, 0.0))
                for kind, n_observed in positive
            ))
        observed = observed_totals[heldout]
        training_count = sum(observed_totals) - observed
        exposure = len(training)
        base_count_crps.append(_cdf_crps(_poisson_pmf(previous_rate), observed))
        refit_count_crps.append(_cdf_crps(_predictive_pmf(training_count + .5, exposure), observed))
        point_count_crps.append(_cdf_crps(_poisson_pmf((training_count + .5) / exposure), observed))
        for kind in types:
            observed = counts[heldout].get(kind, 0)
            base_type_crps[kind].append(_crps(base_type_draws[kind], observed))
            refit_type_crps[kind].append(_crps(refit_type_draws[kind], observed))
        base_censored_probs.append(base_probability)
        refit_censored_probs.append(statistics.mean(refit_probabilities))
        week_results.append({
            "weekIndex": heldout,
            "weekStart": rows[heldout]["week_start"],
            "observedAnnotationLowerBound": observed_totals[heldout],
            "positiveTypeCells": len(positive),
            "typePriorConcentrationSelectedOnTrainingWeeks": fold_type_alpha,
            "previousDemoCensoredProbability": base_probability,
            "leaveOneWeekOutRefitCensoredProbability": refit_censored_probs[-1],
        })

    informative = [index for index, week in enumerate(counts) if any(week.values())]
    full_model = _fit(counts, types, config["mode"], config["scope"], range(len(rows)), type_alpha)
    posterior_count_samples = []
    posterior_rate_draws = []
    for _ in range(FULL_PATH_REPLICATES):
        params = full_model.sample_parameters(rng)
        posterior_rate_draws.append(params.events_per_week)
        total = 0
        for _week in rows:
            n, _ = _draw_week(params, rng, types)
            total += n
        posterior_count_samples.append(total)

    positive_cells = [(w, kind, n) for w, week in enumerate(counts)
                      for kind, n in week.items() if n > 0]
    old_full_domination = math.prod(
        _poisson_at_least(n, previous_rate * previous_mix[kind])
        for _week, kind, n in positive_cells
    )
    fitted_full_domination = []
    for _ in range(FULL_PATH_REPLICATES):
        params = full_model.sample_parameters(rng)
        logp = 0.0
        for _week, kind, n in positive_cells:
            tail = _poisson_at_least(n, params.events_per_week * params.event_type_probabilities.get(kind, 0.0))
            logp += math.log(max(tail, 1e-300))
        fitted_full_domination.append(math.exp(logp))

    type_scores = _type_distribution_scores(counts, types, type_alpha)
    base_mean = statistics.mean(base_count_crps)
    refit_mean = statistics.mean(refit_count_crps)
    base_macro_type = statistics.mean(statistics.mean(base_type_crps[kind]) for kind in types)
    refit_macro_type = statistics.mean(statistics.mean(refit_type_crps[kind]) for kind in types)
    observed_count = sum(observed_totals)
    posterior_mean_rate = (observed_count + 0.5) / len(rows)
    return {
        "observation": {
            "annotationCount": observed_count,
            "weeklyAnnotationCounts": observed_totals,
            "informativeWeeks": len(informative),
            "legalFollowUpsExcludedFromArrivalProcess": name == "planned_sequence_arrivals",
        },
        "previousDemoParameters": {"eventsPerWeek": previous_rate, "eventTypeProbabilities": previous_mix},
        "updatedDemoParameters": configured,
        "posteriorTypeDistribution": type_scores,
        "posteriorRateFromFullWindowDescriptiveOnly": {
            "meanPerWeek": posterior_mean_rate,
            "90PctPerWeek": [
                sorted(posterior_rate_draws)[int(.05 * len(posterior_rate_draws))],
                sorted(posterior_rate_draws)[int(.95 * len(posterior_rate_draws))],
            ],
            "predictiveTotalMean": statistics.mean(posterior_count_samples),
            "predictiveTotal90Pct": [
                sorted(posterior_count_samples)[int(.05 * len(posterior_count_samples))],
                sorted(posterior_count_samples)[int(.95 * len(posterior_count_samples))],
            ],
        },
        "leaveOneWeekOut": {
            "meanWeeklyCountCRPS": {"previousDemo": base_mean, "posteriorRefit": refit_mean,
                                    "pointRefit": statistics.mean(point_count_crps)},
            "totalCountScoringMethod": "Deterministic CDF sum; Poisson reference/point refit and Gamma-Poisson posterior predictive",
            "scoredQuantity": "Unconstrained annotation-count process, not executable emitted events",
            "pointRefitCRPSSkillVsPreviousDemo": 1 - statistics.mean(point_count_crps) / base_mean,
            "countCRPSSkillVsPreviousDemo": 1 - refit_mean / base_mean if base_mean else None,
            "macroMeanTypeCountCRPS": {"previousDemo": base_macro_type, "posteriorRefit": refit_macro_type},
            "macroTypeCRPSSkillVsPreviousDemo": 1 - refit_macro_type / base_macro_type if base_macro_type else None,
            "meanProbabilityMeetingPositiveTypeCountBoundsPerInformativeWeek": {
                "previousDemo": statistics.mean(base_censored_probs[i] for i in informative) if informative else None,
                "posteriorRefit": statistics.mean(refit_censored_probs[i] for i in informative) if informative else None,
            },
            "meanLogProbabilityMeetingPositiveTypeCountBoundsPerInformativeWeek": {
                "previousDemo": statistics.mean(math.log(max(base_censored_probs[i], 1e-300)) for i in informative) if informative else None,
                "posteriorRefit": statistics.mean(math.log(max(refit_censored_probs[i], 1e-300)) for i in informative) if informative else None,
            },
            "censoredBoundInterpretation": "Only positive annotated type/week cells constrain the draw; unannotated cells impose no zero constraint and extra generated events are allowed.",
            "weeks": week_results,
        },
        "fullWindowJointLowerBoundProbability": {
            "previousDemo": old_full_domination,
            "posteriorInSample": statistics.mean(fitted_full_domination),
            "positiveTypeWeekCells": len(positive_cells),
            "interpretation": "Strict joint stress diagnostic that all positive type/week annotation minima are met; extra events remain allowed, but this is not the full historical-trail probability.",
        },
        "limitations": [
            "CRPS and CRPSS use annotation counts; empty annotation cells are zero labels and can penalize unobserved extra events.",
            "CRPSS is normalized relative to the prior demo: 0 means no improvement, 1 is perfect relative improvement, and negative values mean worse performance.",
            "The censored bound score avoids zero-label constraints, but only asks whether known minima are covered; it cannot reward a correct upper count when history is incomplete.",
            "All scores predict the selected annotations, not the complete historical event process.",
        ],
    }


def build_report(*, parameters=None, weekly=None, output=None):
    rows, scopes, followups = _read_weekly(weekly)
    fitted = parameters if parameters is not None else json.loads(PARAMETERS.read_text(encoding="utf-8"))
    profile = fitted["demoConfiguration"]
    for name, data in scopes.items():
        expected = fitted["rateAndTypeProfiles"][name]["rate"]["observedAnnotationCount"]
        if sum(sum(w.values()) for w in data["counts"]) != expected:
            raise ValueError("Weekly counts and parameter profile disagree; rebuild counts first")
    rng = random.Random(SEED)
    results = {
        name: _evaluate_scope(name, rows, scope_data, profile, rng)
        for name, scope_data in scopes.items()
    }
    report = {
        "schemaVersion": 3,
        "selectedOccurrenceIds": fitted["selectedOccurrenceIds"],
        "scoredProcess": "annotation_count_baseline_without_state_thinning",
        "emittedGeneratorValidated": False,
        "heldOutCampaigns": [],
        "historicallyValidated": False,
        "status": "separate_scope_annotation_backtest_not_complete_campaign_fit",
        "campaign": "French presidential election 2017",
        "window": {"start": rows[0]["week_start"], "end": rows[-1]["week_end"], "weeks": len(rows)},
        "method": {
            "rateModel": "Gamma-Poisson posterior with Jeffreys half-count rate prior; one draw held fixed per simulated path",
            "typeModel": "Dirichlet-multinomial posterior with symmetric per-type concentration selected from a fixed grid by leave-one-occurrence-out log loss",
            "validation": "Leave-one-week-out for count CRPS and censored coverage, selecting type concentration from training weeks only; full-window categorical concentration selection is a development fit and shares the same annotation labels",
            "replicatesPerHoldoutWeek": REPLICATES_PER_HOLDOUT,
            "fullPathReplicates": FULL_PATH_REPLICATES,
            "seed": SEED,
            "normalization": "Raw CRPS has the unit of its outcome (events/week), not a 0-to-1 scale. CRPSS=1-model CRPS/reference CRPS is a dimensionless relative skill score.",
            "scope": "Unconstrained annotation-count baseline only; executable emitted-event diagnostics are a separate artifact",
        },
        "target": {
            "annotationStatus": "incomplete lower bound; zero means no accepted annotation, not verified no event",
            "independentReviewComplete": False,
            "completeObservationCoverage": False,
            "plannedSequenceFollowUpCountsExcludedFromArrivalScore": followups,
        },
        "streams": results,
        "interpretation": [
            "Default simulation draws from the annotation rate/type posteriors once per path; updatedDemoParameters retains their point-mean references for comparison.",
            "Campaign-dependent and planned-sequence arrival rates and categorical mixes are fitted separately.",
            "Planned legal-process follow-ups use a separate stage transition model and are not part of the planned-arrival Poisson rate.",
            "No score in this report establishes fit to the complete historical trail or forecasts a held-out campaign.",
        ],
    }
    (output or OUTPUT).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = build_report()
    print(json.dumps({
        "status": result["status"],
        "streams": {name: {
            "observedCount": data["observation"]["annotationCount"],
            "previousRate": data["previousDemoParameters"]["eventsPerWeek"],
            "updatedRate": data["updatedDemoParameters"]["eventsPerWeek"],
            "countCRPS": data["leaveOneWeekOut"]["meanWeeklyCountCRPS"],
            "countCRPSS": data["leaveOneWeekOut"]["countCRPSSkillVsPreviousDemo"],
            "censoredCoverage": data["leaveOneWeekOut"]["meanProbabilityMeetingPositiveTypeCountBoundsPerInformativeWeek"],
            "typeScores": data["posteriorTypeDistribution"],
        } for name, data in result["streams"].items()},
    }, ensure_ascii=False, indent=2))
