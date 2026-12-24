"""Replay the reviewed 2017 20-week trail through the current event rules.

This is an oracle replay of supplied historical events, not a forecast and not
a reconstruction of the full as-of candidate-state history.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from datetime import date
import json
from pathlib import Path

from scripts.trajectories.event_threads import (
    ThreadedCampaignState, advance_thread, apply_threaded_event, start_thread,
)
from scripts.trajectories.ontology import (
    CAMPAIGN_DEPENDENT_FAMILIES, EVENT_FAMILIES, LEGAL_EVENT_FLOW,
    CampaignState, CandidateStatus, apply_event, build_event,
)
from scripts.trajectories.event_demo import load_configuration
from scripts.trajectories.historical_selection import select_occurrences, FOLLOW_UP


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/trajectories/historical/events"
START = date(2016, 12, 4)
END = date(2017, 4, 22)


def build_report(*, events=None, benchmark=None, parameters=None) -> dict:
    events = events or OUT
    benchmark = benchmark or events / "benchmark"
    annotations = select_occurrences(events, "fr-presidential-2017", START, END)
    exposure = json.loads((events / "benchmark/france-2017-20-week-actor-exposure.json").read_text())
    demo_types = set(load_configuration(parameters)["campaignDependent"]["eventTypeProbabilities"])
    lookup = {row["occurrenceId"]: row for row in annotations}
    # Interval starts are assigned by policy, including intervals crossing a week boundary.
    rows = [{"occurrenceId": r["occurrenceId"], "occurred": r["occurred"],
             "sameDayOrder": r.get("sameDayOrder"), "eventType": r["mapping"]["eventType"],
             "generationMode": r["mapping"]["generationMode"], "actors": r["actorIds"],
             "targets": r["targetIds"], "details": r["mapping"]["details"],
             "threadId": r["mapping"].get("threadId"), "stage": r["mapping"].get("stage"),
             "sequenceRole": "follow_up" if r["mapping"]["eventType"] in FOLLOW_UP else "arrival"}
            for r in annotations]
    rows.sort(key=lambda row: (row["occurred"]["startDate"], row["sameDayOrder"] if row["sameDayOrder"] is not None else -1, row["occurrenceId"]))
    statuses = {
        actor: CandidateStatus(info["statusAtWindowStart"])
        for actor, info in exposure["statusAtWindowStart"].items()
    }
    trail_actor_ids = {actor for row in rows for actor in row["actors"] + row["targets"]}
    missing_roster = trail_actor_ids - statuses.keys()
    if missing_roster:
        raise ValueError(f"Historical actor exposure is missing actors: {sorted(missing_roster)}")
    state = ThreadedCampaignState(CampaignState.initial(statuses, exposure["initialFacts"]))
    trace = []
    counts = Counter()
    state_effectless = []
    prior_same_day = {}
    for row in rows:
        occurrence = lookup[row["occurrenceId"]]
        day = row["occurred"]["startDate"]
        week = (date.fromisoformat(day) - START).days // 7
        kind = row["eventType"]
        event = build_event(
            kind, actors=row["actors"], targets=row["targets"],
            details=row["details"], occurrence_id=row["occurrenceId"],
            generation_key="historical:" + row["occurrenceId"], week_index=week,
        )
        before_facts = state.campaign.facts
        if kind in LEGAL_EVENT_FLOW:
            thread_id = row["threadId"]
            stage = row["stage"]
            if row["sequenceRole"] == "arrival":
                threaded = start_thread(
                    event, thread_id=thread_id, family="legal_process", stage=stage,
                    participants=tuple(row["actors"]), available_from_week=week,
                )
            else:
                threaded = advance_thread(event, state.thread(thread_id), stage=stage, available_from_week=week)
            state = apply_threaded_event(state, threaded, week_index=week)
        else:
            campaign_state = apply_event(state.campaign, event, week_index=week)
            state = replace(state, campaign=campaign_state)
        delta = sorted(state.campaign.facts - before_facts)
        if kind == "primary_result" and not delta:
            state_effectless.append(row["occurrenceId"])
        order_key = (day, row["sameDayOrder"])
        prior_same_day.setdefault(day, []).append({"occurrenceId": row["occurrenceId"], "eventType": kind, "order": row["sameDayOrder"]})
        counts[kind] += 1
        trace.append({
            "occurrenceId": row["occurrenceId"], "date": day, "weekIndex": week,
            "eventType": kind, "generationMode": row["generationMode"],
            "actors": row["actors"], "targets": row["targets"],
            "threadId": row["threadId"], "stage": row["stage"],
            "sameDayOrder": row["sameDayOrder"], "addedFacts": delta,
            "ruleReplay": "accepted",
        })
    hist_types = set(counts)
    campaign_dependent = {kind for kind in hist_types if EVENT_FAMILIES.get(kind) in CAMPAIGN_DEPENDENT_FAMILIES}
    result = {
        "schemaVersion": 2,
        "selectedOccurrenceIds": [r["occurrenceId"] for r in annotations],
        "status": "dated_actor_state_oracle_replay_not_probabilistic_backtest",
        "campaign": "French presidential election 2017",
        "window": {"start": START.isoformat(), "end": END.isoformat(), "inclusiveDays": 140, "weeks": 20},
        "initialStateAssumption": "Dated 2016-12-04 actor exposure snapshot from france-2017-20-week-actor-exposure.json; Hamon enters active status on his primary win, Asselineau on candidacy announcement, and Jadot withdraws on 2017-02-23.",
        "reviewedOccurrenceCount": len(rows),
        "allRulesAccepted": len(trace) == len(rows),
        "byEventType": dict(sorted(counts.items())),
        "campaignDependentTypes": sorted(campaign_dependent),
        "demoCampaignTypes": sorted(demo_types),
        "campaignDependentTypesAbsentFromFourWeekDemoOptions": sorted(campaign_dependent - demo_types),
        "effectlessPrimaryResults": state_effectless,
        "legalThreadsFinal": [{"threadId": t.thread_id, "stage": t.stage, "occurrenceCount": t.occurrence_count} for t in state.threads],
        "sameDayGroups": [items for day, items in sorted(prior_same_day.items()) if len(items) > 1],
        "finalCandidateStatuses": {actor: state.campaign.status(actor).value for actor in sorted(state.campaign.candidates)},
        "trace": trace,
        "limitations": [
            "Applying the annotated trail tests actor presence, event preconditions and state transitions under a retrospectively reconstructed exposure snapshot; it does not prove that the simulator would sample each event.",
            "The actor roster is event-scoped, not a census of every candidate, potential candidate, supporter or campaign actor at risk.",
            "Occurrence discovery and independent review remain incomplete, so unrecorded events and missing actors can still alter the historical state.",
            "Primary-result outcomes now add an outcome fact; only a result with an explicit nominee_id activates a candidate in campaign state.",
        ],
    }
    path = benchmark / "historical-2017-20-week-rule-replay.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    report = build_report()
    print(json.dumps({key: report[key] for key in (
        "reviewedOccurrenceCount", "allRulesAccepted", "byEventType",
        "campaignDependentTypesAbsentFromFourWeekDemoOptions", "effectlessPrimaryResults", "legalThreadsFinal",
    )}, ensure_ascii=False, indent=2))
