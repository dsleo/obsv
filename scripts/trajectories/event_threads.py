"""Typed thread state, deterministic replay, and sequence review."""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Sequence

from scripts.trajectories.ontology import (
    CampaignState, EVENT_FAMILIES, EventTemplate, InvalidEvent, LEGAL_EVENT_FLOW, _apply_event_facts,
)


@dataclass(frozen=True, slots=True)
class EventThread:
    """Persistent story/case identity; occurrences are separate transitions."""

    thread_id: str
    family: str
    stage: str
    participants: tuple[str, ...] = ()
    occurrence_count: int = 1
    last_occurrence_id: str | None = None
    last_occurrence_week: int | None = None

    def __post_init__(self) -> None:
        if not self.thread_id or not self.family or not self.stage:
            raise ValueError("thread_id, family, and stage must be non-empty")
        if self.occurrence_count < 1:
            raise ValueError("a thread must contain at least one occurrence")
        if self.last_occurrence_week is not None and (
            not isinstance(self.last_occurrence_week, int) or self.last_occurrence_week < 0
        ):
            raise ValueError("last_occurrence_week must be a non-negative integer")
        if self.family == "legal_process" and self.stage not in {"unclassified", "opened", "investigation", "charged", "decision", "appeal"}:
            raise ValueError(f"unknown legal-process stage: {self.stage}")


@dataclass(frozen=True, slots=True)
class ThreadedEvent:
    """A registered occurrence that either starts or advances one thread."""

    event: EventTemplate
    thread_id: str
    family: str
    stage_before: str | None
    stage_after: str
    participants: tuple[str, ...] = ()
    triggered_by: str | None = None
    prior_type: str | None = None
    available_from_week: int = 0

    def __post_init__(self) -> None:
        if not self.thread_id or not self.family or not self.stage_after:
            raise ValueError("thread_id, family, and resulting stage are required")
        if not self.event.occurrence_id:
            raise ValueError("threaded events require occurrence_id")
        if not self.event.generation_key:
            raise ValueError("threaded events require a generation_key")
        if self.event.subject_id != self.thread_id:
            raise ValueError("threaded event subject_id must match its thread_id")
        if EVENT_FAMILIES.get(str(self.event.event_type)) != self.family:
            raise ValueError("thread family must match the registered event family")
        if not isinstance(self.available_from_week, int) or self.available_from_week < 0:
            raise ValueError("available_from_week must be a non-negative integer")
        kind = str(self.event.event_type)
        transitions = LEGAL_EVENT_FLOW.get(kind)
        if transitions is not None:
            if (self.stage_before, self.stage_after) not in transitions:
                raise ValueError("legal event type does not match the requested thread transition")
            if not self.participants or not set(self.event.actors).issubset(self.participants):
                raise ValueError("typed legal events require participants including their subject actor")
        elif self.family == "legal_process":
            if not self.starts_thread or self.stage_after != "unclassified":
                raise ValueError("broad legal events may only start an unclassified thread")
        elif not self.starts_thread or self.stage_after != "reported":
            raise ValueError("no follow-up state machine is registered for this family")

    @property
    def starts_thread(self) -> bool:
        return self.stage_before is None


@dataclass(frozen=True, slots=True)
class ThreadedCampaignState:
    campaign: CampaignState
    threads: tuple[EventThread, ...] = ()

    def __post_init__(self) -> None:
        ids = [thread.thread_id for thread in self.threads]
        if len(ids) != len(set(ids)):
            raise ValueError("thread IDs must be unique")
        if any(
            thread.last_occurrence_id is not None
            and thread.last_occurrence_id not in self.campaign.occurrence_ids
            for thread in self.threads
        ):
            raise ValueError("each thread's last occurrence must be accepted in campaign state")

    def thread(self, thread_id: str) -> EventThread:
        for thread in self.threads:
            if thread.thread_id == thread_id:
                return thread
        raise KeyError(thread_id)


class SequenceIssueKind(StrEnum):
    DUPLICATE = "duplicate"
    CONTRADICTION = "contradiction"


@dataclass(frozen=True, slots=True)
class SequenceIssue:
    event_index: int
    kind: SequenceIssueKind
    message: str
    conflicts_with_index: int | None = None


@dataclass(frozen=True, slots=True)
class ThreadedSequenceReview:
    """Diagnostic preview; preview_state is never committed automatically."""

    preview_state: ThreadedCampaignState
    issues: tuple[SequenceIssue, ...]

    @property
    def ready_to_apply(self) -> bool:
        return not self.issues


class EventSequenceRejected(ValueError):
    def __init__(self, review: ThreadedSequenceReview):
        self.review = review
        summary = "; ".join(f"{issue.kind}: {issue.message}" for issue in review.issues)
        super().__init__(f"event sequence rejected: {summary}")


@dataclass(frozen=True, slots=True)
class AppliedThreadedSequence:
    state: ThreadedCampaignState
    review: ThreadedSequenceReview


def start_thread(
    event: EventTemplate,
    *,
    thread_id: str,
    family: str,
    stage: str,
    participants: tuple[str, ...] = (),
    prior_type: str | None = None,
    available_from_week: int = 0,
) -> ThreadedEvent:
    return ThreadedEvent(replace(event, subject_id=thread_id), thread_id, family, None, stage, participants, prior_type=prior_type, available_from_week=available_from_week)


def advance_thread(
    event: EventTemplate,
    thread: EventThread,
    *,
    stage: str,
    available_from_week: int,
    triggered_by: str | None = None,
) -> ThreadedEvent:
    if thread.last_occurrence_week is not None and available_from_week < thread.last_occurrence_week:
        raise ValueError("follow-up availability cannot precede the thread's last occurrence")
    return ThreadedEvent(
        replace(event, subject_id=thread.thread_id),
        thread.thread_id,
        thread.family,
        thread.stage,
        stage,
        thread.participants,
        triggered_by or thread.last_occurrence_id,
        available_from_week=available_from_week,
    )


def apply_threaded_event(
    state: ThreadedCampaignState, event: ThreadedEvent, *, week_index: int,
) -> ThreadedCampaignState:
    """Replay one scheduled occurrence atomically, without inventing probabilities.

    available_from_week is a caller-declared schedule, based on evidence or an
    explicit scenario assumption. It is not a fitted legal-process duration.
    """
    if not isinstance(week_index, int) or week_index < 0 or week_index < event.available_from_week:
        raise ValueError("event is not yet available at this week_index")
    threads = list(state.threads)
    if event.starts_thread:
        if any(thread.thread_id == event.thread_id for thread in threads):
            raise ValueError(f"thread already exists: {event.thread_id}")
        threads.append(EventThread(
            event.thread_id, event.family, event.stage_after, event.participants,
            last_occurrence_id=event.event.occurrence_id,
            last_occurrence_week=week_index,
        ))
    else:
        if not _is_eligible_followup(state, event):
            raise ValueError("follow-up is incompatible with its thread")
        previous_week = state.thread(event.thread_id).last_occurrence_week
        if previous_week is not None and week_index < previous_week:
            raise ValueError("thread replay cannot move backward in time")
        threads = [replace(t, stage=event.stage_after,
                           occurrence_count=t.occurrence_count + 1,
                           last_occurrence_id=event.event.occurrence_id,
                           last_occurrence_week=week_index)
                   if t.thread_id == event.thread_id else t for t in threads]
    campaign = _apply_event_facts(state.campaign, event.event, week_index=week_index)
    return ThreadedCampaignState(campaign, tuple(threads))


def review_threaded_sequence(
    state: ThreadedCampaignState,
    events: Sequence[ThreadedEvent],
    week_indices: Sequence[int],
) -> ThreadedSequenceReview:
    """Replay against temporary state; distinct process IDs remain distinct."""
    if any(a > b for a, b in zip(week_indices, week_indices[1:])):
        raise ValueError("sequence weeks must be chronological")
    if len(events) != len(week_indices):
        raise ValueError("each proposed event requires one week_index")
    issues: list[SequenceIssue] = []
    # Different process IDs are distinct. Source-record ambiguity belongs in
    # ingestion, not a probabilistic veto over already structured occurrences.
    current = state
    for index, (event, week) in enumerate(zip(events, week_indices)):
        try:
            current = apply_threaded_event(current, event, week_index=week)
        except InvalidEvent as exc:
            kind = SequenceIssueKind.DUPLICATE if "Duplicate" in str(exc) else SequenceIssueKind.CONTRADICTION
            issues.append(SequenceIssue(index, kind, str(exc)))
        except ValueError as exc:
            duplicate = "thread already exists" in str(exc)
            kind = SequenceIssueKind.DUPLICATE if duplicate else SequenceIssueKind.CONTRADICTION
            issues.append(SequenceIssue(index, kind, str(exc)))
    return ThreadedSequenceReview(current, tuple(issues))


def apply_threaded_sequence(
    state: ThreadedCampaignState,
    events: Sequence[ThreadedEvent],
    week_indices: Sequence[int],
) -> AppliedThreadedSequence:
    """Atomically apply a clean planned sequence and return its review receipt."""
    review = review_threaded_sequence(
        state, events, week_indices,
    )
    if not review.ready_to_apply:
        raise EventSequenceRejected(review)
    return AppliedThreadedSequence(review.preview_state, review)


def _is_eligible_followup(state: ThreadedCampaignState, event: ThreadedEvent) -> bool:
    if event.starts_thread:
        raise ValueError("followup_events must contain only follow-up events")
    try:
        thread = state.thread(event.thread_id)
    except KeyError:
        return False
    transitions = LEGAL_EVENT_FLOW.get(str(event.event.event_type), frozenset())
    return (
        event.family == thread.family
        and event.stage_before == thread.stage
        and (thread.stage, event.stage_after) in transitions
        and event.participants == thread.participants
        and (event.triggered_by is None or event.triggered_by == thread.last_occurrence_id)
    )


