"""Small, explicit campaign-state ontology for the trajectory prototype.

The ontology owns discrete campaign facts only. Opinion shares and event probabilities
live in separate modules. Event templates use STRIPS-like preconditions and effects.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from hashlib import sha256
import json
import math
from typing import Iterable, Mapping, Sequence


class CandidateStatus(StrEnum):
    ACTIVE = "active"
    STANDBY = "standby"
    WITHDRAWN = "withdrawn"


class EventType(StrEnum):
    DEBATE = "debate"
    WITHDRAWAL = "withdrawal"
    WITHDRAWAL_WITH_ENDORSEMENT = "withdrawal_with_endorsement"
    ENDORSEMENT = "endorsement"
    INQUIRY_OPENED = "inquiry_opened"
    DISQUALIFICATION_PERMITTED = "disqualification_permitted"
    DISQUALIFICATION = "disqualification"
    CANDIDACY = "candidacy"
    NON_CANDIDACY = "non_candidacy"
    PRIMARY_CANDIDACY = "primary_candidacy"
    PRIMARY_RESULT = "primary_result"
    AGREEMENT_RATIFIED = "agreement_ratified"
    CAMPAIGN_VISIT = "campaign_visit"
    CAMPAIGN_INTERVIEW = "campaign_interview"
    PROPOSAL = "proposal"
    STATEMENT = "statement"
    JUDICIAL = "judicial"
    JUDICIAL_MATTER_OPENED = "judicial_matter_opened"
    INVESTIGATION_OPENED = "investigation_opened"
    CHARGE_ISSUED = "charge_issued"
    DECISION_ISSUED = "decision_issued"
    APPEAL_FILED = "appeal_filed"
    CONTEXT = "context"
    CONTEXT_ECONOMY = "context:economy"
    CONTEXT_INSTITUTIONAL = "context:institutional"
    CONTEXT_JUSTICE = "context:justice"
    CONTEXT_SECURITY = "context:security"
    CONTEXT_SOCIAL = "context:social"


class InvalidEvent(ValueError):
    """Raised when an event is impossible or would violate campaign invariants."""


def generation_key_for_slot(*, path_id: str, week_index: int, slot: str | int) -> str:
    """Name one path/week/slot so retrying it cannot create a second event."""
    path_id = path_id.strip()
    if not path_id:
        raise ValueError("path_id must be non-empty")
    if not isinstance(week_index, int) or week_index < 0:
        raise ValueError("week_index must be a non-negative integer")
    if isinstance(slot, str):
        slot = slot.strip()
        if not slot:
            raise ValueError("slot must be non-empty")
    elif not isinstance(slot, int):
        raise TypeError("slot must be a string or integer")
    return "generated:" + json.dumps((path_id, week_index, slot), ensure_ascii=True, separators=(",", ":"))


def generated_occurrence_id(generation_key: str) -> str:
    """Derive a stable, compact event ID from its generation key."""
    if not generation_key or not generation_key.strip():
        raise ValueError("generation_key must be non-empty")
    digest = sha256(generation_key.encode("utf-8")).hexdigest()
    return f"occurrence:{digest}"


def _status_fact(candidate: str, status: CandidateStatus | str) -> str:
    return f"status:{candidate}:{CandidateStatus(status).value}"


@dataclass(frozen=True, slots=True)
class CampaignState:
    """Immutable finite set of campaign facts with one status per candidate.

    ``status:``, ``inquiry_open:``, and ``endorsed:`` are reserved fact prefixes
    and are validated here. Other fact names are intentionally accepted so the
    ontology can grow without making this core state type enumerate every fact.
    """

    facts: frozenset[str]
    occurrence_ids: frozenset[str] = frozenset()
    generation_keys: frozenset[str] = frozenset()
    same_event_keys: frozenset[str] = frozenset()
    same_event_fingerprints: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if any(not occurrence_id for occurrence_id in self.occurrence_ids):
            raise ValueError("Occurrence IDs must be non-empty")
        if any(not key for key in self.generation_keys):
            raise ValueError("Generation keys must be non-empty")
        if any(not key for key in self.same_event_keys | self.same_event_fingerprints):
            raise ValueError("Event comparison identities must be non-empty")
        candidates: set[str] = set()
        statuses: dict[str, int] = {}
        for fact in self.facts:
            if fact.startswith("status:"):
                parts = fact.split(":")
                if len(parts) != 3 or not parts[1]:
                    raise ValueError(f"Malformed reserved status fact: {fact}")
                candidate, status = parts[1], parts[2]
                try:
                    CandidateStatus(status)
                except ValueError as exc:
                    raise ValueError(f"Unknown candidate status: {status}") from exc
                candidates.add(candidate)
                statuses[candidate] = statuses.get(candidate, 0) + 1
            elif fact.startswith("inquiry_open:"):
                candidate = fact.removeprefix("inquiry_open:")
                if not candidate or ":" in candidate:
                    raise ValueError(f"Malformed reserved inquiry fact: {fact}")
            elif fact.startswith("endorsed:"):
                parts = fact.split(":")
                if len(parts) != 3 or not parts[1] or not parts[2]:
                    raise ValueError(f"Malformed reserved endorsement fact: {fact}")
        if not candidates:
            raise ValueError("CampaignState requires at least one candidate status")
        if any(count != 1 for count in statuses.values()):
            raise ValueError("Each candidate must have exactly one status")
        for fact in self.facts:
            if fact.startswith("inquiry_open:"):
                candidate = fact.removeprefix("inquiry_open:")
                if candidate not in candidates:
                    raise ValueError(f"Inquiry references unknown candidate: {candidate}")
            if fact.startswith("endorsed:"):
                parts = fact.split(":")
                if len(parts) != 3 or parts[1] not in candidates or parts[2] not in candidates:
                    raise ValueError(f"Malformed endorsement fact: {fact}")
                if parts[1] == parts[2]:
                    raise ValueError("A candidate cannot endorse themselves")

    @classmethod
    def initial(
        cls,
        candidates: dict[str, CandidateStatus | str],
        facts: Iterable[str] = (),
    ) -> CampaignState:
        if not candidates:
            raise ValueError("At least one candidate is required")
        if any(not candidate or ":" in candidate for candidate in candidates):
            raise ValueError("Candidate ids must be non-empty and cannot contain ':'")
        status_facts = {_status_fact(candidate, status) for candidate, status in candidates.items()}
        return cls(frozenset(status_facts | set(facts)))

    def status(self, candidate: str) -> CandidateStatus:
        for status in CandidateStatus:
            if _status_fact(candidate, status) in self.facts:
                return status
        raise KeyError(f"Unknown candidate: {candidate}")

    @property
    def candidates(self) -> frozenset[str]:
        return frozenset(
            fact.split(":")[1]
            for fact in self.facts
            if fact.startswith("status:")
        )


@dataclass(frozen=True, slots=True)
class EventTemplate:
    """One structured occurrence with typed participants and rule effects."""

    event_type: EventType | str
    actors: tuple[str, ...] = ()
    targets: tuple[str, ...] = ()
    requires: frozenset[str] = frozenset()
    forbids: frozenset[str] = frozenset()
    adds: frozenset[str] = frozenset()
    deletes: frozenset[str] = frozenset()
    occurrence_id: str | None = None
    generation_key: str | None = None
    scenario_basis: str | None = None
    subject_id: str | None = None
    week_index: int | None = None
    details: tuple[tuple[str, str | int | float | bool], ...] = ()

    def __post_init__(self) -> None:
        if not self.event_type:
            raise ValueError("Event type cannot be empty")
        if any(not actor for actor in self.actors) or len(self.actors) != len(set(self.actors)):
            raise ValueError("Event actors must be non-empty and unique")
        if any(not target for target in self.targets) or len(self.targets) != len(set(self.targets)):
            raise ValueError("Event targets must be non-empty and unique")
        if self.occurrence_id == "":
            raise ValueError("Event occurrence ID cannot be empty")
        if self.generation_key == "":
            raise ValueError("generation_key cannot be empty")
        if self.subject_id == "":
            raise ValueError("Event subject_id cannot be empty")
        if self.week_index is not None and (
            not isinstance(self.week_index, int) or self.week_index < 0
        ):
            raise ValueError("week_index must be a non-negative integer")
        if self.adds & self.deletes:
            raise ValueError("An event cannot add and delete the same fact")
        schema = EVENT_SCHEMAS.get(str(self.event_type))
        if schema is None:
            raise ValueError(f"Unregistered event type: {self.event_type}")
        _validate_participant_counts(schema, self.event_type, self.actors, self.targets)
        normalized_details = _normalize_details(self.details, schema)
        detail_map = dict(normalized_details)
        missing = _required_details(str(self.event_type), schema, detail_map) - detail_map.keys()
        if missing:
            raise ValueError(f"{self.event_type} requires structured details: {', '.join(sorted(missing))}")
        if schema.requires_week and self.week_index is None:
            raise ValueError(f"{self.event_type} requires week_index for duplicate checks")
        subject_id = _derive_subject_id(str(self.event_type), schema, detail_map, self.subject_id)
        object.__setattr__(self, "details", normalized_details)
        object.__setattr__(self, "subject_id", subject_id)


def apply_event(
    state: CampaignState, event: EventTemplate, *, week_index: int | None = None,
) -> CampaignState:
    """Apply an unthreaded event; process transitions require the thread API."""
    if str(event.event_type) in PROCESS_EVENT_TYPES:
        raise InvalidEvent("process transition requires an existing or new process through apply_threaded_event")
    return _apply_event_facts(state, event, week_index=week_index)


def _apply_event_facts(
    state: CampaignState, event: EventTemplate, *, week_index: int | None = None,
) -> CampaignState:
    """Internal fact reducer; threaded callers validate the process first."""
    if week_index is not None and (not isinstance(week_index, int) or week_index < 0):
        raise ValueError("week_index must be a non-negative integer")
    if event.week_index is not None and week_index is not None and event.week_index != week_index:
        raise InvalidEvent("event week_index conflicts with the scheduled week")
    event_week = event.week_index if week_index is None else week_index
    if str(event.event_type) in {"primary_candidacy", "non_candidacy", "agreement_ratified", "primary_result"}:
        unknown = set(event.actors + event.targets) - state.candidates
        nominee = dict(event.details).get("nominee_id") if str(event.event_type) == "primary_result" else None
        if nominee:
            unknown |= {nominee} - state.candidates
        if unknown:
            raise InvalidEvent(f"{event.event_type} references unknown campaign participants: {sorted(unknown)}")
    if event.occurrence_id is not None and event.occurrence_id in state.occurrence_ids:
        raise InvalidEvent(f"Duplicate occurrence ID: {event.occurrence_id}")
    if event.generation_key is not None and event.generation_key in state.generation_keys:
        raise InvalidEvent(f"Duplicate generation key: {event.generation_key}")
    match_key, fingerprint = _same_event_identity(event, event_week)
    if match_key is not None and match_key in state.same_event_keys:
        if fingerprint in state.same_event_fingerprints:
            raise InvalidEvent(f"Duplicate event: {event.event_type} ({event.subject_id})")
        raise InvalidEvent(f"Conflicting structured event for the same fixture: {event.subject_id}")
    missing = event.requires - state.facts
    present_forbidden = event.forbids & state.facts
    if missing:
        raise InvalidEvent(f"{event.event_type} preconditions not met: {sorted(missing)}")
    if present_forbidden:
        raise InvalidEvent(f"{event.event_type} conflicts with current state: {sorted(present_forbidden)}")
    detail_map = dict(event.details)
    nominee = detail_map.get("nominee_id") if str(event.event_type) == "primary_result" else None
    if nominee:
        if nominee not in event.actors:
            raise InvalidEvent("primary_result nominee_id must name one of the event actors")
        if state.status(str(nominee)) == CandidateStatus.WITHDRAWN:
            raise InvalidEvent("a withdrawn participant cannot become the nominee")
    next_facts = (state.facts - event.deletes) | event.adds
    try:
        occurrence_ids = state.occurrence_ids
        if event.occurrence_id is not None:
            occurrence_ids |= {event.occurrence_id}
        generation_keys = state.generation_keys
        if event.generation_key is not None:
            generation_keys |= {event.generation_key}
        same_event_keys = state.same_event_keys
        same_event_fingerprints = state.same_event_fingerprints
        if match_key is not None:
            same_event_keys |= {match_key}
            same_event_fingerprints |= {fingerprint}
        result = CampaignState(
            frozenset(next_facts), frozenset(occurrence_ids), frozenset(generation_keys),
            frozenset(same_event_keys), frozenset(same_event_fingerprints),
        )
        if result.candidates != state.candidates:
            raise ValueError("Events must preserve the declared candidate roster; change statuses instead")
        return result
    except ValueError as exc:
        raise InvalidEvent(f"{event.event_type} violates campaign invariants: {exc}") from exc


def debate(
    candidates: str | Sequence[str],
    *,
    debate_id: str,
    week_index: int,
    topic_id: str | None = None,
    venue_id: str | None = None,
    format: str | None = None,
) -> EventTemplate:
    """Record a debate involving one or more active candidates."""
    actors = (candidates,) if isinstance(candidates, str) else tuple(candidates)
    if not actors or len(actors) != len(set(actors)):
        raise ValueError("A debate requires one or more unique candidate actors")
    details = {"debate_id": debate_id}
    details.update({key: value for key, value in {
        "topic_id": topic_id, "venue_id": venue_id, "format": format,
    }.items() if value is not None})
    return EventTemplate(
        event_type=EventType.DEBATE,
        actors=actors,
        requires=frozenset(_status_fact(candidate, CandidateStatus.ACTIVE) for candidate in actors),
        week_index=week_index,
        details=tuple(details.items()),
    )


def activate_candidate(candidate: str) -> EventTemplate:
    """Candidacy means entering this modeled contest from standby, not ballot certification."""
    return EventTemplate(
        event_type=EventType.CANDIDACY, actors=(candidate,),
        requires=frozenset({_status_fact(candidate, CandidateStatus.STANDBY)}),
        adds=frozenset({_status_fact(candidate, CandidateStatus.ACTIVE)}),
        deletes=frozenset({_status_fact(candidate, CandidateStatus.STANDBY)}),
    )


def withdraw(candidate: str) -> EventTemplate:
    return EventTemplate(
        event_type=EventType.WITHDRAWAL,
        actors=(candidate,),
        requires=frozenset({_status_fact(candidate, CandidateStatus.ACTIVE)}),
        adds=frozenset({_status_fact(candidate, CandidateStatus.WITHDRAWN)}),
        deletes=frozenset({
            _status_fact(candidate, CandidateStatus.ACTIVE),
            f"disqualification_permitted:{candidate}",
        }),
    )


def withdraw_with_endorsement(candidate: str, endorsee: str) -> EventTemplate:
    """Atomically withdraw an active candidate and record their endorsement."""
    if candidate == endorsee:
        raise ValueError("A candidate cannot endorse themselves")
    return EventTemplate(
        event_type=EventType.WITHDRAWAL_WITH_ENDORSEMENT,
        actors=(candidate,),
        targets=(endorsee,),
        requires=frozenset({
            _status_fact(candidate, CandidateStatus.ACTIVE),
            _status_fact(endorsee, CandidateStatus.ACTIVE),
        }),
        forbids=frozenset({f"endorsed:{candidate}:{endorsee}"}),
        adds=frozenset({
            _status_fact(candidate, CandidateStatus.WITHDRAWN),
            f"endorsed:{candidate}:{endorsee}",
        }),
        deletes=frozenset({
            _status_fact(candidate, CandidateStatus.ACTIVE),
            f"disqualification_permitted:{candidate}",
        }),
    )


def endorse(candidate: str, endorsee: str) -> EventTemplate:
    """A known politician endorses an active target, even after withdrawing.

    The resulting-state invariant checks that the endorser is on the roster.
    """
    if candidate == endorsee:
        raise ValueError("A candidate cannot endorse themselves")
    return EventTemplate(
        event_type=EventType.ENDORSEMENT,
        actors=(candidate,),
        targets=(endorsee,),
        requires=frozenset({
            _status_fact(endorsee, CandidateStatus.ACTIVE),
        }),
        forbids=frozenset({f"endorsed:{candidate}:{endorsee}"}),
        adds=frozenset({f"endorsed:{candidate}:{endorsee}"}),
    )


def open_inquiry(candidate: str) -> EventTemplate:
    """Legacy 'has an open inquiry' flag; use threads for separate cases.

    Known-candidate validation happens on the resulting inquiry fact. Holding
    office or running actively is not a prerequisite for an inquiry.
    """
    return EventTemplate(
        event_type=EventType.INQUIRY_OPENED,
        actors=(candidate,),
        forbids=frozenset({f"inquiry_open:{candidate}"}),
        adds=frozenset({f"inquiry_open:{candidate}"}),
    )


def permit_disqualification(candidate: str) -> EventTemplate:
    """Record an externally validated legal trigger for disqualification.

    Classification of the authoritative source is upstream. An open inquiry
    alone does not assert that disqualification is legally permitted.
    """
    return EventTemplate(
        event_type=EventType.DISQUALIFICATION_PERMITTED,
        actors=(candidate,),
        requires=frozenset({_status_fact(candidate, CandidateStatus.ACTIVE)}),
        forbids=frozenset({f"disqualification_permitted:{candidate}"}),
        adds=frozenset({f"disqualification_permitted:{candidate}"}),
    )


def disqualify(
    candidate: str, substitute: str | None = None, *, scenario_basis: str | None = None,
) -> EventTemplate:
    """Remove a candidate; substitution is an explicit, sourced scenario input.

    This helper does not establish election law or infer replacement rights.
    """
    if substitute is not None and (not scenario_basis or not scenario_basis.strip()):
        raise ValueError("Substitution requires a documented scenario_basis")
    requires = {
        _status_fact(candidate, CandidateStatus.ACTIVE),
        f"disqualification_permitted:{candidate}",
    }
    adds = {_status_fact(candidate, CandidateStatus.WITHDRAWN), f"disqualified:{candidate}"}
    deletes = {
        _status_fact(candidate, CandidateStatus.ACTIVE),
        f"disqualification_permitted:{candidate}",
    }
    if substitute is not None:
        requires.add(_status_fact(substitute, CandidateStatus.STANDBY))
        adds.add(_status_fact(substitute, CandidateStatus.ACTIVE))
        deletes.add(_status_fact(substitute, CandidateStatus.STANDBY))
    return EventTemplate(
        event_type=EventType.DISQUALIFICATION,
        actors=(candidate,),
        targets=(substitute,) if substitute is not None else (),
        requires=frozenset(requires),
        forbids=frozenset({f"disqualified:{candidate}"}),
        adds=frozenset(adds),
        deletes=frozenset(deletes),
        scenario_basis=scenario_basis,
    )


# Raw feed labels are mapped to a canonical family and registered rule type.
# Broad labels intentionally use a no-state-change rule: source category alone
# is not enough evidence to infer a specific legal or ballot transition.
# One transition registry, shared by schema guards and the process reducer.
LEGAL_EVENT_FLOW: dict[str, frozenset[tuple[str | None, str]]] = {
    "judicial_matter_opened": frozenset({(None, "opened")}),
    "investigation_opened": frozenset({("opened", "investigation")}),
    "charge_issued": frozenset({("investigation", "charged")}),
    "decision_issued": frozenset({("opened", "decision"), ("investigation", "decision"), ("charged", "decision")}),
    "appeal_filed": frozenset({("decision", "appeal")}),
}
PROCESS_EVENT_TYPES = frozenset(LEGAL_EVENT_FLOW)

EVENT_FAMILIES: dict[str, str] = {
    "candidacy": "ballot",
    "non_candidacy": "ballot",
    "primary_candidacy": "ballot",
    "primary_result": "ballot",
    "withdrawal": "ballot",
    "disqualification": "ballot",
    "endorsement": "support",
    "agreement_ratified": "support",
    "withdrawal_with_endorsement": "support",
    "debate": "campaign_activity",
    "campaign_visit": "campaign_activity",
    "campaign_interview": "campaign_activity",
    "proposal": "campaign_activity",
    "statement": "campaign_activity",
    "judicial": "legal_process",
    "judicial_matter_opened": "legal_process",
    "investigation_opened": "legal_process",
    "charge_issued": "legal_process",
    "decision_issued": "legal_process",
    "appeal_filed": "legal_process",
    "inquiry_opened": "legal_process",
    "disqualification_permitted": "legal_process",
    "context:economy": "public_context",
    "context:institutional": "public_context",
    "context:justice": "public_context",
    "context:security": "public_context",
    "context:social": "public_context",
    "context": "public_context",
}

# These roster-changing events use the separate structural transfer route;
# they do not have ordinary persuasive impact cells in the runtime.
STRUCTURAL_EVENT_TYPES = frozenset({"withdrawal", "withdrawal_with_endorsement", "disqualification"})

# Exogenous/scheduled sequences vs. sequentially sampled campaign-dependent events.
PLANNED_SEQUENCE_FAMILIES = frozenset({"legal_process", "public_context"})
CAMPAIGN_DEPENDENT_FAMILIES = frozenset({"ballot", "support", "campaign_activity"})


@dataclass(frozen=True, slots=True)
class EventTypeSchema:
    """Typed contract for participants and structured event details."""

    family: str
    min_actors: int = 0
    max_actors: int | None = None
    min_targets: int = 0
    max_targets: int | None = None
    required_details: frozenset[str] = frozenset()
    detail_types: tuple[tuple[str, tuple[type, ...]], ...] = ()
    detail_choices: tuple[tuple[str, frozenset[str]], ...] = ()
    requires_week: bool = False
    subject_details: tuple[str, ...] = ()


EVENT_SCHEMAS: dict[str, EventTypeSchema] = {
    kind: EventTypeSchema(family)
    for kind, family in EVENT_FAMILIES.items()
}
for _kind in ("withdrawal", "inquiry_opened", "disqualification_permitted", "candidacy", "non_candidacy", "primary_candidacy", "statement"):
    EVENT_SCHEMAS[_kind] = EventTypeSchema(
        EVENT_FAMILIES[_kind], min_actors=1, max_actors=1, max_targets=0,
    )
EVENT_SCHEMAS["debate"] = EventTypeSchema("campaign_activity", min_actors=1, max_targets=0)
EVENT_SCHEMAS["primary_result"] = EventTypeSchema("ballot", min_actors=1, max_targets=0)
EVENT_SCHEMAS["campaign_visit"] = EventTypeSchema("campaign_activity", min_actors=1)
EVENT_SCHEMAS["campaign_interview"] = EventTypeSchema("campaign_activity", min_actors=1)
EVENT_SCHEMAS["proposal"] = EventTypeSchema("campaign_activity", min_actors=1)
EVENT_SCHEMAS["disqualification"] = EventTypeSchema(
    "ballot", min_actors=1, max_actors=1, max_targets=1,
)
for _kind in ("judicial_matter_opened", "investigation_opened", "charge_issued", "decision_issued", "appeal_filed"):
    EVENT_SCHEMAS[_kind] = EventTypeSchema(EVENT_FAMILIES[_kind], min_actors=1, max_targets=0)
for _kind in ("endorsement", "withdrawal_with_endorsement", "agreement_ratified"):
    EVENT_SCHEMAS[_kind] = EventTypeSchema(EVENT_FAMILIES[_kind], min_actors=1, max_actors=1, min_targets=1, max_targets=1)


_TEXT = (str,)
_NUMBER = (int, float)


def _register_details(
    kinds: Sequence[str],
    *,
    required: Sequence[str],
    types: Mapping[str, tuple[type, ...]],
    choices: Mapping[str, frozenset[str]] | None = None,
    requires_week: bool = False,
    subject_details: Sequence[str] = (),
) -> None:
    for kind in kinds:
        prior = EVENT_SCHEMAS[kind]
        EVENT_SCHEMAS[kind] = EventTypeSchema(
            family=prior.family,
            min_actors=prior.min_actors,
            max_actors=prior.max_actors,
            min_targets=prior.min_targets,
            max_targets=prior.max_targets,
            required_details=frozenset(required),
            detail_types=tuple(sorted(types.items())),
            detail_choices=tuple(sorted((choices or {}).items())),
            requires_week=requires_week,
            subject_details=tuple(subject_details),
        )


_register_details(
    ("debate",), required=("debate_id",),
    types={"debate_id": _TEXT, "topic_id": _TEXT, "venue_id": _TEXT, "format": _TEXT},
    requires_week=True, subject_details=("debate_id",),
)
_register_details(
    ("campaign_visit",), required=("visit_id", "location_id"),
    types={"visit_id": _TEXT, "location_id": _TEXT, "purpose": _TEXT},
    requires_week=True, subject_details=("visit_id",),
)
_register_details(
    ("campaign_interview",), required=("interview_id", "program_id"),
    types={"interview_id": _TEXT, "program_id": _TEXT, "medium": _TEXT},
    choices={"medium": frozenset({"television", "radio", "online"})},
    requires_week=True, subject_details=("interview_id",),
)
_register_details(
    ("proposal",),
    required=("policy_area_id",),
    types={
        "policy_area_id": _TEXT, "instrument_id": _TEXT, "measure_id": _TEXT,
        "scope_id": _TEXT, "effective_period": _TEXT, "value": _NUMBER, "unit": _TEXT,
        "proposal_id": _TEXT, "summary": _TEXT, "announcer_id": _TEXT,
    },
    requires_week=True,
    subject_details=("policy_area_id", "instrument_id", "measure_id", "scope_id", "effective_period"),
)
_register_details(
    ("statement",), required=("claim_id", "statement_kind"),
    types={
        "claim_id": _TEXT, "statement_kind": _TEXT, "position": _TEXT,
        "policy_area_id": _TEXT, "gaffe_kind": _TEXT,
    },
    choices={
        "statement_kind": frozenset({"claim", "policy_position", "promise", "gaffe", "apology", "denial", "other"}),
        "gaffe_kind": frozenset({"factual_error", "contradiction", "offensive_remark", "procedural_mistake", "other"}),
    },
    subject_details=("claim_id",),
)
_register_details(
    ("candidacy", "withdrawal", "disqualification"), required=(),
    types={"contest_id": _TEXT, "party_id": _TEXT, "legal_matter_id": _TEXT},
    subject_details=("contest_id",),
)
_register_details(
    ("endorsement", "withdrawal_with_endorsement"), required=(),
    types={"contest_id": _TEXT, "endorsement_kind": _TEXT},
    subject_details=("contest_id",),
)
_register_details(
    ("non_candidacy", "primary_candidacy"), required=("contest_id",),
    types={"contest_id": _TEXT, "party_id": _TEXT}, subject_details=("contest_id",),
)
_register_details(
    ("agreement_ratified",), required=("agreement_id",),
    types={"agreement_id": _TEXT, "contest_id": _TEXT, "ratifier_id": _TEXT},
    subject_details=("agreement_id",),
)
_register_details(
    ("judicial", "judicial_matter_opened", "investigation_opened", "charge_issued", "decision_issued", "appeal_filed",
     "inquiry_opened", "disqualification_permitted"),
    required=(),
    types={
        "matter_id": _TEXT, "jurisdiction_id": _TEXT, "institution_id": _TEXT,
        "legal_basis_id": _TEXT, "outcome_id": _TEXT, "filing_id": _TEXT,
    },
    subject_details=("matter_id",),
)
_register_details(
    ("primary_result",), required=("contest_id", "outcome_id"),
    types={"contest_id": _TEXT, "outcome_id": _TEXT, "round_id": _TEXT, "nominee_id": _TEXT},
    requires_week=True, subject_details=("contest_id",),
)
_register_details(
    ("context", "context:economy", "context:institutional", "context:justice", "context:security", "context:social"),
    required=(),
    types={
        "indicator_id": _TEXT, "value": (str, int, float), "unit": _TEXT,
        "geography_id": _TEXT, "reference_period": _TEXT, "context_id": _TEXT, "summary": _TEXT,
    },
    requires_week=True, subject_details=("indicator_id", "geography_id", "reference_period"),
)


def _validate_participant_counts(
    schema: EventTypeSchema,
    event_type: EventType | str,
    actors: Sequence[str],
    targets: Sequence[str],
) -> None:
    if not schema.min_actors <= len(actors) or (schema.max_actors is not None and len(actors) > schema.max_actors):
        upper = "any number of" if schema.max_actors is None else str(schema.max_actors)
        raise ValueError(f"{event_type} requires between {schema.min_actors} and {upper} actors")
    if not schema.min_targets <= len(targets) or (schema.max_targets is not None and len(targets) > schema.max_targets):
        upper = "any number of" if schema.max_targets is None else str(schema.max_targets)
        raise ValueError(f"{event_type} requires between {schema.min_targets} and {upper} targets")


def _normalize_details(
    details: Mapping[str, object] | Sequence[tuple[str, object]], schema: EventTypeSchema,
) -> tuple[tuple[str, str | int | float | bool], ...]:
    entries = list(details.items() if isinstance(details, Mapping) else details)
    normalized: dict[str, str | int | float | bool] = {}
    type_map = dict(schema.detail_types)
    for name, value in entries:
        if not isinstance(name, str) or not name:
            raise ValueError("Event detail names must be non-empty strings")
        if name not in type_map:
            raise ValueError(f"Unknown detail {name!r} for event type")
        if isinstance(value, bool):
            valid = bool in type_map[name]
        else:
            valid = isinstance(value, type_map[name])
        if not valid:
            expected = ", ".join(t.__name__ for t in type_map[name])
            raise ValueError(f"Event detail {name!r} must have type {expected}")
        if isinstance(value, str):
            value = " ".join(value.strip().casefold().split())
            if not value:
                raise ValueError(f"Event detail {name!r} cannot be empty")
        choices = dict(schema.detail_choices).get(name)
        if choices is not None and value not in choices:
            raise ValueError(f"Event detail {name!r} must be one of: {', '.join(sorted(choices))}")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"Event detail {name!r} must be finite")
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        normalized[name] = value
    if len(normalized) != len(entries):
        raise ValueError("Event detail names must be unique")
    return tuple(sorted(normalized.items()))


def _required_details(kind: str, schema: EventTypeSchema, details: Mapping[str, object]) -> frozenset[str]:
    required = schema.required_details
    if kind.startswith("context"):
        required |= ({"indicator_id", "value", "unit", "geography_id", "reference_period"}
                     if "indicator_id" in details else {"context_id", "summary"})
    if kind == "statement" and details.get("statement_kind") == "gaffe":
        required |= {"gaffe_kind"}
    return required


def _canonical_id(prefix: str, values: Sequence[str]) -> str:
    normalized = tuple(" ".join(value.strip().casefold().split()) for value in values)
    if any(not value for value in normalized):
        raise ValueError("Canonical identity fields must be non-empty")
    digest = sha256(json.dumps(normalized, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()
    return f"{prefix}:{digest}"


def policy_proposal_subject_id(
    *, policy_area_id: str, instrument_id: str, measure_id: str, scope_id: str, effective_period: str,
) -> str:
    """Stable identity for the policy slot; proposed value is a versioned detail."""
    return _canonical_id("policy", (policy_area_id, instrument_id, measure_id, scope_id, effective_period))


def _derive_subject_id(
    kind: str,
    schema: EventTypeSchema,
    details: Mapping[str, object],
    supplied: str | None,
) -> str | None:
    explicit = details.get("proposal_id") if kind == "proposal" else (
        details.get("context_id") if kind.startswith("context") else None
    )
    if explicit is not None:
        if supplied is not None and supplied != explicit:
            raise ValueError("subject_id must match the explicit subject detail")
        return str(explicit)
    if not schema.subject_details:
        return supplied
    if not set(schema.subject_details).issubset(details):
        return supplied
    if kind == "proposal":
        derived = policy_proposal_subject_id(
            policy_area_id=str(details["policy_area_id"]),
            instrument_id=str(details["instrument_id"]),
            measure_id=str(details["measure_id"]),
            scope_id=str(details["scope_id"]),
            effective_period=str(details["effective_period"]),
        )
    elif len(schema.subject_details) == 1:
        value = str(details[schema.subject_details[0]])
        derived = " ".join(value.strip().casefold().split())
    else:
        derived = _canonical_id(
            kind.replace(":", "_"), tuple(str(details[name]) for name in schema.subject_details),
        )
    if supplied is not None and supplied != derived:
        raise ValueError(f"{kind} subject_id must match its canonical identity fields")
    return derived


def _same_event_identity(event: EventTemplate, week_index: int | None) -> tuple[str | None, str | None]:
    # Only IDs that name a single fixture have automatic semantic uniqueness.
    # Subjects of proposals, statements and context can have multiple occurrences.
    if str(event.event_type) not in {"debate", "campaign_visit", "campaign_interview", "primary_result"} or event.subject_id is None:
        return None, None
    slot = {
        "type": str(event.event_type), "subject_id": event.subject_id,
    }
    if str(event.event_type) == "primary_result":
        slot["round_id"] = dict(event.details).get("round_id")
    slot_json = json.dumps(slot, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    fingerprint = json.dumps({
        "slot": slot, "actors": sorted(event.actors), "targets": sorted(event.targets),
        "details": event.details,
        "rule": {
            "requires": sorted(event.requires), "forbids": sorted(event.forbids),
            "adds": sorted(event.adds), "deletes": sorted(event.deletes),
        },
    }, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return slot_json, fingerprint


def same_event_identity(event: EventTemplate, week_index: int | None = None) -> tuple[str | None, str | None]:
    """Return an event-specific fixture key; repeatable subjects have no key."""
    return _same_event_identity(event, event.week_index if week_index is None else week_index)


def build_event(
    event_type: EventType | str,
    *,
    actors: Sequence[str] = (),
    targets: Sequence[str] = (),
    occurrence_id: str | None = None,
    generation_key: str | None = None,
    scenario_basis: str | None = None,
    subject_id: str | None = None,
    week_index: int | None = None,
    details: Mapping[str, object] | None = None,
) -> EventTemplate:
    """Build a registered event with a validated, type-specific payload.

    Reuse ``generation_key`` when retrying the same path/week/slot. The key is
    independent of event type and prose. ``subject_id`` identifies the
    structured subject. Repeatable subjects may have multiple occurrences;
    occurrence IDs and retry keys distinguish them. The registry fails closed for
    unknown types and unsupported detail fields.
    """
    if isinstance(actors, str) or isinstance(targets, str):
        raise TypeError("actors and targets must be sequences of IDs, not a single string")
    actors = tuple(actors)
    targets = tuple(targets)
    if any(not value for value in actors + targets):
        raise ValueError("Participant IDs must be non-empty")
    if len(actors) != len(set(actors)) or len(targets) != len(set(targets)):
        raise ValueError("Participant IDs must be unique within each role")
    kind = str(event_type)
    schema = EVENT_SCHEMAS.get(kind)
    if schema is None:
        raise ValueError(f"Unregistered event type: {kind}")
    _validate_participant_counts(schema, kind, actors, targets)
    normalized_details = _normalize_details(details or {}, schema)
    detail_map = dict(normalized_details)
    missing = _required_details(kind, schema, detail_map) - detail_map.keys()
    if missing:
        raise ValueError(f"{kind} requires structured details: {', '.join(sorted(missing))}")
    if schema.requires_week and week_index is None:
        raise ValueError(f"{kind} requires week_index for duplicate checks")
    if week_index is not None and (not isinstance(week_index, int) or week_index < 0):
        raise ValueError("week_index must be a non-negative integer")
    subject_id = _derive_subject_id(kind, schema, detail_map, subject_id)
    if kind == "candidacy":
        event = activate_candidate(actors[0])
    elif kind == "non_candidacy":
        # A standby politician declines to enter the modelled main contest.
        # This records the declaration without inventing an active withdrawal.
        fact = f"declined_candidacy:{actors[0]}:{detail_map['contest_id']}"
        event = EventTemplate(
            event_type=kind, actors=actors,
            requires=frozenset({_status_fact(actors[0], CandidateStatus.STANDBY)}),
            forbids=frozenset({fact}), adds=frozenset({fact}), details=normalized_details,
        )
    elif kind == "primary_candidacy":
        # Nomination participation is scoped to its own contest; entering a
        # primary does not activate a candidate in the presidential lineup.
        fact = f"primary_candidate:{actors[0]}:{detail_map['contest_id']}"
        event = EventTemplate(
            event_type=kind, actors=actors,
            forbids=frozenset({fact}), adds=frozenset({fact}), details=normalized_details,
        )
    elif kind == "primary_result":
        outcome_fact = f"primary_outcome:{detail_map['contest_id']}:{detail_map['outcome_id']}"
        adds = {outcome_fact}
        deletes: set[str] = set()
        if detail_map.get("nominee_id"):
            nominee = str(detail_map["nominee_id"])
            if nominee not in actors:
                raise ValueError("primary_result nominee_id must name one of the event actors")
            adds.add(f"primary_winner:{detail_map['contest_id']}:{nominee}")
            adds.add(_status_fact(nominee, CandidateStatus.ACTIVE))
            deletes.add(_status_fact(nominee, CandidateStatus.STANDBY))
        event = EventTemplate(
            event_type=kind, actors=actors,
            forbids=frozenset({outcome_fact}),
            adds=frozenset(adds), deletes=frozenset(deletes),
            week_index=week_index, details=normalized_details,
        )
    elif kind == "withdrawal":
        event = withdraw(actors[0])
    elif kind == "debate":
        event = debate(actors, debate_id=str(detail_map["debate_id"]), week_index=week_index,
                       topic_id=detail_map.get("topic_id"), venue_id=detail_map.get("venue_id"),
                       format=detail_map.get("format"))
    elif kind == "endorsement":
        event = endorse(actors[0], targets[0])
    elif kind == "withdrawal_with_endorsement":
        event = withdraw_with_endorsement(actors[0], targets[0])
    elif kind == "agreement_ratified":
        if actors[0] == targets[0]:
            raise ValueError("An electoral agreement requires distinct campaign participants")
        fact = f"agreement_ratified:{detail_map['agreement_id']}"
        event = EventTemplate(
            event_type=kind, actors=actors, targets=targets,
            requires=frozenset({_status_fact(targets[0], CandidateStatus.ACTIVE)}),
            forbids=frozenset({fact}), adds=frozenset({fact}), details=normalized_details,
        )
    elif kind == "inquiry_opened":
        event = open_inquiry(actors[0])
    elif kind == "disqualification_permitted":
        event = permit_disqualification(actors[0])
    elif kind == "disqualification":
        event = disqualify(actors[0], targets[0] if targets else None, scenario_basis=scenario_basis)
    elif kind in {"campaign_visit", "campaign_interview", "proposal"}:
        event = EventTemplate(
            event_type=kind, actors=actors, targets=targets,
            requires=frozenset(_status_fact(actor, CandidateStatus.ACTIVE) for actor in actors),
            subject_id=subject_id, week_index=week_index, details=normalized_details,
        )
    else:
        event = EventTemplate(
            event_type=kind, actors=actors, targets=targets,
            subject_id=subject_id, week_index=week_index, details=normalized_details,
        )
    return EventTemplate(
        event_type=event.event_type,
        actors=event.actors,
        targets=event.targets,
        requires=event.requires,
        forbids=event.forbids,
        adds=event.adds,
        deletes=event.deletes,
        occurrence_id=occurrence_id,
        generation_key=generation_key,
        scenario_basis=event.scenario_basis,
        subject_id=subject_id,
        week_index=week_index,
        details=normalized_details,
    )
