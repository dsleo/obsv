"""Exercise the executable campaign sampler; retrospective annotation diagnostic only."""
from __future__ import annotations

from collections import Counter
from datetime import date
import json
from pathlib import Path
import random
import statistics

from scripts.trajectories.campaign_options import campaign_options
from scripts.trajectories.event_priors import EventRateModel, EventParameterScope, SampledEventParameters
from scripts.trajectories.historical_count_fit import _crps
from scripts.trajectories.historical_selection import CAMPAIGN_TYPES, select_occurrences
from scripts.trajectories.ontology import CampaignState, build_event
from scripts.trajectories.sequential_events import simulate_campaign_week
from scripts.trajectories.historical_parameter_fit import START, END, WEEKS

REPLICATES = 64


def build_report(*, events: Path, parameters: dict, output: Path, replicates=REPLICATES):
    if replicates < 2:
        raise ValueError("Emission diagnostics need at least two paths")
    rows = select_occurrences(events, "fr-presidential-2017", START, END)
    rows = [r for r in rows if r["mapping"]["generationMode"] == "campaign_dependent"]
    exposure = json.loads((events / "benchmark/france-2017-20-week-actor-exposure.json").read_text())
    initial = CampaignState.initial({a: v["statusAtWindowStart"] for a, v in exposure["statusAtWindowStart"].items()},
                                    exposure["initialFacts"])
    fixtures = {week: [] for week in range(WEEKS)}
    for row in rows:
        if row["mapping"]["eventType"] not in {"primary_result", "debate"}:
            continue
        week = (date.fromisoformat(row["occurred"]["startDate"]) - START).days // 7
        fixtures[week].append(build_event(row["mapping"]["eventType"], actors=row["actorIds"],
            targets=row["targetIds"], details=row["mapping"]["details"], week_index=week,
            occurrence_id=row["occurrenceId"], generation_key="opportunity:" + row["occurrenceId"]))
    observed = [sum((date.fromisoformat(r["occurred"]["startDate"]) - START).days // 7 == w
                    for r in rows) for w in range(WEEKS)]
    profile = parameters["demoConfiguration"]["campaignDependent"]
    posterior = EventRateModel.from_fitted_profile(parameters, EventParameterScope.CAMPAIGN_DEPENDENT)
    models = {}
    for name in ("previousPoint", "fittedPoint", "posteriorPredictive"):
        emitted = [[] for _ in range(WEEKS)]
        requested = [[] for _ in range(WEEKS)]
        diagnostics = Counter()
        path_emissions = []
        for seed in range(replicates):
            rng = random.Random(20171204 + seed)
            params = (posterior.sample_parameters(rng) if name == "posteriorPredictive" else
                      SampledEventParameters(2., {k: 1 / len(CAMPAIGN_TYPES) for k in CAMPAIGN_TYPES})
                      if name == "previousPoint" else SampledEventParameters(profile["eventsPerWeek"], profile["eventTypeProbabilities"]))
            state = initial
            path_total = 0
            for week in range(WEEKS):
                outcome = simulate_campaign_week(state, params,
                    lambda s, w: campaign_options(s, w, path_id=f"emission-{seed}",
                        contest_id="fr-presidential-2017", primary_contest_id="left-primary-2017",
                        opportunities=fixtures[w]),
                    lambda _s, _k, choices, chooser: chooser.choice(list(choices)), rng, week_index=week)
                state = outcome.state
                diagnostics.update(outcome.diagnostics())
                emitted[week].append(len(outcome.events))
                requested[week].append(outcome.requested_count)
                path_total += len(outcome.events)
            path_emissions.append(path_total)
        models[name] = {
            "samplingTotals": dict(diagnostics),
            "meanEmittedPer20WeekPath": statistics.mean(path_emissions),
            "standardErrorMeanEmitted": statistics.stdev(path_emissions) / replicates ** .5,
            "meanWeeklyEmittedCountCRPSAgainstAnnotations": statistics.mean(_crps(emitted[w], observed[w]) for w in range(WEEKS)),
            "meanWeeklyRequestedCountCRPSAgainstAnnotations": statistics.mean(_crps(requested[w], observed[w]) for w in range(WEEKS)),
            "weekly": [{"weekIndex": w, "observedAnnotationCount": observed[w],
                        "meanRequested": statistics.mean(requested[w]), "meanEmitted": statistics.mean(emitted[w])}
                       for w in range(WEEKS)],
        }
    report = {"schemaVersion": 1, "status": "retrospective_in_sample_emission_diagnostic",
        "historicallyValidated": False, "heldOutCampaigns": [], "failedPaths": 0,
        "selectedOccurrenceIds": parameters["selectedOccurrenceIds"],
        "replicatesPerModel": replicates, "seedBase": 20171204, "weeks": WEEKS,
        "parameterUncertainty": "One rate/type draw per full path for posteriorPredictive; other models use point parameters",
        "opportunitySource": "Retrospective actor fixture and observed primary/debate opportunities; not an as-of schedule",
        "otherStreams": "Campaign stream only; legal/context arrivals are evaluated separately",
        "scoreScope": "Actual emitted events against incomplete annotation counts, in sample; not an incidence fit or selection score",
        "unidentified": ["annotation detection probability", "complete event/actor opportunity exposure", "general-election request intensity"],
        "models": models}
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report
