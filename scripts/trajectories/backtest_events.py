"""Score the 2027 event cells on dated 2017 and 2022 campaign events.

The cells name 2027 candidates, so they are first reduced to a rule without names:
for each event type, how much moves between the subject and (a) abstention or
(b) rivals near, mid or far from them on the left-right scale. A favourable event
draws a fraction of each of those groups; an unfavourable one costs the subject a
fraction of their own support. The rule is applied to the poll average just before
each past event and compared with the same-pollster poll change across it.

Nothing here saw 2017 or 2022 polls, apart from the one gain fitted at the end.
Claim boundary: poll changes mix every concurrent cause, poll dates have no
fieldwork window, and the 2022 events were typed by hand from their titles by the
author of this script. A pass would show plausible sign and size, not a causal effect.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import statistics

from scripts.trajectories.backtest_2022_events import score
from scripts.trajectories.backtest_ensemble import POSITIONS, slug
from scripts.trajectories.event_cells import ANNOUNCEMENTS, BENEFICIARY_EVENTS, UNPOPULAR_SHARE, EventCells
from scripts.trajectories.first_round_noise import HYPOTHETICAL, RESULTS
from scripts.trajectories.gain_loo_2022 import bootstrap, fit_gain, loo, mse, pct
from scripts.trajectories.runoff_ensemble import CONFIG

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / "data/trajectories/historical"
OUTPUT = HISTORY / "event-backtest.json"
ABSTENTION = 0.26  # assumption, as in the 2022 event backtest
LOSSES = ("judicial_matter_opened", "investigation_opened", "charge_issued", "decision_issued", "debate_weak",
          "proposal_unpopular", "statement_unpopular")
GAINS = ("campaign_visit", "proposal", "statement", "campaign_interview", "endorsement", "agreement_ratified",
         "appeal_filed", "debate_strong")
BINS = ("abstention", "near", "mid", "far")

# 2022 events of docs/trajectories/explorer-fill-and-2022-backtest-2026-12-18.md, typed from their titles.
# Left out: events with no matching type, debates (no recorded winner) and candidates not on the ballot.
TYPED_2022 = {
    ("2021-12-08", "statement"): ["anne-hidalgo"], ("2021-12-11", "campaign_visit"): ["valerie-pecresse"],
    ("2022-01-04", "statement"): ["emmanuel-macron"], ("2022-01-06", "statement"): ["valerie-pecresse"],
    ("2022-01-09", "endorsement"): ["eric-zemmour"], ("2022-01-13", "proposal"): ["anne-hidalgo"],
    ("2022-01-16", "campaign_visit"): ["jean-luc-melenchon"], ("2022-01-17", "decision_issued"): ["eric-zemmour"],
    ("2022-01-22", "endorsement"): ["eric-zemmour"], ("2022-01-29", "proposal"): ["yannick-jadot"],
    ("2022-02-05", "campaign_visit"): ["marine-le-pen", "eric-zemmour"],
    ("2022-02-06", "campaign_visit"): ["fabien-roussel"], ("2022-02-09", "endorsement"): ["emmanuel-macron"],
    ("2022-02-10", "proposal"): ["emmanuel-macron"], ("2022-02-13", "campaign_visit"): ["valerie-pecresse"],
    ("2022-02-16", "endorsement"): ["eric-zemmour"], ("2022-02-24", "context:security"): [],
    ("2022-02-26", "campaign_visit"): ["emmanuel-macron"], ("2022-02-28", "statement"): ["eric-zemmour"],
    ("2022-03-06", "endorsement"): ["eric-zemmour"], ("2022-03-10", "proposal"): ["emmanuel-macron"],
    ("2022-03-17", "proposal"): ["emmanuel-macron"], ("2022-03-20", "campaign_visit"): ["jean-luc-melenchon"],
    ("2022-03-21", "proposal"): ["eric-zemmour"], ("2022-03-27", "campaign_visit"): ["eric-zemmour"],
    ("2022-03-31", "campaign_interview"): ["nathalie-arthaud", "nicolas-dupont-aignan", "jean-lassalle",
                                           "marine-le-pen", "jean-luc-melenchon", "fabien-roussel"],
    ("2022-04-02", "campaign_visit"): ["emmanuel-macron"],
    ("2022-04-05", "campaign_interview"): ["anne-hidalgo", "yannick-jadot", "valerie-pecresse",
                                           "philippe-poutou", "eric-zemmour"],
}


def bin_of(distance: float) -> str:
    return "near" if distance < 0.75 else "mid" if distance < 1.75 else "far"


class Rule:
    """The cells without candidate names."""

    def __init__(self, cells: EventCells, positions: dict[str, float]) -> None:
        total = sum(cells.weights.values())
        shares = {c: sum(cells.states[b][c] * cells.weights[b] for b in cells.bands) / total for c in cells.choices}
        self.by_bin: dict[str, dict[str, float]] = {}
        for kind in GAINS + LOSSES:
            samples: dict[str, list[float]] = defaultdict(list)
            for subject in positions:
                key = f"{kind}|{subject}"
                if key not in cells.cells:
                    continue
                flow: dict[str, float] = defaultdict(float)  # net share moved from each choice to the subject
                for band in cells.bands:
                    for (source, destination), fraction in cells.cells[key][band].items():
                        moved = fraction * cells.states[band][source] * cells.weights[band] / total
                        if destination == subject:
                            flow[source] += moved
                        elif source == subject:
                            flow[destination] -= moved
                groups: dict[str, list[str]] = defaultdict(list)
                for other, position in positions.items():
                    if other != subject:
                        groups[bin_of(abs(position - positions[subject]))].append(other)
                groups["abstention"] = ["abstention"]
                for name, members in groups.items():
                    moved = sum(flow[k] for k in members)
                    base = shares[subject] if kind in LOSSES else sum(shares[k] for k in members)
                    samples[name].append(moved / base)
            self.by_bin[kind] = {name: statistics.fmean(values) for name, values in samples.items()}
        # Context events have no subject: keep each candidate's relative change, matched by position.
        self.context: dict[str, tuple[list[tuple[float, float]], float]] = {}
        for key in cells.cells:
            if key.startswith("context:") and key.endswith("|"):
                after = cells.respond([key], cells.states)
                new = {c: sum(after[b][c] * cells.weights[b] for b in cells.bands) / total for c in cells.choices}
                self.context[key[:-1]] = ([(positions[c], new[c] / shares[c] - 1) for c in positions],
                                          new["abstention"] - shares["abstention"])

    def apply(self, kind: str, subjects: list[str], shares: dict[str, float], positions: dict[str, float],
              unpopular: float = UNPOPULAR_SHARE) -> dict:
        """New shares (candidates and abstention) after the event.

        How a past announcement was received is not recorded here, so it gets the
        same mix of popular and unpopular that the simulation draws from.
        """
        if kind in ANNOUNCEMENTS:
            good = self._apply(kind, subjects, shares, positions)
            bad = self._apply(f"{kind}_unpopular", subjects, shares, positions)
            return {c: (1 - unpopular) * good[c] + unpopular * bad[c] for c in shares}
        return self._apply(kind, subjects, shares, positions)

    def _apply(self, kind: str, subjects: list[str], shares: dict[str, float], positions: dict[str, float]) -> dict:
        after = dict(shares)
        if kind.startswith("context:"):
            changes, abstention = self.context[kind]
            for c in positions:
                after[c] *= 1 + min(changes, key=lambda item: abs(item[0] - positions[c]))[1]
            scale = (1 - shares["abstention"] - abstention) / sum(after[c] for c in positions)
            return {c: after[c] * scale for c in positions} | {"abstention": shares["abstention"] + abstention}
        for subject in subjects:
            groups: dict[str, list[str]] = defaultdict(list)
            for other, position in positions.items():
                if other != subject:
                    groups[bin_of(abs(position - positions[subject]))].append(other)
            groups["abstention"] = ["abstention"]
            present = {name: self.by_bin[kind].get(name, 0.0) for name in groups}
            # A loss whose group is empty on this ballot is shared among the other groups.
            stretch = sum(self.by_bin[kind].values()) / sum(present.values()) if kind in LOSSES else 1.0
            for name, members in groups.items():
                pool = sum(shares[k] for k in members)
                if pool <= 0:  # nobody in this group has any support
                    continue
                moved = present[name] * (shares[subject] * stretch if kind in LOSSES else pool)
                for k in members:
                    after[k] -= moved * shares[k] / pool
                after[subject] += moved
        return after


def observed(polls: list[dict], day: date, ballot: set[str]) -> tuple[dict, dict] | None:
    """Average same-pollster poll before and change across `day`, for ballot candidates."""
    pairs = []
    for pollster in sorted({p["i"] for p in polls}):
        own = sorted((p for p in polls if p["i"] == pollster and not set(p["s"]) & HYPOTHETICAL), key=lambda p: p["d"])
        before = [p for p in own if day - timedelta(days=7) <= date.fromisoformat(p["d"]) < day]
        after = [p for p in own if day + timedelta(days=2) <= date.fromisoformat(p["d"]) <= day + timedelta(days=8)]
        if before and after and set(before[-1]["s"]) == set(after[0]["s"]) and len(set(before[-1]["s"]) & ballot) >= 5:
            pairs.append((before[-1]["s"], after[0]["s"]))
    if not pairs:
        return None
    names = set.intersection(*(set(b) for b, _ in pairs)) & ballot
    return ({n: statistics.fmean(b[n] for b, _ in pairs) for n in names},
            {n: statistics.fmean(a[n] - b[n] for b, a in pairs) for n in names})


def events(year: str) -> list[tuple[str, str, list[str]]]:
    """(date, event type, subjects)."""
    if year == "2022":
        return [(day, kind, subjects) for (day, kind), subjects in sorted(TYPED_2022.items())]
    rows = json.loads((HISTORY / "events/annotations/occurrences.json").read_text())["occurrences"]
    found = []
    for row in rows:
        kind = row["mapping"].get("eventType") or ""
        if row["campaignId"] != "fr-presidential-2017" or not (kind in GAINS + LOSSES or kind.startswith("context:")):
            continue
        subjects = row["targetIds"] if kind in BENEFICIARY_EVENTS else row["actorIds"]
        found.append((row["occurred"]["startDate"], kind, [] if kind.startswith("context:") else subjects))
    return sorted(found)


def backtest(year: str, rule: Rule, unpopular: float = UNPOPULAR_SHARE) -> list[dict]:
    result = json.loads(RESULTS.read_text())[year]["results"]
    polls = json.loads((HISTORY / f"prevision-{year}.json").read_text())["sondages"]
    ballot = set(result["premier_tour"])
    rows = []
    for day_text, kind, subjects in events(year):
        if day_text >= result["date_premier_tour"]:
            continue
        pair = observed(polls, date.fromisoformat(day_text), ballot)
        if pair is None:
            continue
        before, delta = pair
        positions = {slug(n): POSITIONS[year][n] for n in before}
        standing = [s for s in subjects if s in positions]
        if subjects and not standing:
            continue
        total = sum(before.values())
        shares = {slug(n): (1 - ABSTENTION) * v / total for n, v in before.items()} | {"abstention": ABSTENTION}
        after = rule.apply(kind, standing, shares, positions, unpopular)
        valid = lambda state, c: total * state[c] / (1 - state["abstention"])
        rows.append({"date": day_text, "type": kind, "subjects": standing,
                     "cells": {slug(n): [valid(after, slug(n)) - valid(shares, slug(n)), delta[n]] for n in before}})
    return rows


def summarise(rows: list[dict]) -> dict:
    flat = [(f"{r['date']} {r['type']}", c, p, o, c in r["subjects"])
            for r in rows for c, (p, o) in r["cells"].items()]
    grouped = [{"cells": list(map(tuple, r["cells"].values()))} for r in rows]
    boot = bootstrap(grouped)
    return {**score(flat), "fittedGain": fit_gain(grouped), "gainBootstrap90": [pct(boot, 0.05), pct(boot, 0.95)],
            "mse": {"noEventEffect": mse(0.0, grouped), "gain1": mse(1.0, grouped),
                    "gainFittedLeaveOneEventOut": loo(grouped)[1]["fitted"]}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    cells = EventCells()
    rule = Rule(cells, json.loads(CONFIG.read_text())["candidatePositions"].copy())
    by_year = {year: backtest(year, rule) for year in ("2017", "2022")}
    pooled = by_year["2017"] + by_year["2022"]
    report = {"schemaVersion": 1, "eventCellsSha256": cells.sha256, "rule": rule.by_bin,
              "pooled": summarise(pooled), "elections": {y: summarise(r) for y, r in by_year.items()}}
    # Gain fitted on one election, scored on the other.
    for year, other in (("2017", "2022"), ("2022", "2017")):
        gain = fit_gain([{"cells": list(map(tuple, r["cells"].values()))} for r in by_year[other]])
        held = [{"cells": list(map(tuple, r["cells"].values()))} for r in by_year[year]]
        report["elections"][year]["gainFromOtherElection"] = {
            "gain": gain, "mse": mse(gain, held), "noEventEffect": mse(0.0, held)}
    # The one assumption about announcements, and how much the score depends on it.
    report["unpopularShareSensitivity"] = {
        str(share): {key: value for key, value in summarise(
            [r for year in ("2017", "2022") for r in backtest(year, rule, share)]).items()
            if key in ("pearson", "fittedGain", "mse")}
        for share in (0.0, 0.25, 0.5, 0.75, 1.0)}
    report["events"] = by_year
    args.output.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: report[k] for k in ("pooled", "elections", "unpopularShareSensitivity")}, indent=2))
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
