"""One occurrence-identity policy shared by rate and impact adapters.

A story is evidence about related coverage, not an occurrence identifier.
Explicit occurrenceId coding wins. Uncoded rows in repeated stories are
quarantined. Singleton rows remain explicitly unaudited source-row proxies.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import hashlib
import json
from typing import Any, Mapping, Sequence


def content_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def group_occurrences(
    events: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, list[Mapping[str, Any]]], list[dict[str, Any]]]:
    """Return accepted groups and an auditable list of quarantined groups.

    occurrenceId is upstream coding, not automatically inferred here. Multiple
    rows coded as one occurrence must agree on category and occurrence date.
    """
    stories: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    seen: set[str] = set()
    for row in events:
        if not isinstance(row, Mapping) or not isinstance(row.get("id"), str) or not row["id"]:
            raise ValueError("each event requires a non-empty string id")
        if row["id"] in seen:
            raise ValueError(f"duplicate source-row id: {row['id']}")
        seen.add(row["id"])
        if not isinstance(row.get("category"), str) or not row["category"].strip():
            raise ValueError(f"event {row['id']} requires a category")
        if not isinstance(row.get("occurredAt"), str):
            raise ValueError(f"event {row['id']} requires occurredAt")
        date.fromisoformat(row["occurredAt"][:10])
        if "occurrenceId" in row and (not isinstance(row["occurrenceId"], str) or not row["occurrenceId"].strip()):
            raise ValueError("occurrenceId must be a non-empty string when supplied")
        stories[str(row.get("storyId") or row["id"])].append(row)

    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    excluded: list[dict[str, Any]] = []
    for story_id, rows in sorted(stories.items()):
        unresolved = [row for row in rows if not row.get("occurrenceId")]
        if len(rows) > 1 and unresolved:
            excluded.append({"storyId": story_id,
                             "eventIds": sorted(row["id"] for row in unresolved),
                             "reason": "repeated_story_requires_occurrence_coding"})
        for row in rows:
            if row.get("occurrenceId"):
                key = "coded:" + row["occurrenceId"]
            elif len(rows) == 1:
                key = "row:" + row["id"]
            else:
                continue
            groups[key].append(row)

    accepted: dict[str, list[Mapping[str, Any]]] = {}
    for occurrence_id, rows in sorted(groups.items()):
        categories = {row["category"] for row in rows}
        days = {row["occurredAt"][:10] for row in rows}
        if len(categories) != 1 or len(days) != 1:
            excluded.append({"occurrenceId": occurrence_id,
                             "eventIds": sorted(row["id"] for row in rows),
                             "reason": "conflicting_occurrence_category_or_date"})
        else:
            accepted[occurrence_id] = rows
    return accepted, excluded


def identity_provenance(groups: Mapping[str, Any], exclusions: Sequence[Any]) -> dict[str, Any]:
    return {
        "policyVersion": "explicit-occurrence-or-singleton-row-v1",
        "codedOccurrenceCount": sum(key.startswith("coded:") for key in groups),
        "sourceRowProxyCount": sum(key.startswith("row:") for key in groups),
        "groupingHash": content_hash({key: sorted(row["id"] for row in rows)
                                     for key, rows in groups.items()}),
        "exclusions": list(exclusions),
        "limitation": "Singleton source rows remain unaudited occurrence proxies; exclusions can be selective.",
    }
