"""Versioned adapter and deterministic runner for conditional opinion scenarios.

This module composes the frozen typed event generator with the registered-voter
baseline and conserving transfer reducer. It never feeds opinion state back to
event generation and never chooses a non-zero response from an event type alone.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import math
from typing import Any, Mapping, Sequence

from scripts.trajectories.event_threads import (
    EventThread, ThreadedCampaignState, ThreadedEvent, advance_thread,
    apply_threaded_event, start_thread,
)
from scripts.trajectories.ontology import (
    CampaignState, CandidateStatus, EVENT_FAMILIES, LEGAL_EVENT_FLOW,
    PROCESS_EVENT_TYPES, EventTemplate, apply_event, build_event,
)
from scripts.trajectories.opinion_baseline import OpinionBaseline
from scripts.trajectories.opinion_transition import (
    TransitionResult, activate_candidate, apply_aggregate_delta, apply_withdrawal,
    scale_unmodeled_other_delta,
)
from scripts.trajectories.obsv_runtime import lookup_event_impacts, _parse_timestamp
from scripts.trajectories.impact_context import context_key, event_context_key


ADAPTER_VERSION = "weekly-event-adapter-v1"
RUN_SCHEMA_VERSION = 4
ORIGINS = frozenset({"planned_sequence", "campaign_dependent"})
OVERLAY_BASES = frozenset({"observed_evidence", "analyst_assumption"})
IMPACT_INTENSITIES = frozenset({"zero", "ordinary", "high", "extreme"})


@dataclass(frozen=True, slots=True)
class PathInputEvent:
    """One typed generator or supplied-path occurrence in application order."""

    event: EventTemplate | ThreadedEvent
    origin: str

    @property
    def template(self) -> EventTemplate:
        return self.event.event if isinstance(self.event, ThreadedEvent) else self.event


@dataclass(frozen=True, slots=True)
class AdaptedEvent:
    """Versioned event record with campaign roster snapshots from replay."""

    path_id: str
    week_index: int
    order: int
    origin: str
    occurrence_id: str
    generation_key: str
    event_type: str
    actors: tuple[str, ...]
    targets: tuple[str, ...]
    subject_id: str | None
    details: Mapping[str, object]
    active_before: tuple[str, ...]
    active_after: tuple[str, ...]
    event_date: str | None = None
    response_overlay: Mapping[str, Mapping[str, object]] | None = None
    impact_intensity: str | None = None
    impact_intensity_basis: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "pathId": self.path_id,
            "weekIndex": self.week_index,
            "order": self.order,
            "origin": self.origin,
            "occurrenceId": self.occurrence_id,
            "generationKey": self.generation_key,
            "eventType": self.event_type,
            "actors": list(self.actors),
            "targets": list(self.targets),
            "subjectId": self.subject_id,
            "details": dict(self.details),
            "activeRosterBefore": list(self.active_before),
            "activeRosterAfter": list(self.active_after),
            "eventDate": self.event_date,
            "responseOverlay": {
                key: dict(value) for key, value in (self.response_overlay or {}).items()
            },
            **({"impactIntensity": self.impact_intensity,
                "impactIntensityBasis": self.impact_intensity_basis}
               if self.impact_intensity is not None else {}),
        }


def adapt_typed_path(
    initial_state: ThreadedCampaignState,
    path_id: str,
    events: Sequence[PathInputEvent],
    *,
    response_overlays: Mapping[str, Mapping[str, Mapping[str, object]]] | None = None,
    event_dates: Mapping[str, str | None] | None = None,
    impact_intensities: Mapping[str, str] | None = None,
) -> tuple[AdaptedEvent, ...]:
    """Validate and replay a supplied or generated ordered typed event path.

    Caller order must already match the generator contract: planned events first,
    then campaign-dependent events, with contiguous order indices within a week.
    The adapter obtains each before/after roster by replaying the frozen event
    rules; it does not infer a structural change from a summary trace.
    """
    if not isinstance(path_id, str) or not path_id.strip():
        raise ValueError("path_id must be non-empty")
    current = initial_state
    result: list[AdaptedEvent] = []
    prior_week = -1
    expected_order = 0
    sampled_seen = False
    current_origin_week: int | None = None
    overlays = response_overlays or {}
    dates = event_dates or {}
    intensity_overrides = impact_intensities or {}
    seen_occurrences: set[str] = set()
    for item in events:
        if item.origin not in ORIGINS:
            raise ValueError(f"unsupported event origin: {item.origin!r}")
        event = item.template
        if event.week_index is None:
            raise ValueError("every path event requires week_index")
        week = event.week_index
        if week < prior_week:
            raise ValueError("event path weeks must be chronological")
        if week != current_origin_week:
            current_origin_week = week
            expected_order = 0
            sampled_seen = False
        if item.origin == "campaign_dependent":
            sampled_seen = True
        elif sampled_seen:
            raise ValueError("planned events must precede campaign-dependent events within a week")
        if not event.occurrence_id or not event.generation_key:
            raise ValueError("supplied and generated path events require stable occurrence and generation keys")
        if event.occurrence_id in seen_occurrences:
            raise ValueError(f"duplicate occurrence ID in path: {event.occurrence_id}")
        seen_occurrences.add(event.occurrence_id)
        before = _active_candidates(current.campaign)
        if isinstance(item.event, ThreadedEvent):
            current = apply_threaded_event(current, item.event, week_index=week)
        elif str(event.event_type) in PROCESS_EVENT_TYPES:
            raise ValueError(
                f"threaded event {event.occurrence_id!r} must include its typed ThreadedEvent metadata"
            )
        else:
            campaign = apply_event(current.campaign, event, week_index=week)
            current = ThreadedCampaignState(campaign, current.threads)
        after = _active_candidates(current.campaign)
        overlay = _validate_overlay(overlays.get(event.occurrence_id, {}))
        overlay_intensity = overlay.get("intensity", {}).get("value")
        explicit_intensity = intensity_overrides.get(event.occurrence_id)
        intensity = explicit_intensity or overlay_intensity or "ordinary"
        if intensity not in IMPACT_INTENSITIES:
            raise ValueError(
                f"impact intensity for {event.occurrence_id!r} must be one of {sorted(IMPACT_INTENSITIES)}"
            )
        intensity_basis = (
            "scenario_assumption" if explicit_intensity is not None
            else overlay.get("intensity", {}).get("basis", "default_ordinary")
        )
        event_date = dates.get(event.occurrence_id)
        if event_date is not None:
            if not isinstance(event_date, str):
                raise ValueError(f"event date for {event.occurrence_id!r} must be an ISO date or null")
            try:
                date.fromisoformat(event_date)
            except ValueError as exc:
                raise ValueError(f"event date for {event.occurrence_id!r} must be YYYY-MM-DD") from exc
        result.append(AdaptedEvent(
            path_id=path_id,
            week_index=week,
            order=expected_order,
            origin=item.origin,
            occurrence_id=event.occurrence_id,
            generation_key=event.generation_key,
            event_type=str(event.event_type),
            actors=event.actors,
            targets=event.targets,
            subject_id=event.subject_id,
            details=dict(event.details),
            active_before=before,
            active_after=after,
            event_date=event_date,
            response_overlay=overlay,
            impact_intensity=str(intensity),
            impact_intensity_basis=str(intensity_basis),
        ))
        expected_order += 1
        prior_week = week
    unknown_overlay_ids = set(overlays) - seen_occurrences
    if unknown_overlay_ids:
        raise ValueError(f"response overlays reference unknown occurrences: {sorted(unknown_overlay_ids)}")
    unknown_date_ids = set(dates) - seen_occurrences
    if unknown_date_ids:
        raise ValueError(f"event dates reference unknown occurrences: {sorted(unknown_date_ids)}")
    unknown_intensity_ids = set(intensity_overrides) - seen_occurrences
    if unknown_intensity_ids:
        raise ValueError(f"impact intensities reference unknown occurrences: {sorted(unknown_intensity_ids)}")
    return tuple(result)


def reconstruct_generated_demo_path(
    initial_state: ThreadedCampaignState,
    generated_result: Mapping[str, object],
    *,
    response_overlays: Mapping[str, Mapping[str, Mapping[str, object]]] | None = None,
) -> tuple[AdaptedEvent, ...]:
    """Rehydrate the demo's serialized event trace into typed events and replay it.

    The event generator's ``weeksTrace`` records remain untouched. Planned
    thread metadata is reconstructed from the registered ontology and current
    thread state; unknown response context stays absent.
    """
    weeks = generated_result.get("weeksTrace")
    path_id = generated_result.get("pathId")
    if not isinstance(weeks, Sequence) or isinstance(weeks, (str, bytes)):
        raise ValueError("generated result must contain weeksTrace")
    if not isinstance(path_id, str) or not path_id:
        raise ValueError("generated result must contain pathId")
    current = initial_state
    typed: list[PathInputEvent] = []
    for week_record in weeks:
        if not isinstance(week_record, Mapping):
            raise ValueError("weeksTrace entries must be mappings")
        week = week_record.get("week")
        if type(week) is not int or week < 0:
            raise ValueError("generated week index must be a non-negative integer")
        for field, origin in (("planned", "planned_sequence"), ("sampled", "campaign_dependent")):
            records = week_record.get(field, ())
            if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
                raise ValueError(f"generated {field} events must be a sequence")
            for index, record in enumerate(records):
                if not isinstance(record, Mapping):
                    raise ValueError("generated event entries must be mappings")
                expected_order = index if origin == "planned_sequence" else len(week_record.get("planned", ())) + index
                if record.get("order") != expected_order:
                    raise ValueError("generated event order conflicts with planned-before-sampled ordering")
                event = _event_from_record(record, week)
                if origin == "planned_sequence" and str(event.event_type) in PROCESS_EVENT_TYPES:
                    typed_event = _threaded_from_record(current, event)
                    current = apply_threaded_event(current, typed_event, week_index=week)
                    typed.append(PathInputEvent(typed_event, origin))
                else:
                    campaign = apply_event(current.campaign, event, week_index=week)
                    current = ThreadedCampaignState(campaign, current.threads)
                    typed.append(PathInputEvent(event, origin))
        declared_active = week_record.get("activeCandidates")
        if declared_active is not None and tuple(sorted(declared_active)) != _active_candidates(current.campaign):
            raise ValueError(f"generated active roster does not reconcile after week {week}")
    return adapt_typed_path(
        initial_state, path_id, typed, response_overlays=response_overlays,
    )


def _event_from_record(record: Mapping[str, object], week: int) -> EventTemplate:
    try:
        record_week = record.get("week", week)
        if record_week != week:
            raise ValueError("event week does not match its containing week")
        return build_event(
            str(record["type"]),
            actors=tuple(record.get("actors", ())),
            targets=tuple(record.get("targets", ())),
            occurrence_id=str(record["occurrenceId"]),
            generation_key=str(record["generationKey"]),
            subject_id=record.get("subjectId") if isinstance(record.get("subjectId"), str) else None,
            week_index=week,
            details=record.get("details", {}) if isinstance(record.get("details", {}), Mapping) else {},
        )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"incomplete generated event record: {exc}") from exc


def _threaded_from_record(state: ThreadedCampaignState, event: EventTemplate) -> ThreadedEvent:
    kind = str(event.event_type)
    thread_id = event.subject_id
    if not thread_id:
        raise ValueError("threaded generated event requires subject_id")
    family = EVENT_FAMILIES.get(kind)
    if family is None:
        raise ValueError(f"no registered event family for threaded event {kind!r}")
    if kind in LEGAL_EVENT_FLOW:
        transitions = LEGAL_EVENT_FLOW[kind]
        existing = next((thread for thread in state.threads if thread.thread_id == thread_id), None)
        if existing is None:
            stage = next((after for before, after in transitions if before is None), None)
            if stage is None:
                raise ValueError(f"threaded follow-up {kind!r} has no existing thread {thread_id!r}")
            return start_thread(
                event, thread_id=thread_id, family=family, stage=stage,
                participants=event.actors, available_from_week=event.week_index or 0,
            )
        next_stage = next((after for before, after in transitions if before == existing.stage), None)
        if next_stage is None:
            raise ValueError(f"event {kind!r} cannot advance thread {thread_id!r} from {existing.stage!r}")
        return advance_thread(
            event, existing, stage=next_stage,
            available_from_week=event.week_index or 0,
        )
    thread = next((thread for thread in state.threads if thread.thread_id == thread_id), None)
    if thread is not None:
        raise ValueError(f"non-process thread {thread_id!r} is already present")
    return start_thread(
        event, thread_id=thread_id, family=family, stage="reported",
        participants=event.actors, available_from_week=event.week_index or 0,
    )


def run_scenario(
    baseline: OpinionBaseline,
    events: Sequence[AdaptedEvent],
    *,
    weeks: int,
    event_impacts: Mapping[str, Mapping[str, object]] | None = None,
    structural_rows: Mapping[str, Mapping[str, Mapping[str, float]]] | None = None,
    attention_decay: float = 0.5,
    zero_persuasion: bool = False,
    generator_provenance: Mapping[str, object] | None = None,
    valid_other_fraction: float | None = None,
    path_id: str | None = None,
    impact_source_version: str | None = None,
    scenario_metadata: Mapping[str, object] | None = None,
    _legacy_v4_replay: bool = False,
    _replaying_saved_record: bool = False,
) -> dict[str, object]:
    """Replay opinions over one immutable path and return a reproducible run record."""
    if type(weeks) is not int or weeks < 0:
        raise ValueError("weeks must be a non-negative integer")
    if not math.isfinite(float(attention_decay)) or not 0 <= attention_decay <= 1:
        raise ValueError("attention_decay must be finite and between 0 and 1")
    choices = tuple(baseline.shares)
    if set(choices) != set(baseline.shares):
        raise ValueError("baseline choices must be unique")
    active = frozenset((*baseline.active_candidates, "abstention", "other"))
    shares = dict(baseline.shares)
    if any(item.week_index >= weeks for item in events):
        raise ValueError("event path contains an occurrence outside the scenario horizon")
    _validate_adapted_order(events)
    row_map = structural_rows or {}
    event_ids = {item.occurrence_id for item in events}
    if set(row_map) - event_ids:
        raise ValueError("selected responses or structural rows reference unknown occurrences")
    impact_map = ({key: dict(value) for key, value in event_impacts.items()}
                  if event_impacts is not None else lookup_event_impacts(
                      events, choices, choice_universe_version=baseline.choice_universe_version,
                  ))
    if set(impact_map) - event_ids:
        raise ValueError("obsv impact inputs reference unknown occurrences")
    missing_impact_rows = event_ids - set(impact_map)
    if missing_impact_rows:
        raise ValueError(f"obsv impact inputs omit path occurrences: {sorted(missing_impact_rows)}")
    if not _replaying_saved_record:
        for item in events:
            selected = impact_map[item.occurrence_id]
            if selected.get("status") == "assumed_aggregate_impact":
                if (selected.get("eventType") != item.event_type or selected.get("evidenceGrade") != "analyst_scenario_assumption"
                        or not isinstance(selected.get("basis"), str) or len(selected["basis"].strip()) < 20):
                    raise ValueError("assumed impacts require an event type, explicit assumption grade and substantive basis")
                if item.impact_intensity == "zero" and any(float(value) != 0 for value in selected.get("delta", {}).values()):
                    raise ValueError("zero-intensity impact must be identity")
            if selected.get("status") in {"selected_obsv_case", "selected_hierarchical_impact"} and selected.get("eventType") != item.event_type:
                raise ValueError("selected impact event type does not match the event")
            if item.impact_intensity == "zero" and selected.get("status") in {"selected_obsv_case", "selected_hierarchical_impact"} and any(float(value) != 0 for value in selected.get("delta", {}).values()):
                raise ValueError("zero-intensity impact must be identity")
            if selected.get("status") == "selected_obsv_mean":
                raise ValueError("legacy category-average impacts are available only for saved-record replay")
            if selected.get("status") == "selected_obsv_panel_response":
                if (selected.get("eventType") != item.event_type
                        or selected.get("impactIntensity") != item.impact_intensity
                        or selected.get("evidenceGrade") != "synthetic_scenario"):
                    raise ValueError("stateful OBSV panel response must match event type, intensity and evidence grade")
            if selected.get("status") == "selected_obsv_case":
                kind = selected.get("matchKind")
                if kind == "exact_occurrence":
                    if item.occurrence_id not in {selected.get("caseId"), selected.get("sourceEventId"), selected.get("sourceOccurrenceId")}:
                        raise ValueError("legacy exact impact must share the event occurrence identity")
                elif kind == "reviewed_analogue":
                    reviewer, rationale, reviewed = selected.get("matchReviewer"), selected.get("matchRationale"), selected.get("matchReviewedAt")
                    if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(rationale, str) or len(rationale.strip()) < 20 or not isinstance(reviewed, str):
                        raise ValueError("legacy analogue impact requires explicit reviewer, timestamp and rationale")
                    _parse_timestamp(reviewed, "legacy analogue reviewedAt")
                else:
                    raise ValueError("legacy impact requires exact occurrence identity or reviewed analogue")
            if selected.get("status") != "selected_hierarchical_impact":
                continue
            intensity = selected.get("impactIntensity")
            if intensity != item.impact_intensity:
                raise ValueError("selected hierarchical impact intensity does not match the event")
            if intensity == "zero":
                if any(float(value) != 0 for value in selected.get("delta", {}).values()):
                    raise ValueError("zero-intensity impact must be identity")
            elif context_key(selected.get("contextBinding")) != event_context_key(item.actors, item.targets, item.details, item.week_index, item.event_date, item.subject_id):
                raise ValueError("selected hierarchical impact lacks matching reviewed event context")
            else:
                binding = selected["contextBinding"]
                if selected.get("matchReviewedAt") != binding["reviewedAt"] or selected.get("matchReviewer") != binding["reviewer"]:
                    raise ValueError("selected hierarchical impact has inconsistent context review provenance")

    current_week = 0
    weekly: list[dict[str, object]] = []
    event_records: list[dict[str, object]] = []
    attention: dict[str, float] = {}
    cursor = 0
    active_by_candidate = set(active)
    for week_index in range(weeks):
        for occurrence_id in tuple(attention):
            attention[occurrence_id] *= attention_decay
        before_week = dict(shares)
        processed: list[dict[str, object]] = []
        while cursor < len(events) and events[cursor].week_index == week_index:
            item = events[cursor]
            before_event = dict(shares)
            active_before = frozenset(active_by_candidate)
            expected_before = frozenset((*item.active_before, "abstention", "other"))
            if active_before != expected_before:
                raise ValueError(f"adapter roster mismatch before {item.occurrence_id!r}")
            transition_trace: list[dict[str, object]] = []
            roster_transition_trace: list[dict[str, object]] = []
            row_choices = row_map.get(item.occurrence_id, {})
            removed = sorted(set(item.active_before) - set(item.active_after))
            added = sorted(set(item.active_after) - set(item.active_before))
            if len(removed) > 1 or len(added) > 1:
                raise ValueError("one event may change at most one candidate status in this release")
            for candidate in removed:
                row = row_choices.get(candidate)
                outcome = apply_withdrawal(
                    shares, candidate, active_by_candidate,
                    row=row, choices=choices,
                )
                shares = outcome.shares
                active_by_candidate = set(outcome.active_choices)
                transition = _transition_dict(outcome)
                transition_trace.append(transition)
                roster_transition_trace.append(transition)
            for candidate in added:
                outcome = activate_candidate(shares, candidate, active_by_candidate, choices=choices)
                shares = outcome.shares
                active_by_candidate = set(outcome.active_choices)
                transition = _transition_dict(outcome)
                transition_trace.append(transition)
                roster_transition_trace.append(transition)

            selected = dict(impact_map[item.occurrence_id])
            if removed or added:
                # Structural share routing happened above. It is the only use
                # of a transfer row. Candidate activation changes roster state
                # but does not use a persuasion transfer matrix either.
                response_status = "structural_transfer_only" if removed else "roster_transition_only"
                response_transition = transition_trace[-1]
            elif selected.get("status") in {
                "selected_obsv_case", "selected_obsv_mean", "selected_obsv_panel_response", "selected_hierarchical_impact", "assumed_aggregate_impact",
            } and not zero_persuasion:
                legacy_mean = selected.get("status") == "selected_obsv_mean"
                applied_delta, delta_scale = scale_unmodeled_other_delta(
                    selected["delta"], shares, treatment=selected.get("otherChoiceTreatment"),
                )
                outcome = apply_aggregate_delta(
                    shares, applied_delta, active_by_candidate,
                    choices=choices,
                    label=("analyst_assumed_aggregate_impact" if selected.get("status") == "assumed_aggregate_impact" else
                           "stateful_persona_panel_aggregate" if selected.get("status") == "selected_obsv_panel_response" else
                           "precomputed_obsv_mean" if legacy_mean else
                           "precomputed_hierarchical_type_intensity" if selected.get("status") == "selected_hierarchical_impact" else
                           "precomputed_obsv_occurrence_case"),
                )
                shares = dict(outcome["shares"])
                response_transition = {
                    "label": outcome["label"],
                    "kind": "aggregate_share_delta",
                    "sharesBefore": dict(before_event),
                    "sharesAfter": dict(shares),
                    "delta": dict(outcome["delta"]),
                    "sourceDelta": dict(selected["delta"]),
                    "representedPopulationScale": delta_scale,
                }
                transition_trace.append(response_transition)
                response_status = selected.get("status")
            elif zero_persuasion and selected.get("status") in {
                "selected_obsv_case", "selected_obsv_mean", "selected_obsv_panel_response", "selected_hierarchical_impact", "assumed_aggregate_impact",
            }:
                response_status = "selected_zero"
                response_transition = {
                    "label": "zero_persuasion_comparison",
                    "kind": "identity",
                    "sharesBefore": dict(shares), "sharesAfter": dict(shares),
                    "delta": {choice: 0.0 for choice in choices},
                }
            else:
                response_status = "impact_unavailable"
                response_transition = {
                    "label": "no_compatible_precomputed_impact",
                    "kind": "identity",
                    "sharesBefore": dict(shares), "sharesAfter": dict(shares),
                    "delta": {choice: 0.0 for choice in choices},
                }
            attention[item.occurrence_id] = 1.0
            response_record = {
                "status": response_status,
                "eventType": selected.get("eventType", item.event_type),
                "category": selected.get("category"),
                "reason": selected.get("reason"),
                "basis": selected.get("basis"),
                "evidenceGrade": selected.get("evidenceGrade"),
                "sourceArtifactSha256": selected.get("sourceArtifactSha256"),
                "impact": selected.get("delta") if response_status in {
                    "selected_obsv_case", "selected_obsv_mean", "selected_obsv_panel_response", "selected_hierarchical_impact", "assumed_aggregate_impact",
                } else None,
                "appliedImpact": response_transition.get("delta") if response_status in {
                    "selected_obsv_case", "selected_obsv_mean", "selected_obsv_panel_response", "selected_hierarchical_impact", "assumed_aggregate_impact",
                } else None,
                "representedPopulationScale": response_transition.get("representedPopulationScale", 1.0),
                "transition": response_transition,
            }
            if _legacy_v4_replay or selected.get("status") == "selected_obsv_mean":
                # Preserve the response shape of saved v4 grid-mean records.
                response_record = {
                    "status": response_status,
                    "eventType": selected.get("eventType", item.event_type),
                    "category": selected.get("category"),
                    "reason": selected.get("reason"),
                    "basis": selected.get("basis"),
                    "evidenceGrade": selected.get("evidenceGrade"),
                    "sourceOccurrenceCount": selected.get("sourceOccurrenceCount"),
                    "sourceArtifactSha256": selected.get("sourceArtifactSha256"),
                    "impact": selected.get("delta") if response_status == "selected_obsv_mean" else None,
                    "transition": response_transition,
                }
            else:
                response_record.update({
                    "sourceCatalogVersion": selected.get("sourceCatalogVersion"),
                    "sourceCatalogSha256": selected.get("sourceCatalogSha256"),
                    "sourceCaseId": selected.get("caseId"),
                    "sourceTitle": selected.get("sourceTitle"),
                    "matchKind": selected.get("matchKind"),
                    "matchRationale": selected.get("matchRationale"),
                    "matchReviewer": selected.get("matchReviewer"),
                    "matchReviewedAt": selected.get("matchReviewedAt"),
                    **({"contextBinding": selected["contextBinding"]} if selected.get("contextBinding") is not None else {}),
                    "dataCutoff": selected.get("dataCutoff"),
                })
                if selected.get("matcherVersion") is not None:
                    response_record.update({
                        "matcherVersion": selected.get("matcherVersion"),
                        "matchScore": selected.get("matchScore"),
                        "matchEvidence": selected.get("matchEvidence", []),
                    })
                if selected.get("status") == "selected_hierarchical_impact":
                    response_record.update({
                        "impactIntensity": selected.get("impactIntensity"),
                        "impactIntensityBasis": selected.get("impactIntensityBasis"),
                        "hierarchyScope": selected.get("hierarchyScope"),
                        "lowerDelta": selected.get("lowerDelta"),
                        "upperDelta": selected.get("upperDelta"),
                    })
            record = {
                **item.to_dict(),
                "sharesBefore": before_event,
                "sharesAfter": dict(shares),
                "structuralTransitions": roster_transition_trace,
                "response": response_record,
                "attention": attention[item.occurrence_id],
            }
            event_records.append(record)
            processed.append(record)
            cursor += 1
        weekly.append({
            "weekIndex": week_index,
            "sharesBefore": before_week,
            "sharesAfter": dict(shares),
            "activeCandidates": sorted(active_by_candidate - {"abstention", "other"}),
            "eventOccurrenceIds": [record["occurrenceId"] for record in processed],
            "attention": dict(attention),
        })
    if cursor != len(events):
        raise ValueError("event path was not fully consumed")
    valid_view = _valid_vote_view_for_states(weekly, baseline, valid_other_fraction)
    record: dict[str, object] = {
        "schemaVersion": RUN_SCHEMA_VERSION,
        "productLabel": "conditional scenario simulation; not a forecast",
        "shareBasis": "registered_voters",
        "choiceUniverseVersion": baseline.choice_universe_version,
        "baseline": baseline.to_dict(),
        "generatorProvenance": dict(generator_provenance or {}),
        "calendar": dict(generator_provenance.get("calendar", {})) if generator_provenance else {},
        "scenarioMode": (generator_provenance or {}).get("scenarioMode", "supplied_typed_path"),
        "opinionRandomStream": "none; reducer is deterministic",
        "adapterVersion": ADAPTER_VERSION,
        "impactSourceVersion": impact_source_version,
        "scenarioMetadata": dict(scenario_metadata or {}),
        "pathId": events[0].path_id if events else path_id,
        "pathHash": _hash_json([event.to_dict() for event in events]),
        "eventPath": [event.to_dict() for event in events],
        "scenarioInputs": {
            "eventImpacts": {key: dict(value) for key, value in impact_map.items()},
            "structuralRows": {key: {candidate: dict(row) for candidate, row in value.items()}
                               for key, value in row_map.items()},
        },
        "eventTrace": event_records,
        "weekly": weekly,
        "attentionDecay": float(attention_decay),
        "zeroPersuasionComparison": bool(zero_persuasion),
        "validVoteView": valid_view,
        "validOtherFraction": valid_other_fraction,
        "comparisonInvariant": {
            "eventPathHash": _hash_json([event.to_dict() for event in events]),
            "baselineHash": _hash_json(baseline.to_dict()),
            "onlySelectedObsvImpactsVary": not any(row.get("status") == "assumed_aggregate_impact" for row in impact_map.values()),
        },
    }
    record["recordHash"] = _hash_json(record)
    return record


def compare_scenarios(
    baseline: OpinionBaseline,
    events: Sequence[AdaptedEvent],
    *,
    weeks: int,
    event_impacts: Mapping[str, Mapping[str, object]] | None = None,
    structural_rows: Mapping[str, Mapping[str, Mapping[str, float]]] | None = None,
    attention_decay: float = 0.5,
    generator_provenance: Mapping[str, object] | None = None,
    valid_other_fraction: float | None = None,
    path_id: str | None = None,
    impact_source_version: str | None = None,
    scenario_metadata: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Compare selected precomputed obsv impacts with zero impact on one path."""
    selected_impacts = ({key: dict(value) for key, value in event_impacts.items()}
                        if event_impacts is not None
                        else lookup_event_impacts(
                            events, tuple(baseline.shares),
                            choice_universe_version=baseline.choice_universe_version,
                        ))
    # Resolve any neutral withdrawal defaults once from the zero-impact path,
    # then persist those same rows into both runs. Otherwise each run would
    # recompute its proportional default from different pre-withdrawal shares,
    # confounding the ordinary-impact comparison with a changed transfer row.
    fixed_structural_rows = {
        event_id: {candidate: dict(row) for candidate, row in rows.items()}
        for event_id, rows in (structural_rows or {}).items()
    }
    zero = run_scenario(
        baseline, events, weeks=weeks, event_impacts=selected_impacts,
        structural_rows=fixed_structural_rows, attention_decay=attention_decay,
        zero_persuasion=True, generator_provenance=generator_provenance,
        valid_other_fraction=valid_other_fraction, path_id=path_id,
        impact_source_version=impact_source_version,
        scenario_metadata=scenario_metadata,
    )
    for event in zero["eventTrace"]:
        item = next(path_event for path_event in events if path_event.occurrence_id == event["occurrenceId"])
        removed = sorted(set(item.active_before) - set(item.active_after))
        if not removed:
            continue
        transition = next(
            row for row in event["structuralTransitions"]
            if row.get("label") in {"neutral_proportional_default", "custom_withdrawal"}
        )
        matrix = transition.get("effectiveMatrix")
        for candidate in removed:
            if candidate not in fixed_structural_rows.get(item.occurrence_id, {}):
                if not isinstance(matrix, Mapping) or not isinstance(matrix.get(candidate), Mapping):
                    raise ValueError(f"cannot pin withdrawal row for {item.occurrence_id!r}/{candidate!r}")
                fixed_structural_rows.setdefault(item.occurrence_id, {})[candidate] = dict(matrix[candidate])

    selected = run_scenario(
        baseline, events, weeks=weeks, event_impacts=selected_impacts,
        structural_rows=fixed_structural_rows, attention_decay=attention_decay,
        generator_provenance=generator_provenance,
        valid_other_fraction=valid_other_fraction, path_id=path_id,
        impact_source_version=impact_source_version,
        scenario_metadata=scenario_metadata,
    )
    zero = run_scenario(
        baseline, events, weeks=weeks, event_impacts=selected_impacts,
        structural_rows=fixed_structural_rows, attention_decay=attention_decay,
        zero_persuasion=True, generator_provenance=generator_provenance,
        valid_other_fraction=valid_other_fraction, path_id=path_id,
        impact_source_version=impact_source_version,
        scenario_metadata=scenario_metadata,
    )
    differences: list[dict[str, object]] = []
    zero_by_week = {week["weekIndex"]: week for week in zero["weekly"]}
    for selected_week in selected["weekly"]:
        zero_week = zero_by_week[selected_week["weekIndex"]]
        selected_shares = selected_week["sharesAfter"]
        zero_shares = zero_week["sharesAfter"]
        differences.append({
            "weekIndex": selected_week["weekIndex"],
            "registeredVoterPercentagePoints": {
                choice: (selected_shares[choice] - zero_shares[choice]) * 100
                for choice in selected_shares
            },
        })
    return {
        "comparisonType": ("model_conditional_same_path_analyst_assumption_sensitivity"
                           if any(row.get("status") == "assumed_aggregate_impact" for row in selected_impacts.values())
                           else "model_conditional_same_path_obsv_impact_sensitivity"),
        "invariant": {
            "baselineHash": selected["comparisonInvariant"]["baselineHash"],
            "eventPathHash": selected["comparisonInvariant"]["eventPathHash"],
            "generatorProvenance": dict(generator_provenance or {}),
            "structuralRowsHeldFixed": True,
            "attentionDecayHeldFixed": True,
        },
        "selectedScenario": selected,
        "zeroPersuasionScenario": zero,
        "weeklyDifferences": differences,
        "eventImpactContributions": _contribution_differences(selected, zero),
    }


def replay_run_record(record: Mapping[str, object]) -> dict[str, object]:
    """Recompute a saved run and reject any record that does not reproduce."""
    if record.get("schemaVersion") != RUN_SCHEMA_VERSION:
        raise ValueError("unsupported scenario run record version")
    raw_baseline = record.get("baseline")
    raw_path = record.get("eventPath")
    raw_trace = record.get("eventTrace")
    raw_weekly = record.get("weekly")
    if not all(isinstance(value, Mapping) for value in (raw_baseline,)):
        raise ValueError("scenario run record is missing its baseline")
    if not isinstance(raw_path, list) or not isinstance(raw_trace, list) or not isinstance(raw_weekly, list):
        raise ValueError("scenario run record is missing replay inputs or output trace")
    stored_hash = record.get("recordHash")
    unhashed_record = {key: value for key, value in record.items() if key != "recordHash"}
    if not isinstance(stored_hash, str) or _hash_json(unhashed_record) != stored_hash:
        raise ValueError("scenario run record contents do not match recordHash")
    baseline_data = raw_baseline
    baseline = OpinionBaseline(
        shares=dict(baseline_data["shares"]),
        active_candidates=tuple(baseline_data["activeCandidates"]),
        inactive_candidates=tuple(baseline_data["inactiveCandidates"]),
        choice_universe_version=str(baseline_data["choiceUniverseVersion"]),
        metadata=dict(baseline_data["metadata"]),
    )
    events = tuple(_adapted_event_from_dict(item) for item in raw_path)
    raw_inputs = record.get("scenarioInputs")
    if not isinstance(raw_inputs, Mapping):
        raise ValueError("scenario run record is missing explicit scenario inputs")
    raw_impacts = raw_inputs.get("eventImpacts")
    raw_structural = raw_inputs.get("structuralRows")
    if not isinstance(raw_impacts, Mapping) or not isinstance(raw_structural, Mapping):
        raise ValueError("scenario run record has invalid scenario inputs")
    impacts: dict[str, Mapping[str, object]] = {
        str(key): dict(value) for key, value in raw_impacts.items() if isinstance(value, Mapping)
    }
    if len(impacts) != len(raw_impacts):
        raise ValueError("scenario run record has an invalid obsv impact input")
    structural_rows: dict[str, dict[str, Mapping[str, float]]] = {}
    for key, value in raw_structural.items():
        if not isinstance(value, Mapping) or any(not isinstance(row, Mapping) for row in value.values()):
            raise ValueError("scenario run record has an invalid structural row input")
        structural_rows[str(key)] = {str(candidate): dict(row) for candidate, row in value.items()}
    trace_by_id = {item["occurrenceId"]: item for item in raw_trace}
    if len(trace_by_id) != len(raw_trace):
        raise ValueError("scenario event trace contains duplicate occurrence IDs")
    for event in events:
        trace_item = trace_by_id.get(event.occurrence_id)
        if trace_item is None:
            raise ValueError(f"missing event trace for {event.occurrence_id!r}")
        response = trace_item.get("response", {})
        if event.occurrence_id not in impacts:
            raise ValueError(f"missing stored obsv impact lookup for {event.occurrence_id!r}")
        removed = sorted(set(event.active_before) - set(event.active_after))
        if removed:
            transitions = trace_item.get("structuralTransitions", [])
            if len(removed) != 1 or not transitions:
                raise ValueError(f"cannot replay structural transition for {event.occurrence_id!r}")
            if transitions[0].get("label") != "neutral_proportional_default":
                supplied = structural_rows.get(event.occurrence_id)
                if not isinstance(supplied, Mapping) or removed[0] not in supplied:
                    effective = transitions[0].get("effectiveMatrix", {})
                    if removed[0] not in effective:
                        raise ValueError(f"missing withdrawal row for {event.occurrence_id!r}")
                    structural_rows[event.occurrence_id] = {removed[0]: effective[removed[0]]}
    result = run_scenario(
        baseline, events,
        weeks=len(raw_weekly),
        event_impacts=impacts,
        structural_rows=structural_rows,
        attention_decay=float(record["attentionDecay"]),
        zero_persuasion=bool(record.get("zeroPersuasionComparison", False)),
        generator_provenance=record.get("generatorProvenance", {}),
        valid_other_fraction=record.get("validOtherFraction"),
        path_id=record.get("pathId"),
        impact_source_version=record.get("impactSourceVersion"),
        scenario_metadata=record.get("scenarioMetadata", {}),
        _replaying_saved_record=True,
        _legacy_v4_replay=(record.get("impactSourceVersion") == "obsv-impact-grid-exploratory-v2"
                           or any(isinstance(value, Mapping) and value.get("status") == "selected_obsv_mean"
                                  for value in impacts.values())
                           or any(isinstance(item.get("response"), Mapping)
                                  and "sourceOccurrenceCount" in item["response"]
                                  for item in raw_trace)),
    )
    if result["recordHash"] != stored_hash:
        raise ValueError("scenario run record failed deterministic replay hash validation")
    return result


def _adapted_event_from_dict(value: Mapping[str, object]) -> AdaptedEvent:
    try:
        return AdaptedEvent(
            path_id=str(value["pathId"]),
            week_index=int(value["weekIndex"]),
            order=int(value["order"]),
            origin=str(value["origin"]),
            occurrence_id=str(value["occurrenceId"]),
            generation_key=str(value["generationKey"]),
            event_type=str(value["eventType"]),
            actors=tuple(value["actors"]),
            targets=tuple(value["targets"]),
            subject_id=value.get("subjectId"),
            details=dict(value.get("details", {})),
            active_before=tuple(value["activeRosterBefore"]),
            active_after=tuple(value["activeRosterAfter"]),
            event_date=value.get("eventDate"),
            response_overlay=dict(value.get("responseOverlay", {})),
            impact_intensity=value.get("impactIntensity"),
            impact_intensity_basis=value.get("impactIntensityBasis"),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"invalid adapted event in run record: {exc}") from exc


def _contribution_differences(
    selected: Mapping[str, object], zero: Mapping[str, object],
) -> list[dict[str, object]]:
    zero_by_id = {event["occurrenceId"]: event for event in zero["eventTrace"]}
    deltas: list[dict[str, object]] = []
    for event in selected["eventTrace"]:
        baseline_event = zero_by_id[event["occurrenceId"]]
        selected_transition = event["response"]["transition"]
        baseline_transition = baseline_event["response"]["transition"]
        selected_delta = selected_transition.get("delta", {})
        baseline_delta = baseline_transition.get("delta", {})
        deltas.append({
            "occurrenceId": event["occurrenceId"],
            "deltaShareByChoice": {
                choice: float(selected_delta.get(choice, 0.0)) - float(baseline_delta.get(choice, 0.0))
                for choice in sorted(set(selected_delta) | set(baseline_delta))
            },
            "sourceType": ("analyst_assumed_aggregate_delta; not a measured effect"
                           if event["response"].get("status") == "assumed_aggregate_impact"
                           else "aggregate_obsv_contrast; prior-choice flows are not identified"),
        })
    return deltas


def _validate_overlay(
    overlay: Mapping[str, Mapping[str, object]],
) -> dict[str, dict[str, object]]:
    if not isinstance(overlay, Mapping):
        raise ValueError("response overlay must be a mapping")
    result: dict[str, dict[str, object]] = {}
    allowed = {"beneficiary", "affectedChoice", "direction", "intensity", "audience", "exposure", "presetKey"}
    for key, value in overlay.items():
        if key not in allowed:
            raise ValueError(f"unsupported response overlay field: {key!r}")
        if not isinstance(value, Mapping) or "value" not in value or value.get("basis") not in OVERLAY_BASES:
            raise ValueError(f"overlay field {key!r} requires value and evidence/assumption basis")
        result[key] = {"value": value["value"], "basis": value["basis"]}
    return result


def _validate_adapted_order(events: Sequence[AdaptedEvent]) -> None:
    previous_week = -1
    order = 0
    sampled = False
    for event in events:
        if event.week_index < previous_week:
            raise ValueError("adapted event path must be chronological")
        if event.week_index != previous_week:
            order = 0
            sampled = False
        if event.order != order:
            raise ValueError("adapted event order must be contiguous within each week")
        if event.origin == "campaign_dependent":
            sampled = True
        elif event.origin != "planned_sequence" or sampled:
            raise ValueError("planned events must precede campaign-dependent events")
        order += 1
        previous_week = event.week_index


def _active_candidates(state: CampaignState) -> tuple[str, ...]:
    return tuple(sorted(candidate for candidate in state.candidates
                        if state.status(candidate) == CandidateStatus.ACTIVE))


def _transition_dict(result: TransitionResult) -> dict[str, object]:
    return {
        "label": result.label,
        "effectiveMatrix": result.effective_matrix,
        "contributions": result.contributions,
        "netChange": result.net_change,
        "activeChoicesAfter": sorted(result.active_choices),
    }


def _valid_vote_view_for_states(
    weekly: Sequence[Mapping[str, object]],
    baseline: OpinionBaseline,
    valid_other_fraction: float | None,
) -> list[dict[str, float] | None] | None:
    if valid_other_fraction is None:
        return None
    from scripts.trajectories.opinion_baseline import valid_vote_view

    result: list[dict[str, float] | None] = []
    for week in weekly:
        shares = week["sharesAfter"]
        proxy = OpinionBaseline(
            shares=shares,
            active_candidates=tuple(week["activeCandidates"]),
            inactive_candidates=baseline.inactive_candidates,
            choice_universe_version=baseline.choice_universe_version,
            metadata=baseline.metadata,
        )
        result.append(valid_vote_view(proxy, valid_other_fraction=valid_other_fraction))
    return result


def _hash_json(value: object) -> str:
    serialized = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return sha256(serialized.encode("utf-8")).hexdigest()
