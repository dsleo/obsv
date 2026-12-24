"""Run the coupled event/opinion path demo over a fictional electorate."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from hashlib import sha256
import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Mapping, Sequence

from scripts.trajectories.event_demo import (
    PARAMETER_PROFILE_PATH, PATH_ID, _valid_events, load_configuration, load_profile,
)
from scripts.trajectories.event_priors import EventParameterScope, EventRateModel, SampledEventParameters
from scripts.trajectories.event_threads import ThreadedCampaignState
from scripts.trajectories.ontology import CampaignState
from scripts.trajectories.opinion_baseline import OpinionBaseline, from_registered_shares
from scripts.trajectories.coupled_simulation import run_coupled_path, run_coupled_path_pair
from scripts.trajectories.persona_panel import PersonaPanel
from scripts.trajectories.scheduled_sequences import LegalStageTransitions, simulate_exogenous_schedule


def run_coupled_demo(*, fixed_selection_shares: bool = False, persuasion_retention: float = 1.0, impact_gain: float = 1.0, seed: int = 7, weeks: int = 4, parameter_mode: str = "point", compare_zero: bool = False, baseline_path: Path | None = None, policy_2027: bool = False, impact_library_path: Path | None = None, calendar_start: str | None = None, calendar_week_offset: int = 0, persona_panel: PersonaPanel | None = None, panel_exposure_policy=None, panel_response=None, persuasion_enabled: bool = True, calendar=None, structural_row_policy=None) -> dict[str, object]:
    if parameter_mode not in {"point", "posterior"}:
        raise ValueError("parameter_mode must be point or posterior")
    if type(weeks) is not int or weeks < 1:
        raise ValueError("weeks must be a positive integer")
    profile = load_profile()
    configuration = load_configuration(profile)
    campaign_cfg = configuration["campaignDependent"]
    planned_cfg = configuration["plannedSequenceArrivals"]
    legal_cfg = configuration["legalTransitions"]
    parameter_rng = random.Random(seed ^ 0x19A7)
    if parameter_mode == "posterior":
        campaign_parameters = EventRateModel.from_fitted_profile(
            profile, EventParameterScope.CAMPAIGN_DEPENDENT,
        ).sample_parameters(parameter_rng)
        planned_parameters = EventRateModel.from_fitted_profile(
            profile, EventParameterScope.PLANNED_SEQUENCE,
        ).sample_parameters(parameter_rng)
    else:
        campaign_parameters = SampledEventParameters(
            campaign_cfg["eventsPerWeek"], campaign_cfg["eventTypeProbabilities"],
            EventParameterScope.CAMPAIGN_DEPENDENT,
        )
        planned_parameters = SampledEventParameters(
            planned_cfg["eventsPerWeek"], planned_cfg["eventTypeProbabilities"],
            EventParameterScope.PLANNED_SEQUENCE,
        )
    legal = LegalStageTransitions(
        opened_to_investigation=legal_cfg["openedToInvestigation"],
        opened_to_decision=legal_cfg["openedToDecision"],
        investigation_to_decision=legal_cfg["investigationToDecision"],
        decision_to_appeal=legal_cfg["decisionToAppeal"],
        investigation_to_charge=legal_cfg["investigationToCharge"],
        charged_to_decision=legal_cfg["chargedToDecision"],
        evidence="historical_annotation_fit",
        basis="France 2017 annotation fit and retained explicit appeal assumption; fictional path demo",
    )
    if baseline_path is not None:
        record = json.loads(baseline_path.read_text(encoding="utf-8"))
        if record.get("schemaVersion") != 2 or record.get("shareBasis") != "registered_voters":
            raise ValueError("baseline must use schemaVersion 2 and registered_voters shares")
        metadata = record["metadata"]
        checked = from_registered_shares(
            record["shares"], active_candidates=record["activeCandidates"],
            inactive_candidates=record["inactiveCandidates"],
            choice_universe_version=record["choiceUniverseVersion"],
            as_of=metadata["asOf"],
        )
        baseline = OpinionBaseline(checked.shares, checked.active_candidates,
                                   checked.inactive_candidates, checked.choice_universe_version, metadata)
    else:
        catalog_path = Path(__file__).resolve().parents[2] / "data/trajectories/obsv-impact-catalog-v1.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        candidates = tuple(choice for choice in catalog["cases"][0]["choiceIds"] if choice != "abstention")
        shares = {candidate: 0.85 / len(candidates) for candidate in candidates}
        shares.update({"abstention": 0.05, "other": 0.10})
        baseline = from_registered_shares(
            shares, active_candidates=candidates,
            choice_universe_version="obsv-legacy-candidate-universe-demo-v1",
            as_of="2026-12-10",
            provenance={"kind": "synthetic_scenario_fixture", "description": "Fictional baseline; not a poll"},
        )
    statuses = {candidate: "active" for candidate in baseline.active_candidates}
    statuses.update({candidate: "standby" for candidate in baseline.inactive_candidates})
    initial = ThreadedCampaignState(CampaignState.initial(statuses))
    if calendar is not None and not policy_2027:
        raise ValueError("a campaign calendar requires policy_2027=True")
    if policy_2027:
        from scripts.trajectories import policy_2027 as policy
        calendar = calendar or policy.CALENDAR_2027
        legal = replace(legal, realistic_timing=True)
        if baseline_path is None:
            raise ValueError("the 2027 scenario requires an explicit baseline")
        if type(calendar_week_offset) is not int or calendar_week_offset < 0 or weeks + calendar_week_offset > calendar.weeks:
            raise ValueError("2027 calendar offset and horizon must fit the declared policy")
        expected_start = date.fromisoformat(calendar.start_date) + timedelta(weeks=calendar_week_offset)
        if calendar_start is not None and date.fromisoformat(calendar_start) != expected_start:
            raise ValueError("2027 calendar start and week offset do not match")
        if calendar_week_offset and calendar_start is None:
            raise ValueError("rolling 2027 paths require an explicit calendar start")
    path_id = f"{calendar.path_prefix}-{seed}" if policy_2027 else PATH_ID
    schedule_rng = random.Random(seed ^ 0x3D11)
    schedule = simulate_exogenous_schedule(
        initial, planned_parameters, legal, schedule_rng, weeks=weeks, path_id=path_id,
        select_legal_actor=lambda campaign, chooser: chooser.choice(sorted(campaign.candidates)),
    )

    planned_by_week = {week: schedule.events_for_week(week) for week in range(weeks)}

    def options(campaign, current_shares: Mapping[str, float], week: int) -> Sequence:
        # The callback receives current shares so production callers can make
        # opportunity eligibility depend on opinion state. This fictional demo
        # keeps the existing campaign-only option policy unchanged.
        return _valid_events(campaign, week)

    policy_inputs = {}
    selector = lambda _state, _kind, choices, chooser: chooser.choice(list(choices))
    if policy_2027:
        scheduled, exit_weeks, intensities = policy.make_scheduled_events(
            path_id, weeks, seed, baseline.shares, baseline.active_candidates,
            week_offset=calendar_week_offset, calendar=calendar,
        )
        # The legal schedule is drawn before anyone leaves: drop what would name them afterwards.
        standing = set(baseline.active_candidates)
        planned_by_week = {
            week: tuple(item for item in items
                        if all(name in standing and week <= exit_weeks.get(name, weeks)
                               for name in item.event.actors + item.event.targets))
            for week, items in planned_by_week.items()
        }
        options = policy.with_selection_shares(policy.make_options(path_id, seed, contest_id=calendar.contest_id),
                                               fixed_shares=dict(baseline.shares) if fixed_selection_shares else None)
        selector = policy.make_selector(options)
        policy_inputs = {
            "intensity_policy": policy.make_intensity_policy(seed),
            "untargeted_context_cap": policy.UNTARGETED_CONTEXT_SHARE_CAP,
            "scheduled_events_by_week": scheduled,
            "impact_intensities": intensities,
        }
    generator_path = Path(__file__).with_name("policy_2027.py" if policy_2027 else "event_demo.py")
    if compare_zero and not persuasion_enabled:
        raise ValueError("a paired comparison owns persuasion_enabled")
    runner = run_coupled_path_pair if compare_zero else run_coupled_path
    persuasion_option = {} if compare_zero else {"persuasion_enabled": persuasion_enabled}
    return runner(
        initial, baseline, campaign_parameters, options,
        selector,
        weeks=weeks, seed=seed,
        planned_events_by_week=planned_by_week,
        path_id=path_id,
        impact_library_path=impact_library_path,
        persona_panel=persona_panel, persuasion_retention=persuasion_retention, impact_gain=impact_gain,
        panel_exposure_policy=panel_exposure_policy,
        panel_response=panel_response,
        **({"structural_row_policy": structural_row_policy} if structural_row_policy else {}),
        **policy_inputs, **persuasion_option,
        generator_provenance={
            "generator": "scripts.trajectories.coupled_simulation.run_coupled_path",
            "campaignOptionPolicy": policy.POLICY_VERSION if policy_2027 else "scripts.trajectories.event_demo._valid_events",
            "generatorCodeSha256": sha256(generator_path.read_bytes()).hexdigest(),
            "parameterInputSha256": sha256(PARAMETER_PROFILE_PATH.read_bytes()).hexdigest(),
            "parameterMode": parameter_mode,
            "baselineSourceSha256": sha256(baseline_path.read_bytes()).hexdigest() if baseline_path else None,
            "impactLibrarySha256": sha256(impact_library_path.read_bytes()).hexdigest() if impact_library_path else None,
            "impactProjectionSha256": (sha256(Path(__file__).with_name("impact_projection.py").read_bytes()).hexdigest()
                                       if policy_2027 else None),
            "choiceUniverseVersion": baseline.choice_universe_version,
            "parameterSeed": seed ^ 0x19A7,
            "scheduleSeed": seed ^ 0x3D11,
            "seed": seed,
            "weeks": weeks,
            "scenarioMode": "coupled_2027_conditional" if policy_2027 else "coupled_generated_path_demo",
            # Round-tripped so that the record equals its own JSON form (no tuples or sets).
            **({"campaignAssumptions": json.loads(json.dumps(asdict(calendar), default=sorted))}
               if policy_2027 else {}),
            "calendar": ({"start": calendar_start or calendar.start_date, "firstRoundScenarioDate": calendar.first_round_date,
                          "weeks": weeks, **({"policyWeekOffset": calendar_week_offset} if calendar_week_offset else {})}
                         if policy_2027 else {"eventIntervals": "weekly; exact calendar dates unknown"}),
            "impactDataStatus": ("synthetic paired scenarios when available; see per-event coverage"
                                 if policy_2027 else "illustrative 112-cell inventory is not paired response data"),
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--weeks", type=int, default=4)
    parser.add_argument("--parameter-mode", choices=("point", "posterior"), default="point")
    parser.add_argument("--compare-zero", action="store_true", help="run selected and zero-persuasion coupled paths with common seeds")
    parser.add_argument("--baseline", type=Path, help="registered-voter baseline JSON for the working roster")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_coupled_demo(seed=args.seed, weeks=args.weeks, parameter_mode=args.parameter_mode, compare_zero=args.compare_zero, baseline_path=args.baseline)
    payload = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
        print(f"Wrote coupled scenario run: {args.output}")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
