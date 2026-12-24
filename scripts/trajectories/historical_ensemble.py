"""The 2027 two-round experiment, run from before the 2017 and 2022 first rounds.

Same generator, withdrawals, noise, runoff model and output as runoff_ensemble.py.
One difference: the 2027 event cells name 2027 candidates, so events move votes
through the name-free rule backtest_events.py derives from them (event type and
left-right distance). No model calls.

Set with hindsight: the ballot and the candidate positions. Noise is fitted on the
other election. No duel polls are used at the starting date.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from functools import partial
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace

from scripts.trajectories.backtest_ensemble import POSITIONS, setup, slug
from scripts.trajectories import withdrawal_transfer
from scripts.trajectories.backtest_events import Rule
from scripts.trajectories.event_cells import GAIN, LEVELS, NO_EFFECT, EventCells, wording
from scripts.trajectories.first_round_noise import CONFIG as NOISE, RESULTS
from scripts.trajectories.persona_panel import PersonaPanel
from scripts.trajectories.policy_2027 import CALENDAR_2027, CampaignCalendar
from scripts.trajectories.poll_inputs_2027 import POLL_INPUTS
from scripts.trajectories.runoff_ensemble import (
    CONFIG, DEBATE_DATES, compute_path, event_overlap, overlap_probe, summarize, write_draws,
)

ROOT = Path(__file__).resolve().parents[2]
MODEL_VERSION = "two-round-name-free-rule-v3"


def output_path(year: str) -> Path:
    return ROOT / f"src/data/scenario-ensemble-{year}.json"


class RuleCells:
    """Stands in for the event cells: same ids, applied through the name-free rule to one electorate."""

    def __init__(self, positions: dict[str, float]) -> None:
        cells = EventCells()
        base = json.loads(CONFIG.read_text())["candidatePositions"]
        self.sha256, self.adjusted, self.positions = cells.sha256, cells.adjusted, positions
        self.rules = {}
        for level in LEVELS:
            suffix = "" if level == LEVELS[0] else level
            # One rule per intensity: that level's cells under the ids the rule expects.
            view = SimpleNamespace(
                states=cells.states, weights=cells.weights, bands=cells.bands, choices=cells.choices,
                cells={key.removesuffix(suffix) if key.startswith("context:") else key.removesuffix(f"|{suffix}"): value
                       for key, value in cells.cells.items()
                       if (key.endswith(suffix) if suffix else not key.endswith(LEVELS[1:]))})
            view.respond = partial(EventCells.respond, view)
            self.rules[level] = Rule(view, base)

    def respond(self, cell_ids: list[str], states: dict) -> dict:
        result = {}
        for group, state in states.items():
            after = dict(state)
            for cell_id in cell_ids:
                kind, subject, *level = cell_id.split("|") + ([] if "|" in cell_id else [""])
                if kind in NO_EFFECT:
                    continue
                level = next((part for part in [subject, *level] if part in LEVELS), LEVELS[0])
                positions = {c: p for c, p in self.positions.items() if after[c] > 0}
                subjects = [] if kind.startswith("context:") else [subject]
                if subjects and subject not in positions:
                    continue
                moved = self.rules[level]._apply(kind, subjects, {c: after[c] for c in [*positions, "abstention"]}, positions)
                moved = {c: max(0.0, v) for c, v in moved.items()}
                scale = (1 - after["other"]) / sum(moved.values())
                after.update({c: v * scale for c, v in moved.items()})
            result[group] = after
        return result

    def panel(self, shares: dict[str, float]) -> PersonaPanel:
        return PersonaPanel.create({"electorate": dict(shares)}, {"electorate": 1.0}, tuple(shares),
                                   expected_shares=shares, weight_basis="one group: the starting poll average")


def calendar_for(election: dict) -> CampaignCalendar:
    """The 2027 assumptions at the same distance from the first round."""
    start, first = date.fromisoformat(election["startDate"]), date.fromisoformat(election["firstRoundDate"])
    weeks = election["weeks"]
    before = (date.fromisoformat(CALENDAR_2027.first_round_date) - date.fromisoformat(d) for d in DEBATE_DATES)
    debates = ((first - gap - start).days // 7 for gap in before)
    left = lambda p: 1 - (1 - p) ** (weeks / CALENDAR_2027.weeks)
    exits = CALENDAR_2027.exits
    return CampaignCalendar(
        start_date=election["startDate"], first_round_date=election["firstRoundDate"], weeks=weeks,
        debate_weeks=frozenset(w for w in debates if 0 <= w < weeks), contest_id=f"fr-presidential-{election['year']}",
        path_prefix=f"fr-{election['year']}",
        exits=replace(exits, withdrawal_by_share=tuple((floor, left(p)) for floor, p in exits.withdrawal_by_share),
                      replacements=()))


def load_inputs(year: str, horizon: int = 17) -> dict:
    election = setup(year, horizon)
    polls = json.loads(POLL_INPUTS.read_text())
    config = election["config"]
    config.update({k: polls["transferFit"][k] for k in ("distanceScale", "eliminatedTurnout")})
    second = json.loads(RESULTS.read_text())[year]["results"]["date_second_tour"]
    config["secondRoundDates"] = {"first": election["firstRoundDate"], "second": second}
    active = sorted(election["truth"])
    other = "2022" if year == "2017" else "2017"
    return {"election": election, "config": config, "calendar": calendar_for(election),
            "choiceUniverseVersion": f"fr-{year}-ballot-v1", "noise": json.loads(NOISE.read_text())["elections"][other],
            "noiseFittedOn": other, "polls": {"asOf": election["startDate"], "duels": {"pairs": {}}, "error": polls["error"]},
            "lineups": [{"id": "ballot", "active": active, "shares": election["shares"],
                         "leadWeeks": election["leadWeeks"], "openCandidates": [], "configurations": 1, "pollsters": 1}]}


def prepare(inputs: dict, directory: Path) -> dict:
    cells = RuleCells(inputs["config"]["candidatePositions"])
    for index, lineup in enumerate(inputs["lineups"]):
        path = directory / f"lineup-{index}.json"
        path.write_text(json.dumps({
            "schemaVersion": 2, "shareBasis": "registered_voters", "shares": lineup["shares"],
            "activeCandidates": lineup["active"], "inactiveCandidates": [],
            "choiceUniverseVersion": inputs["choiceUniverseVersion"], "metadata": {"asOf": inputs["polls"]["asOf"]}}))
        lineup["baselinePath"], lineup["panel"] = path, cells.panel(lineup["shares"])
    return {**inputs, "cells": cells}


def draw(seed: int, inputs: dict) -> dict:
    path = compute_path(seed, inputs)
    for event in path["events"]:
        event.pop("byAge", None)  # one electorate, so there are no age bands to report
    return path


def observed(year: str) -> dict:
    """What happened, under the same candidate ids."""
    results = json.loads(RESULTS.read_text())[year]["results"]
    first = {slug(n): v for n, v in results["premier_tour"].items()}
    second = {slug(n): v for n, v in results["second_tour"].items()}
    return {"firstRound": first, "runoff": second, "finalists": sorted(second), "winner": max(second, key=second.get)}


LATE = ROOT / "src/data/scenario-late.json"
LATE_WEEKS = 7


def late(paths: int, seed: int, overlap_paths: int, overlap_seed: int, workers: int, years: list) -> None:
    """The same experiment started closer to the vote: only who wins and which duel, for the results page."""
    report = {}
    for year in years:
        with tempfile.TemporaryDirectory() as directory, ProcessPoolExecutor(max_workers=workers) as pool:
            inputs = prepare(load_inputs(year, LATE_WEEKS), Path(directory))
            probes = pool.map(partial(overlap_probe, inputs=inputs), range(overlap_seed, overlap_seed + overlap_paths), chunksize=8)
            inputs["overlap"] = event_overlap(list(probes))
            drawn = list(pool.map(partial(draw, inputs=inputs), range(seed, seed + paths), chunksize=8))
        for path in drawn:
            path.pop("draw")
        result = summarize(drawn, inputs["config"], seed)
        report[year] = {"start": inputs["calendar"].start_date, "weeks": inputs["calendar"].weeks, "paths": paths,
                        "winners": result["winners"], "duels": result["duels"]}
    LATE.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"Wrote {LATE}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--paths", type=int, default=2000)
    parser.add_argument("--validation-paths", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=310000)
    parser.add_argument("--validation-seed", type=int, default=410000)
    parser.add_argument("--overlap-paths", type=int, default=400)
    parser.add_argument("--overlap-seed", type=int, default=510000)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--years", nargs="+", default=["2017", "2022"])
    parser.add_argument("--late", action="store_true", help="only refresh the later-start summary")
    args = parser.parse_args()
    late(args.paths, args.seed, args.overlap_paths, args.overlap_seed, args.workers, args.years)
    if args.late:
        return
    for year in args.years:
        with tempfile.TemporaryDirectory() as directory, ProcessPoolExecutor(max_workers=args.workers) as pool:
            inputs = prepare(load_inputs(year), Path(directory))
            probes = pool.map(partial(overlap_probe, inputs=inputs), range(args.overlap_seed, args.overlap_seed + args.overlap_paths), chunksize=8)
            inputs["overlap"] = event_overlap(list(probes))
            work = partial(draw, inputs=inputs)
            primary = list(pool.map(work, range(args.seed, args.seed + args.paths), chunksize=8))
            validation = list(pool.map(work, range(args.validation_seed, args.validation_seed + args.validation_paths), chunksize=8))
        draws = [path.pop("draw") for path in primary]
        for path in validation:
            path.pop("draw")
        result = summarize(primary, inputs["config"], args.seed, validation)
        calendar = inputs["calendar"]
        result["provenance"] = {"policy": MODEL_VERSION, "start": calendar.start_date, "weeks": calendar.weeks,
            "primarySeed": args.seed, "validationSeed": args.validation_seed, "paths": args.paths,
            "firstRoundResponse": "name_free_rule_from_2027_cells_historical_drift_and_poll_error",
            "eventCellsSha256": inputs["cells"].sha256, "impactGain": GAIN, "noiseFittedOn": inputs["noiseFittedOn"],
            "driftScaleBesideEvents": round(inputs["overlap"]["driftScale"], 4),
            "pollsAsOf": inputs["polls"]["asOf"]}
        for row in result["lineups"]:
            row.update({"openCandidates": [], "configurations": 1, "pollsters": 1})
        result["baselineShares"] = {k: round(v, 6) for k, v in inputs["lineups"][0]["shares"].items()}
        result["names"] = {slug(n): n for n in POSITIONS[year]}
        result["wording"] = wording()
        result["transfer"] = withdrawal_transfer.published(result["baselineShares"], inputs["config"]["candidatePositions"])
        result["observed"] = observed(year)
        output_path(year).write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
        write_draws(output_path(year).with_name(f"scenario-draws-{year}.json"), draws, inputs)
        print(f"Wrote {output_path(year)}; validation {result['validation']}", flush=True)


if __name__ == "__main__":
    main()
