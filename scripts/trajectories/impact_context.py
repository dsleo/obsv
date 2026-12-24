"""Explicit, reviewed actor/target bindings for synthetic impact scenarios."""
from datetime import date, datetime
import json
from typing import Mapping


def context_key(binding):
    if binding is None:
        return None
    if not isinstance(binding, Mapping) or binding.get("matchPolicy") != "exact_event_context":
        raise ValueError("context binding requires exact_event_context matchPolicy")
    actors, targets = binding.get("actors"), binding.get("targets")
    for value in (actors, targets):
        if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value) or len(set(value)) != len(value):
            raise ValueError("context binding actors and targets must be unique nonempty IDs")
    details = binding.get("eventDetails")
    if not isinstance(details, Mapping) or any(not isinstance(key, str) or not key for key in details):
        raise ValueError("context binding requires an eventDetails object")
    try:
        detail_key = json.dumps(details, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError("context binding eventDetails must be finite JSON data") from None
    week, stamp, subject = binding.get("weekIndex"), binding.get("eventDate"), binding.get("subjectId")
    if type(week) is not int or week < 0 or "eventDate" not in binding or "subjectId" not in binding:
        raise ValueError("context binding requires weekIndex, eventDate and subjectId")
    if subject is not None and (not isinstance(subject, str) or not subject.strip()):
        raise ValueError("context binding subjectId must be null or a nonempty string")
    if stamp is not None:
        try:
            if not isinstance(stamp, str) or date.fromisoformat(stamp).isoformat() != stamp:
                raise ValueError
        except ValueError:
            raise ValueError("context binding eventDate must be null or an ISO date") from None
    if not isinstance(binding.get("reviewer"), str) or not binding["reviewer"].strip():
        raise ValueError("context binding requires a reviewer")
    if not isinstance(binding.get("rationale"), str) or len(binding["rationale"].strip()) < 20:
        raise ValueError("context binding requires a substantive review rationale")
    try:
        reviewed = datetime.fromisoformat(binding["reviewedAt"].replace("Z", "+00:00"))
        if reviewed.tzinfo is None:
            raise ValueError
    except (KeyError, AttributeError, ValueError):
        raise ValueError("context binding reviewedAt must be a timezone-aware ISO timestamp") from None
    return tuple(actors), tuple(targets), detail_key, week, stamp, subject


def event_context_key(actors, targets, details, week, event_date, subject):
    return tuple(actors), tuple(targets), json.dumps(details, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False), week, event_date, subject
