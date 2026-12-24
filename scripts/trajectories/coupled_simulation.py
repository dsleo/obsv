"""Generate campaign events and advance opinions in one stateful path.

Unlike ``opinion_scenario.run_scenario``, this runner applies each event's
structural and opinion effects before asking for the next campaign-dependent
event. ``valid_events`` receives the current registered-voter shares, so callers
can make event availability depend on the complete campaign/opinion state.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from typing import Callable, Mapping, Sequence

def ensure_active_responses(responses, inactive):
    if any(any(abs(float(vector.get(choice, 0))) > 1e-8 for choice in inactive)
           for vector in responses.values()):
        raise PanelResponseUnavailable("conditional response allocates mass to an inactive choice")

from scripts.trajectories.event_threads import (
    EventSequenceRejected, ThreadedCampaignState, ThreadedEvent,
    apply_threaded_event, review_threaded_sequence,
)
from scripts.trajectories.ontology import CampaignState, CandidateStatus, EventTemplate, apply_event
from scripts.trajectories.event_priors import SampledEventParameters
from scripts.trajectories.opinion_baseline import OpinionBaseline
from scripts.trajectories.opinion_scenario import (
    AdaptedEvent, PathInputEvent, adapt_typed_path, run_scenario,
)
from scripts.trajectories.opinion_transition import (
    InfeasibleAggregateImpact, TransitionResult, activate_candidate, apply_aggregate_delta, apply_withdrawal,
    scale_unmodeled_other_delta,
)
from scripts.trajectories.persona_panel import (
    ExactStateResponseCache, PersonaPanel, PanelResponseUnavailable, exact_precomputed_responses,
)
from scripts.trajectories.obsv_runtime import (
    DEFAULT_PRECOMPUTE, load_catalog, load_precompute_artifact, lookup_event_impacts,
)
from scripts.trajectories.sequential_events import (
    EventSelector, simulate_campaign_week,
)


JointEventOptions = Callable[[CampaignState, Mapping[str, float], int], Sequence[EventTemplate]]
IntensityPolicy = Callable[[AdaptedEvent], str]
StructuralRowPolicy = Callable[[AdaptedEvent, str, Mapping[str, float], set[str]], Mapping[str, float] | None]
ImpactTransform = Callable[[Mapping[str, object], Mapping[str, float], set[str]], tuple[dict[str, float], Mapping[str, object]]]
PanelExposurePolicy = Callable[[AdaptedEvent, PersonaPanel], Mapping[str, float]]
PanelResponse = Callable[[AdaptedEvent, Mapping[str, Mapping[str, float]]], Mapping[str, Mapping[str, float]]]


@dataclass(slots=True)
class _OpinionCursor:
    shares: dict[str, float]
    active: set[str]
    attention: dict[str, float]
    trace: list[dict[str, object]]
    adapted_path: list[AdaptedEvent]
    impact_inputs: dict[str, dict[str, object]]
    structural_rows: dict[str, dict[str, dict[str, float]]]


def _is_untargeted_context(item) -> bool:
    return str(item.event_type).startswith("context") and not item.actors and not item.targets


UNTARGETED_CONTEXT_MIN_SAMPLE = 4


def _capped_planned_events(planned, applied, cap: float, min_sample: int = UNTARGETED_CONTEXT_MIN_SAMPLE):
    """Admit planned events in order, dropping untargeted context events that would push their
    share of applied events above ``cap``. The cap is only enforced once the applied sample reaches
    ``min_sample`` events: with fewer events a share is too noisy to bind, and enforcing it from
    event one starved the opening weeks. Later non-context events only lower that share, so the
    cap holds for the whole path once each context event is admitted."""
    total = len(applied)
    context = sum(_is_untargeted_context(row) for row in applied)
    kept = []
    for threaded in planned:
        if _is_untargeted_context(threaded.event):
            # ponytail: a fixed sample floor instead of a proper Beta prior; the cap is exact after min_sample.
            if total + 1 >= min_sample and context + 1 > cap * (total + 1):
                continue
            context += 1
        total += 1
        kept.append(threaded)
    return tuple(kept)


def run_coupled_path(
    initial_state: ThreadedCampaignState,
    baseline: OpinionBaseline,
    campaign_parameters: SampledEventParameters,
    valid_events: JointEventOptions,
    select_instance: EventSelector,
    *,
    weeks: int,
    seed: int,
    planned_events_by_week: Mapping[int, Sequence[ThreadedEvent]] | None = None,
    scheduled_events_by_week: Mapping[int, Sequence[EventTemplate]] | None = None,
    response_overlays: Mapping[str, Mapping[str, Mapping[str, object]]] | None = None,
    event_dates: Mapping[str, str | None] | None = None,
    impact_intensities: Mapping[str, str] | None = None,
    intensity_policy: IntensityPolicy | None = None,
    untargeted_context_cap: float | None = None,
    structural_row_policy: StructuralRowPolicy | None = None,
    impact_transform: ImpactTransform | None = None,
    structural_rows: Mapping[str, Mapping[str, Mapping[str, float]]] | None = None,
    attention_decay: float = 0.5,
    persuasion_retention: float = 1.0,
    impact_gain: float = 1.0,
    impact_sampling: str = "mean",
    impact_seed: int | None = None,
    persuasion_enabled: bool = True,
    generator_provenance: Mapping[str, object] | None = None,
    path_id: str = "coupled-path",
    impact_library_path: Path | None = None,
    persona_panel: PersonaPanel | None = None,
    panel_exposure_policy: PanelExposurePolicy | None = None,
    panel_response: PanelResponse | None = None,
) -> dict[str, object]:
    """Run one generated path with event-by-event opinion feedback.

    The campaign generator still owns event counts, type draws, ordering, and
    hard-state rules. The only new boundary is that event options are refreshed
    with current opinion shares after each emitted event. Intensity defaults,
    response lookup, conservation checks, and withdrawal routing follow the
    backend v1 contracts.
    """
    if type(weeks) is not int or weeks < 0:
        raise ValueError("weeks must be a non-negative integer")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if impact_sampling != "mean":
        raise ValueError("ordinary impacts require the population aggregate mean; a single persona is not a population draw")
    if impact_transform is not None:
        raise ValueError("impact transforms are not supported by the strict aggregate-impact contract")
    if type(persuasion_enabled) is not bool:
        raise ValueError("persuasion_enabled must be a boolean")
    if impact_seed is not None and type(impact_seed) is not int:
        raise ValueError("impact_seed must be an integer")
    if not math.isfinite(float(attention_decay)) or not 0 <= attention_decay <= 1:
        raise ValueError("attention_decay must be finite and between 0 and 1")
    if not path_id.strip():
        raise ValueError("path_id must be non-empty")
    if (persona_panel is None) != (panel_exposure_policy is None) or (persona_panel is None) != (panel_response is None):
        raise ValueError("persona_panel, panel_exposure_policy, and panel_response must be supplied together")
    panel_response_cache = ExactStateResponseCache() if persona_panel is not None else None
    choices = tuple(baseline.shares)
    # A self-contained response source replaces the type-keyed impact library.
    precomputed = bool(getattr(panel_response, "precomputed", False))
    catalog, catalog_hash = load_catalog()
    library_path = impact_library_path if impact_library_path is not None else DEFAULT_PRECOMPUTE
    if impact_library_path is not None and not library_path.is_file():
        raise FileNotFoundError(f"impact library not found: {library_path}")
    precompute = load_precompute_artifact(library_path) if library_path.exists() and not precomputed else None
    initial_panel = deepcopy(persona_panel) if persona_panel is not None else None
    current = initial_state
    campaign_active = {
        candidate for candidate in current.campaign.candidates
        if current.campaign.status(candidate) == CandidateStatus.ACTIVE
    }
    if campaign_active != set(baseline.active_candidates):
        raise ValueError("campaign roster and opinion baseline active candidates must match")
    cursor = _OpinionCursor(
        shares=dict(baseline.shares),
        active=set((*baseline.active_candidates, "abstention", "other")),
        attention={}, trace=[], adapted_path=[], impact_inputs={},
        structural_rows={
            occurrence_id: {candidate: dict(row) for candidate, row in rows.items()}
            for occurrence_id, rows in (structural_rows or {}).items()
        },
    )
    if persona_panel is not None:
        if persona_panel.choices != choices:
            raise ValueError("persona panel choice universe must match the opinion baseline")
        panel_start = persona_panel.aggregate()
        if any(abs(panel_start[key] - baseline.shares[key]) > 1e-8 for key in choices):
            raise ValueError("weighted persona panel aggregate must equal the initial opinion baseline")
    schedule = planned_events_by_week or {}
    fixed = scheduled_events_by_week or {}
    if (set(schedule) | set(fixed)) - set(range(weeks)):
        raise ValueError("planned event schedule contains a week outside the scenario horizon")
    rng = random.Random(seed)
    selected_impact_seed = impact_seed if impact_seed is not None else seed ^ 0x1A2B
    weekly: list[dict[str, object]] = []

    def consume(item: AdaptedEvent) -> None:
        if intensity_policy is not None and item.impact_intensity_basis == "default_ordinary":
            intensity = intensity_policy(item)
            if intensity not in {"zero", "ordinary", "high", "extreme"}:
                raise ValueError(f"invalid policy intensity {intensity!r}")
            item = replace(item, impact_intensity=intensity, impact_intensity_basis="scenario_policy")
        expected_before = set((*item.active_before, "abstention", "other"))
        if cursor.active != expected_before:
            raise ValueError(f"opinion roster mismatch before {item.occurrence_id!r}")
        before = dict(cursor.shares)
        draw_metadata: Mapping[str, object] | None = None
        structural: list[dict[str, object]] = []
        removed = sorted(set(item.active_before) - set(item.active_after))
        added = sorted(set(item.active_after) - set(item.active_before))
        if len(removed) > 1 or len(added) > 1:
            raise ValueError("one event may change at most one candidate status in this release")
        rows = cursor.structural_rows.get(item.occurrence_id, {})
        for candidate in removed:
            if candidate not in rows and structural_row_policy is not None:
                supplied = structural_row_policy(item, candidate, cursor.shares, cursor.active)
                if supplied is not None:
                    rows[candidate] = dict(supplied)
            outcome = apply_withdrawal(
                cursor.shares, candidate, cursor.active,
                row=rows.get(candidate), choices=choices,
            )
            cursor.shares = dict(outcome.shares)
            cursor.active = set(outcome.active_choices)
            if persona_panel is not None:
                persona_panel.apply_matrix(outcome.effective_matrix)
                panel_aggregate = persona_panel.aggregate()
                if any(abs(panel_aggregate[key] - cursor.shares[key]) > 1e-8 for key in choices):
                    raise ValueError("persona panel does not reconcile after structural withdrawal")
            transition = _transition_dict(outcome)
            structural.append(transition)
            if candidate not in rows:
                rows[candidate] = dict(outcome.effective_matrix[candidate])
            cursor.structural_rows[item.occurrence_id] = rows
        for candidate in added:
            outcome = activate_candidate(cursor.shares, candidate, cursor.active, choices=choices)
            cursor.shares = dict(outcome.shares)
            cursor.active = set(outcome.active_choices)
            if persona_panel is not None:
                panel_aggregate = persona_panel.aggregate()
                if any(abs(panel_aggregate[key] - cursor.shares[key]) > 1e-8 for key in choices):
                    raise ValueError("persona panel does not reconcile after candidate activation")
            structural.append(_transition_dict(outcome))

        impact = {"status": "impact_unavailable"} if precomputed else lookup_event_impacts(
            [item], choices,
            choice_universe_version=baseline.choice_universe_version,
            catalog=catalog, catalog_sha256=catalog_hash,
            precompute_artifact=precompute, validated_inputs=True,
        )[item.occurrence_id]
        if removed or added:
            response_status = "structural_transfer_only" if removed else "roster_transition_only"
            transition_record: dict[str, object] = structural[-1]
        elif persona_panel is not None and persuasion_enabled and item.impact_intensity == "zero":
            response_status = "selected_obsv_panel_response"
            zero_delta = {choice: 0.0 for choice in choices}
            impact = {
                "status": response_status, "basis": "declared_zero_intensity_identity_control",
                "eventType": item.event_type, "impactIntensity": item.impact_intensity,
                "evidenceGrade": "synthetic_scenario", "delta": zero_delta,
                "claimBoundary": "zero-intensity identity comparator; no voter-response evidence",
            }
            transition_record = {
                "label": "zero_intensity_identity_control", "kind": "identity",
                "sharesBefore": dict(before), "sharesAfter": dict(before), "delta": zero_delta,
            }
        elif persona_panel is not None and persuasion_enabled:
            try:
                exposure = panel_exposure_policy(item, persona_panel)  # type: ignore[misc]
                source_by_persona: dict[str, str] = {}
                provider_provenance = None

                def resolve_response(event_payload, states):
                    nonlocal provider_provenance
                    reusable, _reasons = ({}, {}) if precomputed else exact_precomputed_responses(
                        impact, event_payload, states, choices,
                    )
                    source_by_persona.update({persona_id: "exact_paired_precompute" for persona_id in reusable})
                    missing = {persona_id: state for persona_id, state in states.items()
                               if persona_id not in reusable}
                    if missing:
                        fresh = panel_response(item, missing)  # type: ignore[misc]
                        if set(fresh) != set(missing):
                            raise PanelResponseUnavailable("online OBSV callback omitted a requested exposed persona")
                        source = getattr(panel_response, "response_source", "online_obsv")
                        source_by_persona.update({persona_id: source for persona_id in fresh})
                        reusable.update(fresh)
                        provider_provenance = getattr(panel_response, "last_provenance", None)
                    inactive = set(choices) - cursor.active
                    ensure_active_responses(reusable, inactive)
                    return reusable

                panel_result = persona_panel.apply_event(
                    item.to_dict(), exposure,
                    resolve_response,
                    cache=panel_response_cache,
                    cache_namespace="obsv-current-state-response-v1",
                    impact_gain=impact_gain,
                )
            except PanelResponseUnavailable as error:
                response_status = "impact_unavailable"
                transition_record = {
                    "label": "stateful_obsv_response_unavailable", "kind": "identity",
                    "sharesBefore": dict(before), "sharesAfter": dict(before),
                    "delta": {choice: 0.0 for choice in choices}, "reason": str(error),
                }
                impact = {"status": response_status, "reason": str(error), "basis": "stateful_obsv_panel"}
            else:
                cursor.shares = persona_panel.aggregate()
                response_status = "selected_obsv_panel_response"
                draw_metadata = {"mode": "stateful_persona_panel"}
                impact = {
                    "status": "selected_obsv_panel_response", "basis": "stateful_obsv_panel",
                    "eventType": item.event_type, "impactIntensity": item.impact_intensity,
                    "evidenceGrade": "synthetic_scenario", "delta": dict(panel_result["delta"]),
                    "weightBasis": panel_result["weightBasis"],
                    "exposedPersonaCount": panel_result["exposedPersonaCount"],
                    "positiveExposureWeight": panel_result["positiveExposureWeight"],
                    "claimBoundary": panel_result["claimBoundary"],
                }
                panel_result["responseSources"] = dict(source_by_persona)
                for persona_id in panel_result["conditionalResponses"]:
                    panel_result["responseSources"].setdefault(persona_id, "exact_state_cache")
                panel_result["exactPrecomputedResponseCount"] = sum(value == "exact_paired_precompute" for value in source_by_persona.values())
                panel_result["onlineObsvResponseCount"] = sum(value == "online_obsv" for value in source_by_persona.values())
                exposure_owner = getattr(panel_exposure_policy, "__self__", panel_exposure_policy)
                panel_result["exposurePolicy"] = (exposure_owner.provenance_for(item)
                                                  if hasattr(exposure_owner, "provenance_for") else None)
                panel_result["obsvProvider"] = provider_provenance
                transition_record = {
                    "label": "stateful_weighted_persona_response", "kind": "persona_panel_update",
                    **panel_result,
                }
        elif impact.get("status") in {
            "selected_obsv_case", "selected_obsv_mean", "selected_hierarchical_impact",
        } and persuasion_enabled:
            draw_metadata = {"mode": "mean_delta", "impactSeed": selected_impact_seed}
            applied_delta, delta_scale = scale_unmodeled_other_delta(
                impact["delta"], cursor.shares,
                treatment=impact.get("otherChoiceTreatment"),
            )
            draw_metadata = {**(draw_metadata or {}), "representedPopulationScale": delta_scale}
            try:
                outcome = apply_aggregate_delta(
                    cursor.shares, applied_delta, cursor.active, choices=choices,
                    label="coupled_precomputed_obsv_impact",
                )
            except InfeasibleAggregateImpact as error:
                # A precomputed aggregate contrast may not be transportable to
                # this path's current shares. Reject that occurrence without
                # clipping or renormalizing it, preserve the current state,
                # and let the path continue as an explicitly incomplete
                # diagnostic. The rejection is reported as unavailable, not
                # as a zero-effect estimate.
                response_status = "impact_unavailable"
                transition_record = {
                    "label": "infeasible_precomputed_impact_rejected",
                    "kind": "identity",
                    "sharesBefore": dict(before), "sharesAfter": dict(before),
                    "delta": {choice: 0.0 for choice in choices},
                    "rejectedSourceDelta": dict(impact.get("sourceDelta", impact["delta"])),
                    "rejectedProjectedDelta": dict(impact["delta"]),
                    "representedPopulationScale": delta_scale,
                    "rejectionReason": str(error),
                }
                impact = {
                    **impact,
                    "status": "impact_unavailable",
                    "reason": f"Infeasible aggregate response rejected for this path: {error}",
                }
            else:
                cursor.shares = dict(outcome["shares"])
                response_status = str(impact["status"])
                transition_record = {
                    "label": outcome["label"], "kind": "aggregate_share_delta",
                    "sharesBefore": dict(before), "sharesAfter": dict(cursor.shares),
                    "delta": dict(outcome["delta"]),
                    "sourceDelta": dict(impact.get("sourceDelta", impact["delta"])),
                    "projectedDelta": dict(impact["delta"]),
                    "representedPopulationScale": delta_scale,
                }
        elif impact.get("status") in {
            "selected_obsv_case", "selected_obsv_mean", "selected_hierarchical_impact",
        }:
            response_status = "impact_suppressed_zero_comparator"
            transition_record = {
                "label": "paired_zero_persuasion_comparator", "kind": "identity",
                "sharesBefore": dict(before), "sharesAfter": dict(before),
                "delta": {choice: 0.0 for choice in choices},
            }
        else:
            response_status = "impact_unavailable"
            transition_record = {
                "label": "no_compatible_precomputed_impact", "kind": "identity",
                "sharesBefore": dict(cursor.shares), "sharesAfter": dict(cursor.shares),
                "delta": {choice: 0.0 for choice in choices},
            }
        cursor.attention[item.occurrence_id] = 1.0
        persisted_impact = dict(impact)
        persisted_impact.pop("pairedContrasts", None)
        cursor.impact_inputs[item.occurrence_id] = persisted_impact
        cursor.adapted_path.append(item)
        cursor.trace.append({
            **item.to_dict(), "sharesBefore": before,
            "sharesAfter": dict(cursor.shares), "structuralTransitions": structural,
            "response": {"status": response_status, **{
                key: impact.get(key) for key in (
                    "reason", "basis", "evidenceGrade", "caseId", "hierarchyScope",
                    "impactIntensity", "impactIntensityBasis", "sourceCatalogSha256",
                    "otherChoiceTreatment", "matchReviewer", "matchReviewedAt", "contextBinding",
                ) if key in impact
            }, "impact": impact.get("delta") if response_status.startswith("selected_") else None,
                "impactSampling": draw_metadata if response_status.startswith("selected_") else None,
                "transition": transition_record},
            "attention": cursor.attention[item.occurrence_id],
        })

    for week_index in range(weeks):
        week_start = len(cursor.adapted_path)
        for occurrence_id in tuple(cursor.attention):
            cursor.attention[occurrence_id] *= attention_decay
        before_fade = dict(cursor.shares)
        if persona_panel is not None and persuasion_retention != 1.0 and week_index > 0:
            # Scenario assumption: each week, simulated persuasion keeps only this share of its distance
            # from the same persona's no-persuasion state. Structural transfers are not faded.
            persona_panel.fade(persuasion_retention)
            cursor.shares = persona_panel.aggregate()
        before_week = dict(cursor.shares)
        planned = tuple(schedule.get(week_index, ()))
        if planned and untargeted_context_cap is not None:
            planned = _capped_planned_events(planned, cursor.adapted_path, untargeted_context_cap)
        planned_weeks = (week_index,) * len(planned)
        if planned:
            review = review_threaded_sequence(current, planned, planned_weeks)
            if not review.ready_to_apply:
                raise EventSequenceRejected(review)
        # Scheduled events (debates, exits) always happen; they are not drawn from the event mix.
        for event in (*planned, *fixed.get(week_index, ())):
            item = PathInputEvent(event, "planned_sequence")
            occurrence_id = item.template.occurrence_id
            adapted = adapt_typed_path(
                current, path_id, [item],
                response_overlays=_one_event_input(response_overlays, occurrence_id),
                event_dates=_one_event_input(event_dates, occurrence_id),
                impact_intensities=_one_event_input(impact_intensities, occurrence_id),
            )[0]
            order = sum(row.week_index == week_index for row in cursor.adapted_path)
            adapted = replace(adapted, order=order)
            if isinstance(event, ThreadedEvent):
                current = apply_threaded_event(current, event, week_index=week_index)
            else:
                current = ThreadedCampaignState(
                    apply_event(current.campaign, event, week_index=week_index), current.threads)
            consume(adapted)

        def options(campaign: CampaignState, week: int) -> Sequence[EventTemplate]:
            return valid_events(campaign, cursor.shares, week)

        def after_sampled_event(
            before_campaign: CampaignState, event: EventTemplate, after_campaign: CampaignState,
        ) -> None:
            nonlocal current
            pre_state = ThreadedCampaignState(before_campaign, current.threads)
            adapted = adapt_typed_path(
                pre_state, path_id, [PathInputEvent(event, "campaign_dependent")],
                response_overlays=_one_event_input(response_overlays, event.occurrence_id),
                event_dates=_one_event_input(event_dates, event.occurrence_id),
                impact_intensities=_one_event_input(impact_intensities, event.occurrence_id),
            )[0]
            order = sum(row.week_index == week_index for row in cursor.adapted_path)
            adapted = replace(adapted, order=order)
            consume(adapted)
            current = ThreadedCampaignState(after_campaign, current.threads)

        sampled = simulate_campaign_week(
            current.campaign, campaign_parameters, options, select_instance, rng,
            week_index=week_index, on_applied_event=after_sampled_event,
        )
        current = ThreadedCampaignState(sampled.state, current.threads)
        event_rows = cursor.trace[week_start:]
        weekly.append({
            "weekIndex": week_index, "sharesBefore": before_week,
            **({"sharesBeforeFade": before_fade} if persuasion_retention != 1.0 else {}),
            "sharesAfter": dict(cursor.shares),
            "activeCandidates": sorted(cursor.active - {"abstention", "other"}),
            "eventOccurrenceIds": [row["occurrenceId"] for row in event_rows],
            "attention": dict(cursor.attention),
            "requestedCampaignEvents": sampled.requested_count,
            "campaignSampling": sampled.diagnostics(),
        })

    path_record = [event.to_dict() for event in cursor.adapted_path]
    unknown_overlays = set(response_overlays or {}) - {event.occurrence_id for event in cursor.adapted_path}
    unknown_dates = set(event_dates or {}) - {event.occurrence_id for event in cursor.adapted_path}
    unknown_intensities = set(impact_intensities or {}) - {event.occurrence_id for event in cursor.adapted_path}
    unknown_rows = set(cursor.structural_rows) - {event.occurrence_id for event in cursor.adapted_path}
    if unknown_overlays or unknown_dates or unknown_intensities or unknown_rows:
        raise ValueError("scenario inputs reference occurrences that were not generated")
    replay_record = run_scenario(
        baseline, cursor.adapted_path, weeks=weeks,
        event_impacts=cursor.impact_inputs,
        structural_rows=cursor.structural_rows,
        attention_decay=attention_decay,
        zero_persuasion=not persuasion_enabled,
        generator_provenance=generator_provenance,
        path_id=path_id,
        impact_source_version="coupled-path-stored-event-inputs-v1",
        scenario_metadata={"mode": "coupled_path_opinion_replay"},
    )
    statuses = [str(row["response"]["status"]) for row in cursor.trace]
    record = {
        "schemaVersion": 1,
        "productLabel": "coupled conditional path simulation; not a forecast",
        "shareBasis": "registered_voters",
        "choiceUniverseVersion": baseline.choice_universe_version,
        "pathId": path_id,
        "seed": seed,
        "impactSampling": impact_sampling,
        "persuasionEnabled": persuasion_enabled,
        "impactSeed": selected_impact_seed,
        "baseline": baseline.to_dict(),
        "generatorProvenance": dict(generator_provenance or {}),
        "campaignParameters": {
            "eventsPerWeek": campaign_parameters.events_per_week,
            "eventTypeProbabilities": dict(campaign_parameters.event_type_probabilities),
            "scope": campaign_parameters.scope.value,
        },
        "eventPath": path_record,
        "pathHash": _hash_json(path_record),
        "scenarioInputs": {
            "eventImpacts": cursor.impact_inputs,
            "structuralRows": cursor.structural_rows,
            **({"personaPanel": {
                "personaIds": list(initial_panel.persona_ids),
                "choices": list(initial_panel.choices),
                "weights": dict(initial_panel.weights),
                "initialStates": deepcopy(initial_panel.states),
                "initialFingerprint": initial_panel.fingerprint(),
                "finalStates": deepcopy(persona_panel.states),
                "finalFingerprint": persona_panel.fingerprint(),
                "weightBasis": initial_panel.weight_basis,
                **({"persuasionRetention": persuasion_retention} if persuasion_retention != 1.0 else {}),
            }} if initial_panel is not None and persona_panel is not None else {}),
        },
        "eventTrace": cursor.trace,
        "weekly": weekly,
        "impactCoverage": {
            "eventCount": len(statuses),
            "selectedImpactCount": sum(status.startswith("selected_") for status in statuses),
            "selectedZeroIntensityControlCount": sum(row["response"]["status"].startswith("selected_") and row.get("impactIntensity") == "zero" for row in cursor.trace),
            "selectedNonzeroIntensityImpactCount": sum(row["response"]["status"].startswith("selected_") and row.get("impactIntensity") != "zero" for row in cursor.trace),
            "unavailableImpactCount": statuses.count("impact_unavailable"),
            "suppressedImpactCount": statuses.count("impact_suppressed_zero_comparator"),
            "structuralOnlyCount": statuses.count("structural_transfer_only"),
            "rosterOnlyCount": statuses.count("roster_transition_only"),
            "claimBoundary": "unavailable impacts are not zero effects",
        },
        "opinionReplayRecord": replay_record,
        "finalCampaignState": {
            "activeCandidates": sorted(cursor.active - {"abstention", "other"}),
            "threadCount": len(current.threads),
        },
        "attentionDecay": float(attention_decay),
        "opinionSharesPassedToEventOptionPolicy": True,
        "opinionResponseMechanism": ("stateful_weighted_persona_panel_with_explicit_exposure" if persona_panel is not None
                                     else "precomputed_aggregate_delta"),
        "pathDependencePolicy": "the supplied valid_events callback determines whether shares change event eligibility; this run records that callback provenance",
        "opinionStream": "deterministic reducer; generator stream seed is recorded separately",
    }
    record["recordHash"] = _hash_json(record)
    return record


def run_coupled_path_pair(*args, **kwargs) -> dict[str, object]:
    """Run common-seed selected and zero-persuasion paths as one paired record.

    Event generation is rerun with the same campaign and impact seeds. If the
    caller's eligibility callback depends on current shares, the resulting
    event paths may diverge; the record makes that divergence measurable.
    Structural roster changes and their transfer rows remain active in both.
    """
    if "persuasion_enabled" in kwargs:
        raise ValueError("run_coupled_path_pair owns persuasion_enabled")
    original_panel = kwargs.pop("persona_panel", None)
    if original_panel is not None:
        kwargs["persona_panel"] = deepcopy(original_panel)
    selected = run_coupled_path(*args, **kwargs, persuasion_enabled=True)
    if original_panel is not None:
        kwargs["persona_panel"] = deepcopy(original_panel)
    comparator = run_coupled_path(*args, **kwargs, persuasion_enabled=False)
    selected_ids = [str(row["occurrenceId"]) for row in selected["eventPath"]]
    comparator_ids = [str(row["occurrenceId"]) for row in comparator["eventPath"]]
    shared = 0
    for left, right in zip(selected_ids, comparator_ids):
        if left != right:
            break
        shared += 1
    pair = {
        "schemaVersion": 1,
        "comparisonLabel": "model-conditional selected-impact vs zero-persuasion coupled paths",
        "seed": selected["seed"],
        "selected": selected,
        "zeroPersuasion": comparator,
        "pathComparison": {
            "selectedOccurrenceIds": selected_ids,
            "zeroPersuasionOccurrenceIds": comparator_ids,
            "samePath": selected_ids == comparator_ids,
            "sharedPrefixLength": shared,
            "claimBoundary": "when event eligibility depends on opinion shares, the two runs are path-level sensitivities, not a same-path causal contrast",
        },
        "finalShareDifference": {
            choice: float(selected["weekly"][-1]["sharesAfter"].get(choice, 0.0))
            - float(comparator["weekly"][-1]["sharesAfter"].get(choice, 0.0))
            for choice in selected["baseline"]["shares"]
        } if selected["weekly"] else {},
    }
    pair["recordHash"] = _hash_json(pair)
    return pair


def _one_event_input(value: Mapping[str, object] | None, occurrence_id: str) -> dict[str, object]:
    return {occurrence_id: value[occurrence_id]} if value and occurrence_id in value else {}


def _transition_dict(result: TransitionResult) -> dict[str, object]:
    return {
        "label": result.label,
        "effectiveMatrix": result.effective_matrix,
        "contributions": result.contributions,
        "netChange": result.net_change,
        "activeChoicesAfter": sorted(result.active_choices),
    }


def _hash_json(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()
