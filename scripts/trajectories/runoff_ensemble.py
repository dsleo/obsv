"""Reproducible, exploratory two-round paths.

This is not a forecast. Each draw picks one polled ballot line-up (equal weight,
a judgment) and runs the coupled campaign simulation on it: the controlled event
generator emits dated events, and each one is applied to age sub-populations
from precomputed, candidate-named persona responses (event_cells.py), with no
model calls here. First-round uncertainty is drift and poll error fitted on 2017
and 2022. Runoff transfers are fitted to published duel polls, which also anchor
the polled duels. The calendar starts the Monday after the latest poll.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
from functools import partial
from datetime import date, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from statistics import fmean, pvariance
import tempfile

from scripts.trajectories import withdrawal_transfer
from scripts.trajectories.coupled_demo import run_coupled_demo
from scripts.trajectories.event_cells import ANNOUNCEMENTS, BENEFICIARY_EVENTS, GAIN, LIBRARY, OUTSIDE_REACH, UNPOPULAR_SHARE, EventCells, Responder, wording
from scripts.trajectories.first_round_noise import apply_noise
from scripts.trajectories.poll_inputs_2027 import BASELINE_V2 as BASELINE, POLL_INPUTS, anchored_share, duel_lead_weeks
from scripts.trajectories.policy_2027 import (
    CALENDAR_2027, REPLACEMENT_CLAIM_PREFIX, CampaignCalendar, draw_exits,
)

ROOT = Path(__file__).resolve().parents[2]
NOISE = ROOT / "configs/trajectories/first-round-noise.json"
CONFIG = ROOT / "configs/trajectories/runoff-2027-illustrative.json"
OUTPUT = ROOT / "src/data/scenario-ensemble-2027.json"
SNAPSHOTS = ROOT / "data/trajectories/snapshots"
MODEL_VERSION = "fr-2027-event-cells-v5"
# Real withdrawals declared since the polls were taken: their voters follow the dropout rule.
WITHDRAWN = {"tondelier": "2026-12-13"}
# The generator draws invented court cases for real people. They count in the simulation, but the published
# files never say whom one concerned, nor what it moved (which would give the name away).
UNNAMED = ("judicial_matter_opened", "investigation_opened", "charge_issued", "decision_issued", "appeal_filed")
DEBATE_DATES = ("2027-01-18", "2027-02-15", "2027-03-15", "2027-04-05")  # assumption


def file_sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def validate_runoff_config(config: dict, candidates: set[str]) -> None:
    if config.get("schemaVersion") != 1 or set(config["candidatePositions"]) != candidates:
        raise ValueError("Runoff positions must cover exactly the working roster")
    if any(not math.isfinite(float(x)) for x in config["candidatePositions"].values()):
        raise ValueError("Candidate positions must be finite")
    for key in ("ownRetention", "ownCrossVote", "eliminatedTurnout"):
        if not 0 <= float(config[key]) <= 1:
            raise ValueError(f"{key} must be a probability")
    if config["ownRetention"] + config["ownCrossVote"] > 1:
        raise ValueError("Finalist retention and cross-vote cannot exceed one")
    if not math.isfinite(float(config["distanceScale"])) or config["distanceScale"] <= 0:
        raise ValueError("distanceScale must be positive")
    shocks = config["eventShocks"]
    if len({s["id"] for s in shocks}) != len(shocks) or any(not math.isfinite(float(s["standardDeviation"])) or s["standardDeviation"] < 0 for s in shocks):
        raise ValueError("Runoff shocks must be finite, non-negative and uniquely identified")


def transfer(shares: dict[str, float], config: dict, a: str, b: str, shift: float) -> dict[str, float]:
    """Spatial-model runoff votes for ``a`` and ``b``; a positive shift favours ``a``."""
    positions = config["candidatePositions"]
    own, cross, scale = config["ownRetention"], config["ownCrossVote"], config["distanceScale"]
    votes = {a: own * shares[a] + cross * shares[b], b: own * shares[b] + cross * shares[a]}
    for candidate in positions:
        if candidate in (a, b):
            continue
        log_odds = (abs(positions[candidate] - positions[b]) - abs(positions[candidate] - positions[a])) / scale + shift
        fraction = 1 / (1 + math.exp(-max(-50, min(50, log_odds))))
        participating = shares[candidate] * config["eliminatedTurnout"]
        votes[a] += participating * fraction
        votes[b] += participating * (1 - fraction)
    return votes


def runoff(shares: dict[str, float], config: dict, seed: int,
           baseline_shares: dict[str, float] | None = None, polls: dict | None = None,
           aliases: dict[str, str] | None = None, weeks: int = 0) -> dict:
    """Draw finalists, transfers and runoff shocks once, on a registered-voter basis.

    With ``polls``, the two-way result is anchored to published duels and gets a polling error.
    ``aliases`` names whoever now holds a ballot slot (slot id -> successor) in the result.
    """
    positions = config["candidatePositions"]
    validate_runoff_config(config, set(positions))
    if set(shares) != set(positions) | {"other", "abstention"}:
        raise ValueError("Candidate shares do not match runoff configuration")
    if any(not math.isfinite(float(v)) or v < 0 for v in shares.values()) or abs(sum(shares.values()) - 1) > 1e-8:
        raise ValueError("First-round shares must form a probability simplex")
    rng = random.Random(seed ^ 0x6A09E667)
    # Stable random tiebreaker avoids alphabetically preferring a candidate.
    tie_order = {candidate: rng.random() for candidate in positions}
    finalists = sorted(positions, key=lambda c: (-shares[c], tie_order[c]))[:2]
    a, b = finalists
    if shares[b] <= 0:
        raise ValueError("At least two modelled candidates must have positive shares")
    shocks = [{"id": s["id"], "title": s["title"], "logOddsShift": rng.gauss(0, s["standardDeviation"])} for s in config["eventShocks"]]
    votes = transfer(shares, config, a, b, sum(item["logOddsShift"] for item in shocks))
    total = votes[a] + votes[b]
    if total <= 0:
        raise ValueError("Runoff has no modelled votes")
    named = lambda slot: (aliases or {}).get(slot, slot)
    if polls is not None:
        base = transfer(baseline_shares, config, a, b, 0.0)
        share = anchored_share(named(a), named(b), votes[a] / total, base[a] / (base[a] + base[b]), polls,
                               random.Random(seed ^ 0x3C6EF372), weeks)
        votes = {a: share * total, b: (1 - share) * total}
    winner = a if votes[a] > votes[b] else b if votes[b] > votes[a] else rng.choice(finalists)
    return {"finalists": [named(c) for c in finalists], "winner": named(winner),
            "shares": {named(c): votes[c] / total for c in (a, b)},
            "registeredVotes": {named(c): votes[c] for c in (a, b)},
            "shocks": shocks, "modelledValidVotes": total}


def rolling_calendar(as_of: str) -> CampaignCalendar:
    """Calendar from the Monday after the latest poll to the first round."""
    polled = date.fromisoformat(as_of)
    vote = date.fromisoformat(CALENDAR_2027.first_round_date)
    if polled >= vote:
        raise ValueError("The first round is over: this model does not simulate the campaign between the two rounds")
    start = polled + timedelta(days=(7 - polled.weekday()) % 7)
    if start >= vote:  # last days: one final, partial week from the day after the poll
        start = polled + timedelta(days=1)
    weeks = max(1, math.ceil((vote - start).days / 7))
    # Exit probabilities were set for a whole campaign; scale them to the time left.
    left = lambda p: 1 - (1 - p) ** (weeks / CALENDAR_2027.weeks)
    exits = CALENDAR_2027.exits
    debates = ((date.fromisoformat(d) - start).days // 7 for d in DEBATE_DATES)
    return replace(CALENDAR_2027, start_date=start.isoformat(), weeks=weeks,
                   debate_weeks=frozenset(w for w in debates if 0 <= w < weeks),
                   exits=replace(exits, withdrawal_by_share=tuple((floor, left(p)) for floor, p in exits.withdrawal_by_share),
                                 replacements=tuple((a, b, left(p)) for a, b, p in exits.replacements)))


def lineup_baselines(baseline: dict, inputs: dict) -> list[dict]:
    """Registered-voter shares for each polled line-up; abstention and other are unchanged."""
    mass = sum(baseline["shares"][c] for c in baseline["activeCandidates"])
    result = []
    for lineup in inputs["lineups"]:
        active = [c for c in baseline["activeCandidates"] if c in lineup["candidates"]]
        total = sum(lineup["candidates"][c] for c in active)
        shares = {name: 0.0 for name in baseline["activeCandidates"]}
        shares.update({c: mass * lineup["candidates"][c] / total for c in active})
        shares.update({k: baseline["shares"][k] for k in ("abstention", "other")})
        result.append({**{k: lineup[k] for k in ("id", "openCandidates", "configurations", "pollsters", "meanAgeDays")},
                       "active": active, "shares": shares})
    return result


def remove_withdrawn(lineups: list[dict], positions: dict) -> list[dict]:
    """Take candidates who have since withdrawn off each ballot."""
    for lineup in lineups:
        for candidate in WITHDRAWN:
            if candidate in lineup["active"]:
                shares = lineup["shares"]
                row = withdrawal_transfer.row(shares, candidate, lineup["active"], positions)
                held = shares[candidate]
                lineup["shares"] = {k: 0.0 if k == candidate else v + held * row[k] for k, v in shares.items()}
                lineup["active"] = [c for c in lineup["active"] if c != candidate]
    return lineups


def top_moves(before: dict, after: dict, limit: int = 2, floor: float = 5e-5) -> dict[str, float]:
    """Largest candidate changes of one event (abstention included)."""
    delta = {k: after[k] - before[k] for k in before if k != "other"}
    return {k: v for k, v in sorted(delta.items(), key=lambda x: -abs(x[1]))[:limit] if abs(v) >= floor}


def path_events(record: dict, responder: Responder) -> tuple[list[dict], dict[str, str]]:
    """Events with their simulated effect, plus who took over each slot (slot id -> successor).

    Weekly shares stay keyed by slot; later events are renamed to the successor.
    """
    events, aliases = [], {}
    named = lambda ids: [aliases.get(c, c) for c in ids]
    for adapted, row in zip(record["eventPath"], record["eventTrace"]):
        kind, actors = adapted["eventType"], adapted["actors"]
        claim = str((adapted.get("details") or {}).get("claim_id", ""))
        event = {"week": adapted["weekIndex"], "type": kind, "intensity": adapted["impactIntensity"]}
        if claim.startswith(REPLACEMENT_CLAIM_PREFIX):
            event["type"] = "ticket_replacement"
            aliases[actors[0]] = adapted["details"]["position"]
        elif kind in BENEFICIARY_EVENTS:
            actors = adapted["targets"]
        event.update({"actors": named(actors), "targets": []})
        status, change = row["response"]["status"], row["response"]["transition"]
        if status == "impact_unavailable":
            raise ValueError(f"No response for {kind} {actors}: {row['response'].get('reason')}")
        if status == "selected_obsv_panel_response" and change.get("kind") == "persona_panel_update":
            if kind in ANNOUNCEMENTS:
                event["reception"] = "unpopular" if responder.lands_badly(adapted["occurrenceId"]) else "popular"
            if kind == "debate":
                event["strong"], event["weak"] = named(responder.performers(adapted["actors"], adapted["occurrenceId"]))
            moves = top_moves(change["sharesBefore"], change["sharesAfter"])
            event["_delta"] = {aliases.get(k, k): change["sharesAfter"][k] - v
                               for k, v in change["sharesBefore"].items() if k != "other"}
            if moves:
                first = next(iter(moves))
                event["effect"] = {aliases.get(k, k): v for k, v in moves.items()}
                event["byAge"] = {band: state[first] - change["statesBefore"][band][first]
                                  for band, state in change["statesAfter"].items()}
        elif status == "structural_transfer_only":
            # Where the withdrawn candidate's voters went: the largest gains.
            gains = {aliases.get(k, k): v for k, v in change["netChange"].items() if v > 0 and k != "other"}
            event["_delta"] = gains
            departed, lost = min(change["netChange"].items(), key=lambda x: x[1])
            event["_exit"] = [departed, event["week"], {k: round(v, 6) for k, v in change["netChange"].items()
                                                        if v > 0 and k not in ("other", "abstention")}, round(-lost, 6)]
            event["effect"] = dict(sorted(gains.items(), key=lambda x: -x[1])[:4])
        if kind in UNNAMED:
            event = {"week": event["week"], "type": kind, "intensity": event["intensity"], "actors": [], "targets": []}
        events.append(event)
    return events, aliases


def add_finalist_effects(events: list[dict], finalists: list[str]) -> None:
    """Keep what each event did to the two finalists, even when it is not among its largest changes."""
    for event in events:
        delta = event.pop("_delta", {})
        extra = {c: delta[c] for c in finalists if abs(delta.get(c, 0.0)) >= 5e-5}
        if extra:
            event["effect"] = {**event.get("effect", {}), **extra}


def prepare_inputs(inputs: dict, directory: Path, library: Path = LIBRARY) -> dict:
    """Write each line-up's starting point where the coupled simulation reads it."""
    cells = EventCells(library)
    for index, lineup in enumerate(inputs["lineups"]):
        path = directory / f"lineup-{index}.json"
        path.write_text(json.dumps({
            "schemaVersion": 2, "shareBasis": "registered_voters", "shares": lineup["shares"],
            "activeCandidates": lineup["active"],
            "inactiveCandidates": [c for c in lineup["shares"]
                                   if c not in lineup["active"] and c not in ("abstention", "other")],
            "choiceUniverseVersion": inputs["choiceUniverseVersion"],
            "metadata": {"asOf": inputs["polls"]["asOf"]}}))
        lineup["baselinePath"], lineup["panel"] = path, cells.panel(lineup["shares"])
    return {**inputs, "cells": cells}


def simulate(seed: int, inputs: dict, impacts: bool) -> tuple[dict, dict, Responder, dict]:
    """One campaign before first-round noise."""
    lineup = inputs["lineups"][seed % len(inputs["lineups"])]
    calendar = inputs["calendar"]
    _, replaced = draw_exits(seed, lineup["shares"], lineup["active"], calendar)
    responder = Responder(inputs["cells"], seed, replaced)
    record = run_coupled_demo(
        seed=seed, weeks=calendar.weeks, parameter_mode="posterior", policy_2027=True, calendar=calendar,
        baseline_path=lineup["baselinePath"], fixed_selection_shares=True,
        persona_panel=deepcopy(lineup["panel"]), panel_exposure_policy=responder.exposure,
        structural_row_policy=lambda _event, candidate, shares, active: withdrawal_transfer.row(
            shares, candidate, active, inputs["config"]["candidatePositions"]),
        panel_response=responder, impact_gain=GAIN, persuasion_enabled=impacts)
    return lineup, record, responder, replaced


def among_candidates(shares: dict) -> dict[str, float]:
    total = sum(v for k, v in shares.items() if k not in ("abstention", "other"))
    return {k: v / total for k, v in shares.items() if k not in ("abstention", "other") and v > 0}


def overlap_probe(seed: int, inputs: dict) -> tuple[list[float], dict, dict]:
    """What events add to one campaign, next to what historical drift adds to the same campaign."""
    on = [w["sharesAfter"] for w in simulate(seed, inputs, True)[1]["weekly"]]
    off = [w["sharesAfter"] for w in simulate(seed, inputs, False)[1]["weekly"]]
    drift_only = {**inputs["noise"], "finalError": {"scale": 0.0, "exponent": 0.0}}
    base = among_candidates(off[-1])
    def change(shares: dict) -> dict:
        new = among_candidates(shares)
        return {c: (math.log(new[c] / v), v) for c, v in base.items() if c in new}
    return ([a["abstention"] - b["abstention"] for a, b in zip(on, off)],
            change(on[-1]), change(apply_noise(off, drift_only, seed)[1]))


def event_overlap(probes: list[tuple]) -> dict:
    """What has to come out so that events are not counted on top of what already includes them.

    The turnout assumption is an election-day one, so the average mobilisation of
    a campaign is removed. The drift uncertainty was fitted on polls that moved
    with their campaigns' events, so it is shrunk by the variance events now add.
    """
    turnout = [sum(week) / len(probes) for week in zip(*(p[0] for p in probes))]
    totals = [0.0, 0.0]
    for index, source in enumerate((1, 2)):
        for candidate in sorted({c for p in probes for c in p[source]}):
            values = [p[source][candidate] for p in probes if candidate in p[source]]
            if len(values) > 1:
                totals[index] += fmean(v[1] for v in values) * pvariance([v[0] for v in values])
    ratio = totals[0] / totals[1]
    return {"turnout": turnout, "driftScale": math.sqrt(max(0.0, 1.0 - ratio)), "eventVarianceRatio": ratio}


def without_average_turnout(weekly: list[dict], turnout: list[float]) -> list[dict]:
    result = []
    for shares, average in zip(weekly, turnout):
        abstention = shares["abstention"] - average
        scale = (1 - abstention - shares["other"]) / (1 - shares["abstention"] - shares["other"])
        result.append({k: abstention if k == "abstention" else v if k == "other" else v * scale
                       for k, v in shares.items()})
    return result


def compute_path(seed: int, inputs: dict, impacts: bool = True) -> dict:
    lineup, record, responder, replaced = simulate(seed, inputs, impacts)
    calendar = inputs["calendar"]
    shares, noise = [w["sharesAfter"] for w in record["weekly"]], inputs["noise"]
    overlap = inputs.get("overlap") if impacts else None
    if overlap:
        shares = without_average_turnout(shares, overlap["turnout"])
        noise = {**noise, "lead": noise["drift"], "drift": {**noise["drift"], "scale": noise["drift"]["scale"] * overlap["driftScale"]}}
    weekly, election_day = apply_noise(shares, noise, seed, lineup["leadWeeks"])
    events, aliases = path_events(record, responder) if impacts else ([], {s: n for s, (n, _) in replaced.items()})
    # What the page needs to redo both rounds after a change to the dropout transfers (recompute.ts).
    draw = {"lineup": lineup["id"], "day": {k: round(v, 7) for k, v in election_day.items() if k not in ("abstention", "other")},
            "exits": [e.pop("_exit") for e in events if "_exit" in e], "aliases": aliases,
            "z": round(random.Random(seed ^ 0x3C6EF372).gauss(0, 1), 6)}
    second = runoff(election_day, inputs["config"], seed, lineup["shares"], inputs["polls"], aliases, calendar.weeks)
    election_day = {aliases.get(k, k): v for k, v in election_day.items()}
    add_finalist_effects(events, second["finalists"])
    draw["shift"] = round(sum(shock["logOddsShift"] for shock in second["shocks"]), 6)
    return {"seed": seed, "lineup": lineup["id"],
            "weeks": [{"week": week, "shares": shares} for week, shares in enumerate(weekly)],
            "firstRound": election_day, "events": events, "runoff": second, "draw": draw}


def write_draws(path: Path, draws: list[dict], inputs: dict) -> None:
    """One compact row per campaign, and the runoff model they were decided with."""
    config, error = inputs["config"], inputs["polls"]["error"]
    ids = list(config["candidatePositions"])
    lineups = [x["id"] for x in inputs["lineups"]]
    model = {"ids": ids, "positions": [config["candidatePositions"][c] for c in ids],
             **{k: config[k] for k in ("ownRetention", "ownCrossVote", "eliminatedTurnout", "distanceScale")},
             "pairs": {k: v["mean"] for k, v in inputs["polls"]["duels"]["pairs"].items()},
             "unpolledSd": error["unpolledLogitSd"], "duelSd": error.get("duelLogitSd", 0.0),
             "weeklySd": error.get("duelWeeklyLogitSd", 0.0), "weeks": inputs["calendar"].weeks,
             "pairAges": {k: duel_lead_weeks(inputs["polls"], v) for k, v in inputs["polls"]["duels"]["pairs"].items()},
             "lineups": [[x["shares"].get(c, 0.0) for c in ids] for x in inputs["lineups"]]}
    rows = [[lineups.index(d["lineup"]), [d["day"].get(c, 0.0) for c in ids], d["shift"], d["z"],
             d["exits"], d["aliases"]] for d in draws]
    path.write_text(json.dumps({"model": model, "draws": rows}, separators=(",", ":")) + "\n")


def rounded(value):
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    return [rounded(v) for v in value] if isinstance(value, list) else value


def key_for(path: dict) -> str:
    return "|".join(sorted(path["runoff"]["finalists"]))


def summarize(paths: list[dict], config: dict, seed: int, validation: list[dict] | None = None, sample_size: int = 100) -> dict:
    if not paths:
        raise ValueError("Cannot summarize empty ensemble")
    duels: dict[str, dict] = {}
    groups: dict[str, dict] = {}
    winners: Counter = Counter()
    for path in paths:
        duel = key_for(path)
        finalists = sorted(path["runoff"]["finalists"])
        winner = path["runoff"]["winner"]
        withdrew = any(e["type"] in {"withdrawal", "withdrawal_with_endorsement"} for e in path["events"])
        d = duels.setdefault(duel, {"key": duel, "candidates": finalists, "count": 0, "wins": {c: 0 for c in finalists}})
        d["count"] += 1
        d["wins"][winner] += 1
        winners[winner] += 1
        group_key = f"{duel}|{winner}|{'withdrawal' if withdrew else 'no_withdrawal'}"
        g = groups.setdefault(group_key, {"key": group_key, "duel": duel, "winner": winner, "withdrawal": withdrew, "count": 0, "exampleSeed": path["seed"]})
        g["count"] += 1
    # Keep one representative for every (duel, winner, withdrawal) group, then
    # select the remaining display lines uniformly from the full ensemble.
    exemplar_seeds = {g["exampleSeed"] for g in groups.values()}
    examples = [p for p in paths if p["seed"] in exemplar_seeds]
    extras = [p for p in paths if p["seed"] not in exemplar_seeds]
    sampled = random.Random(seed ^ 0xC0FFEE).sample(extras, min(len(extras), max(0, sample_size - len(examples))))
    # The browser ships these: 4 decimals is 0.01 point and keeps the page a third of the size.
    displayed = [rounded(p) for p in sorted(examples + sampled, key=lambda p: p["seed"])]
    validation_summary = None
    if validation:
        other = Counter(key_for(p) for p in validation)
        other_winners = Counter(p["runoff"]["winner"] for p in validation)
        keys = set(duels) | set(other)
        winner_keys = set(winners) | set(other_winners)
        validation_summary = {"paths": len(validation),
          "maxDuelFrequencyDifference": max(abs(duels.get(k, {}).get("count", 0) / len(paths) - other[k] / len(validation)) for k in keys),
          "maxWinnerFrequencyDifference": max(abs(winners[k] / len(paths) - other_winners[k] / len(validation)) for k in winner_keys),
          "duels": dict(sorted(other.items())), "winners": dict(sorted(other_winners.items()))}
    by_lineup = []
    for name in sorted({p["lineup"] for p in paths}):
        group = [p for p in paths if p["lineup"] == name]
        by_lineup.append({"id": name, "paths": len(group),
            "duels": [{"key": k, "count": v} for k, v in Counter(key_for(p) for p in group).most_common()],
            "winners": [{"candidate": k, "count": v} for k, v in Counter(p["runoff"]["winner"] for p in group).most_common()]})
    return {"schemaVersion": 2, "label": "Exploratory two-round model, not an election forecast", "releaseReady": False,
            "runoffAssumptions": config, "paths": displayed,
            "duels": sorted(duels.values(), key=lambda d: (-d["count"], d["key"])),
            "winners": [{"candidate": k, "count": v} for k, v in winners.most_common()],
            "pathGroups": sorted(groups.values(), key=lambda g: (-g["count"], g["key"])),
            "lineups": by_lineup, "validation": validation_summary}


def load_inputs(alternative: dict | None = None) -> tuple[dict, dict]:
    """The published inputs, or the same with the poll averages of another half-life."""
    config = json.loads(CONFIG.read_text())
    baseline = json.loads(BASELINE.read_text())
    polls = {**json.loads(POLL_INPUTS.read_text()), **(alternative or {})}
    calendar = rolling_calendar(polls["asOf"])
    polls["gapDays"] = (date.fromisoformat(calendar.start_date) - date.fromisoformat(polls["asOf"])).days
    config.update({k: polls["transferFit"][k] for k in ("distanceScale", "eliminatedTurnout")})
    validate_runoff_config(config, set(baseline["activeCandidates"]))
    lineups = remove_withdrawn(lineup_baselines(baseline, polls), config["candidatePositions"])
    if not lineups:
        raise ValueError("No ballot line-up is polled often enough")
    for lineup in lineups:
        lineup["leadWeeks"] = (lineup["meanAgeDays"] + polls["gapDays"]) / 7
    return {"config": config, "lineups": lineups, "polls": polls, "calendar": calendar,
            "choiceUniverseVersion": baseline["choiceUniverseVersion"],
            "noise": json.loads(NOISE.read_text())["pooled"]}, baseline


def winners_of(paths) -> list[dict]:
    return [{"candidate": k, "count": v} for k, v in Counter(p["runoff"]["winner"] for p in paths).most_common()]


def sensitivity(pool, inputs: dict, seeds: range, directory: Path) -> dict:
    """Who wins without any event, and with older polls counting less or more (same seeds)."""
    count = len(seeds)
    plain = pool.map(partial(compute_path, inputs=inputs, impacts=False), seeds, chunksize=8)
    result = {"withoutEvents": {"paths": count, "winners": winners_of(plain)}, "halfLives": []}
    for alternative in inputs["polls"]["alternatives"]:
        days = alternative["halfLifeDays"]
        folder = directory / f"half-life-{days}"
        folder.mkdir()
        other = {**prepare_inputs(load_inputs(alternative)[0], folder), "overlap": inputs["overlap"]}
        result["halfLives"].append({"days": days, "paths": count, "winners": winners_of(
            pool.map(partial(compute_path, inputs=other), seeds, chunksize=8))})
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", type=int, default=2000)
    parser.add_argument("--validation-paths", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=310000)
    parser.add_argument("--validation-seed", type=int, default=410000)
    parser.add_argument("--sample-size", type=int, default=100)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--overlap-paths", type=int, default=400)
    parser.add_argument("--overlap-seed", type=int, default=510000)
    parser.add_argument("--sensitivity-paths", type=int, default=1000)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--snapshots", type=Path, default=SNAPSHOTS)
    args = parser.parse_args()
    if args.paths <= 0 or args.validation_paths < 0 or args.sample_size <= 0:
        parser.error("path counts and sample size must be positive (validation may be zero)")
    primary_seeds = range(args.seed, args.seed + args.paths)
    validation_seeds = range(args.validation_seed, args.validation_seed + args.validation_paths)
    if set(primary_seeds) & set(validation_seeds):
        parser.error("primary and validation seed ranges must not overlap")
    inputs, baseline = load_inputs()
    with tempfile.TemporaryDirectory() as directory, ProcessPoolExecutor(max_workers=args.workers) as pool:
        inputs = prepare_inputs(inputs, Path(directory))
        probes = pool.map(partial(overlap_probe, inputs=inputs), range(args.overlap_seed, args.overlap_seed + args.overlap_paths), chunksize=8)
        inputs["overlap"] = event_overlap(list(probes))
        work = partial(compute_path, inputs=inputs)
        primary = list(pool.map(work, primary_seeds, chunksize=8))
        validation = list(pool.map(work, validation_seeds, chunksize=8))
        tests = sensitivity(pool, inputs, primary_seeds[:args.sensitivity_paths], Path(directory))
    draws = [path.pop("draw") for path in primary]
    for path in validation:
        path.pop("draw")
    result = summarize(primary, inputs["config"], args.seed, validation, args.sample_size)
    calendar, lineups = inputs["calendar"], inputs["lineups"]
    tests["halfLives"].append({"days": inputs["polls"]["halfLifeDays"], "paths": args.paths, "winners": result["winners"]})
    tests["halfLives"].sort(key=lambda row: row["days"])
    result["sensitivity"] = tests
    result["provenance"] = {"policy": MODEL_VERSION, "start": calendar.start_date, "weeks": calendar.weeks,
        "primarySeed": args.seed, "validationSeed": args.validation_seed, "paths": args.paths,
        "firstRoundResponse": "precomputed_candidate_named_cells_by_age_band_historical_drift_and_poll_error",
        "eventCellsSha256": inputs["cells"].sha256, "impactGain": GAIN, "unpopularAnnouncementShare": UNPOPULAR_SHARE,
        "monotonicAdjustments": len(inputs["cells"].adjusted),
        "driftScaleBesideEvents": round(inputs["overlap"]["driftScale"], 4),
        "eventVarianceShareOfDrift": round(inputs["overlap"]["eventVarianceRatio"], 4),
        "averageTurnoutEffectRemoved": round(inputs["overlap"]["turnout"][-1], 4),
        "halfLifeDays": inputs["polls"]["halfLifeDays"],
        "pollAgeDays": round(fmean(x["meanAgeDays"] for x in lineups), 2),
        "pollsAsOf": inputs["polls"]["asOf"], "noiseSha256": file_sha(NOISE), "pollInputsSha256": file_sha(POLL_INPUTS),
        "baselineSha256": file_sha(BASELINE), "runoffConfigSha256": file_sha(CONFIG),
        "runoffCodeSha256": file_sha(Path(__file__)), "excludedFromRunoff": inputs["config"]["baselineUncommitted"]}
    for row, lineup in zip(result["lineups"], sorted(lineups, key=lambda x: x["id"])):
        row.update({k: lineup[k] for k in ("openCandidates", "configurations", "pollsters")})
    # Equal-weight mixture over line-ups: the starting point the page draws from.
    result["baselineShares"] = {k: round(sum(x["shares"][k] for x in lineups) / len(lineups), 6) for k in baseline["shares"]}
    result["wording"] = wording()
    result["publics"] = {"outsideReach": OUTSIDE_REACH, "events": {
        key: value for key, value in inputs["cells"].groups().items() if key.split("|")[0] not in UNNAMED}}
    result["transfer"] = withdrawal_transfer.published(result["baselineShares"], inputs["config"]["candidatePositions"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result["provenance"]["withdrawn"] = WITHDRAWN
    write_draws(args.output.with_name("scenario-draws-2027.json"), draws, inputs)
    args.output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
    args.snapshots.mkdir(parents=True, exist_ok=True)
    snapshot = {k: result[k] for k in ("provenance", "duels", "winners", "lineups", "sensitivity")}
    (args.snapshots / f"{inputs['polls']['asOf']}.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n")
    print(f"Wrote {args.output}; {len(result['paths'])} display paths; validation {result['validation']}", flush=True)


if __name__ == "__main__":
    main()
