"""Freeze 2027 poll inputs from Sondax and anchor runoff shares to polled duels.

Averages favour recent polls: a poll loses half its weight every HALF_LIFE_DAYS.
Each candidate (or duel) is averaged within a pollster, then across pollsters, a
pollster counting as much as its freshest poll. Shares are of expressed intentions.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import date, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from statistics import fmean, pstdev
from typing import Any, Mapping

from scripts.trajectories.opinion_baseline import from_registered_shares


ROOT = Path(__file__).resolve().parents[2]
CSV_PATH = ROOT / "data/incoming/sondax.csv"
BASELINE_V1 = ROOT / "configs/trajectories/registered-baseline-2027-v1.json"
ELECTIONS = ROOT / "src/data/scenario-election-results.json"
POLL_INPUTS = ROOT / "configs/trajectories/poll-inputs-2027.json"
BASELINE_V2 = ROOT / "configs/trajectories/registered-baseline-2027-v2.json"

# Assumption: an unpolled pair can be as wrong as the worst polled pair was on
# 2026-12-16 (Le Pen-Melenchon, |logit(poll) - logit(spatial model)| = 0.28; the
# RMS over the seven polled roster pairs was 0.12), on top of polling error.
UNPOLLED_MODEL_GAP = 0.28

# Who stands is open for these four; a poll configuration naming exactly a given
# subset of them is evidence for that ballot line-up and for no other.
OPEN_CANDIDACIES = ("attal", "philippe", "retailleau", "lisnard")
MIN_CONFIGURATIONS, MIN_POLLSTERS = 4, 2
# In the 2017 and 2022 polls, the shorter the half-life the better the average predicted the polls of the next
# two weeks and of four to five weeks later. 3 days was best by 1-3% at the longer horizon, but a 2027 line-up
# has few polls, so 7. The ensemble also runs ALTERNATIVE_HALF_LIVES to show what the choice changes.
HALF_LIFE_DAYS = 7
ALTERNATIVE_HALF_LIVES = (3, 14, 28)
# Someone polled this high, in polls carrying half the weight, cannot be left out: stop and ask for a position.
UNMODELLED_LIMIT = 0.05
DRIFT_LAGS = range(6, 13)  # weeks; shorter changes are mostly sampling noise


def _logit(share: float) -> float:
    if not math.isfinite(share) or not 0 <= share <= 1:
        raise ValueError("shares must be finite and between 0 and 1")
    share = min(1 - 1e-6, max(1e-6, share))
    return math.log(share / (1 - share))


def anchored_share(a: str, b: str, model_share_now: float, model_share_at_baseline: float,
                   poll_inputs: Mapping[str, Any], rng: random.Random, weeks: int = 0) -> float:
    """Return finalist ``a``'s runoff share against ``b``, with one error draw.

    Model shares are ``a``'s two-way share. For a polled pair the model only
    supplies movement since the baseline, applied to the poll level in logits.
    """
    if a == b:
        raise ValueError("A runoff needs two different finalists")
    first, second = sorted((a, b))
    sign = 1 if a == first else -1
    value = sign * _logit(model_share_now)
    duel = poll_inputs["duels"]["pairs"].get(f"{first}|{second}")
    error = poll_inputs["error"]
    # A polled duel has also drifted since its polls were taken.
    age = duel_lead_weeks(poll_inputs, duel) if duel else 0.0
    drift = error.get("duelWeeklyLogitSd", 0.0) * math.sqrt(weeks + age)
    if duel is None:
        value += rng.gauss(0, math.hypot(error["unpolledLogitSd"], drift))
    else:
        value += _logit(duel["mean"]) - sign * _logit(model_share_at_baseline)
        value += rng.gauss(0, math.hypot(error["duelLogitSd"], drift))
    return 1 / (1 + math.exp(-sign * max(-50.0, min(50.0, value))))


def duel_lead_weeks(poll_inputs: Mapping[str, Any], duel: Mapping[str, Any]) -> float:
    """Weeks between a duel's average poll and the start of the simulation."""
    return (duel.get("ageDays", 0.0) + poll_inputs.get("gapDays", 0)) / 7


def duel_error(elections: Mapping[str, Any]) -> dict[str, object]:
    """RMS logit miss of the poll-based duel estimate in past runoffs."""
    basis = []
    for year, election in sorted(elections.items()):
        actual = election["results"]["second_tour"]
        duel = next(d for d in election["duels"] if {d["a"], d["b"]} == set(actual) and d["sonde"])
        estimate, result = duel["a_moyenne"] / 100, actual[duel["a"]] / 100
        basis.append({"year": int(year), "candidate": duel["a"], "estimate": round(estimate, 6),
                      "result": round(result, 6), "logitError": round(_logit(result) - _logit(estimate), 6)})
    sd = math.sqrt(fmean(row["logitError"] ** 2 for row in basis))
    return {"duelLogitSd": round(sd, 6),
            "unpolledLogitSd": round(math.hypot(sd, UNPOLLED_MODEL_GAP), 6),  # replaced by the transfer fit
            "duelBasis": basis,
            "note": ("duelLogitSd is weakly estimated: RMS over two elections of the D'après les sondages "
                     "poll-based duel estimate dated the day before the first round. It omits drift from "
                     "today's polls to 2027, which must come from the simulated path and runoff shocks. "
                     f"unpolledLogitSd adds the runoff model's misfit on polled duels in quadrature.")}


def _read_polls(rows: list[dict[str, str]], since: str, tour: str, every: bool = False) -> list[tuple[str, str, dict[str, float]]]:
    """Return (pollster, field end, shares summing to one) for each poll configuration."""
    polls: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["tour"] == tour and row["terrain_fin"] >= since and (every or tour == "2" or row["configuration_principale"] == "1"):
            polls[row["sondage_id"], row["configuration"]].append(row)
    result = []
    for key, group in sorted(polls.items()):
        scores = {row["candidat_id"]: float(row["score"]) for row in group}
        total = sum(scores.values())
        if len(scores) != len(group) or total <= 0 or min(scores.values()) < 0 or (tour == "2" and len(scores) != 2):
            raise ValueError(f"Invalid poll configuration: {key}")
        result.append((group[0]["institut"], group[0]["terrain_fin"], {c: v / total for c, v in scores.items()}))
    return result


def poll_weights(polls: list[tuple[str, float]], half_life: float) -> list[float]:
    """Weights summing to one for (pollster, age in days): recent polls, and pollsters with one, count more."""
    raw = [2 ** (-age / half_life) for _, age in polls]
    total, freshest = defaultdict(float), defaultdict(float)
    for (pollster, _), weight in zip(polls, raw):
        total[pollster] += weight
        freshest[pollster] = max(freshest[pollster], weight)
    scale = sum(freshest.values())
    return [freshest[p] * w / total[p] / scale for (p, _), w in zip(polls, raw)]


def mean_age(polls: list[tuple[str, float]], half_life: float) -> float:
    return sum(w * age for w, (_, age) in zip(poll_weights(polls, half_life), polls))


def _average(observations: list[tuple[str, float, float]], half_life: float) -> dict[str, object]:
    """Average of (pollster, age in days, share)."""
    weights = poll_weights([(p, age) for p, age, _ in observations], half_life)
    houses = {p for p, _, _ in observations}
    values = [share for _, _, share in observations]
    return {"mean": round(sum(w * v for w, v in zip(weights, values)), 6), "n": len(values),
            "pollsters": len(houses), "sd": round(pstdev(values), 6),
            "min": round(min(values), 6), "max": round(max(values), 6)}


def duel_drift(polls: list[tuple[str, str, dict[str, float]]]) -> dict[str, object]:
    """Weekly random-walk sd of a duel in logits, from how past duel polls moved."""
    cells: dict = defaultdict(lambda: defaultdict(list))
    for pollster, end, shares in polls:
        first = sorted(shares)[0]
        week = date.fromisoformat(end).toordinal() // 7
        cells[tuple(sorted(shares))][week].append((pollster, 0, _logit(shares[first])))
    squared = []
    for weeks in cells.values():
        level = {week: _average(obs, 1)["mean"] for week, obs in weeks.items()}
        squared += [(level[w + lag] - level[w]) ** 2 / lag for w in level for lag in DRIFT_LAGS if w + lag in level]
    return {"duelWeeklyLogitSd": round(math.sqrt(fmean(squared)), 6) if squared else 0.0,
            "duelDriftObservations": len(squared)}


def lineups(polls: list[tuple[str, float, dict[str, float]]], half_life: float) -> list[dict[str, object]]:
    """First-round averages per ballot line-up, one entry for each line-up polled enough."""
    groups: dict[tuple, list] = defaultdict(list)
    for pollster, age, shares in polls:
        groups[tuple(c for c in OPEN_CANDIDACIES if c in shares)].append((pollster, age, shares))
    result = []
    for present, group in sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])):
        pollsters = {p for p, _, _ in group}
        if len(group) < MIN_CONFIGURATIONS or len(pollsters) < MIN_POLLSTERS:
            continue
        candidates: dict[str, list] = defaultdict(list)
        for pollster, age, shares in group:
            for candidate, share in shares.items():
                candidates[candidate].append((pollster, age, share))
        result.append({"id": "-".join(present) or "none", "openCandidates": list(present),
                       "configurations": len(group), "pollsters": len(pollsters),
                       "meanAgeDays": round(mean_age([(p, age) for p, age, _ in group], half_life), 2),
                       "candidates": {c: _average(v, half_life)["mean"] for c, v in sorted(candidates.items())}})
    return result


def fit_transfers(shares: Mapping[str, float], duels: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, object]:
    """Grid-fit the two runoff transfer parameters to the polled duels."""
    from scripts.trajectories.runoff_ensemble import transfer  # circular at import time
    pairs = [(*key.split("|"), row["mean"]) for key, row in duels.items()
             if set(key.split("|")) <= set(config["candidatePositions"])]
    best = None
    for scale in (x / 20 for x in range(2, 101)):
        for turnout in (x / 50 for x in range(15, 51)):
            trial = {**config, "distanceScale": scale, "eliminatedTurnout": turnout}
            misses = []
            for a, b, mean in pairs:
                votes = transfer(shares, trial, a, b, 0.0)
                misses.append(_logit(votes[a] / (votes[a] + votes[b])) - _logit(mean))
            loss = math.sqrt(fmean(m * m for m in misses))
            if best is None or loss < best[0]:
                best = (loss, scale, turnout)
    return {"distanceScale": best[1], "eliminatedTurnout": best[2], "rmsLogit": round(best[0], 6),
            "pairs": len(pairs)}


def build_poll_inputs(rows: list[dict[str, str]], elections: Mapping[str, Any], *, source_sha256: str,
                      first_days: int = 45, duel_days: int = 106,
                      half_life: float = HALF_LIFE_DAYS) -> dict[str, object]:
    if not rows:
        raise ValueError("No poll rows")
    as_of = max(row["terrain_fin"] for row in rows)

    aged = lambda polls: [(p, (date.fromisoformat(as_of) - date.fromisoformat(end)).days, s) for p, end, s in polls]

    def window(days: int, tour: str):
        since = (date.fromisoformat(as_of) - timedelta(days=days)).isoformat()
        polls = _read_polls(rows, since, tour)
        if not polls:
            raise ValueError(f"No tour {tour} polls since {since}")
        meta = {"since": since, "until": as_of, "pollCount": len(polls),
                "pollsters": sorted({p[0] for p in polls}), "fieldDates": sorted({p[1] for p in polls})}
        return aged(polls), meta

    first, first_meta = window(first_days, "1")
    candidates: dict[str, list] = defaultdict(list)
    for pollster, age, shares in first:
        for candidate, share in shares.items():
            candidates[candidate].append((pollster, age, share))
    second, duel_meta = window(duel_days, "2")
    duels: dict[tuple[str, str], list] = defaultdict(list)
    for pollster, age, shares in second:
        a, b = sorted(shares)
        duels[a, b].append((pollster, age, shares[a]))
    return {"schemaVersion": 1, "asOf": as_of,
            "source": {"file": "data/incoming/sondax.csv", "sha256": source_sha256},
            "method": "Each poll normalised to 1; weight halves every halfLifeDays; mean within pollster, then across pollsters weighted by their freshest poll. A candidate absent from a configuration is not counted as zero.",
            "halfLifeDays": half_life,
            "firstRound": {**first_meta, "meanAgeDays": round(mean_age([(p, age) for p, age, _ in first], half_life), 2),
                           "candidates": {c: _average(v, half_life) for c, v in sorted(candidates.items())}},
            "lineups": lineups(aged(_read_polls(rows, first_meta["since"], "1", every=True)), half_life),
            "duels": {**duel_meta, "meanOf": "share of the first candidate in the key",
                      "pairs": {f"{a}|{b}": {**_average(v, half_life), "ageDays": round(mean_age([(p, age) for p, age, _ in v], half_life), 2)}
                                for (a, b), v in sorted(duels.items())}},
            "error": {**duel_error(elections), **duel_drift(_read_polls(rows, "", "2"))}}


def unmodelled(rows: list[dict[str, str]], inputs: Mapping[str, Any], roster: set[str]) -> list[dict[str, object]]:
    """Polled people the model has no position for; raise when one is too big to leave out."""
    end = date.fromisoformat(str(inputs["asOf"]))
    polls = [(p, (end - date.fromisoformat(d)).days, s) for p, d, s in _read_polls(rows, inputs["firstRound"]["since"], "1")]
    weights = poll_weights([(p, age) for p, age, _ in polls], inputs["halfLifeDays"])
    found = []
    for candidate, row in inputs["firstRound"]["candidates"].items():
        if candidate in roster:
            continue
        tested = sum(w for w, (_, _, shares) in zip(weights, polls) if candidate in shares)
        if row["mean"] >= UNMODELLED_LIMIT and tested >= 0.5:
            raise ValueError(f"{candidate} polls at {row['mean']:.1%} but has no position or event cells: add them to the model")
        found.append({"id": candidate, "mean": row["mean"], "configurations": row["n"]})
    return found


def build_baseline_v2(v1: Mapping[str, Any], inputs: Mapping[str, Any]) -> dict[str, object]:
    """Redistribute v1's candidate mass by poll average; keep abstention and other."""
    active, inactive = v1["activeCandidates"], v1["inactiveCandidates"]
    averages = inputs["firstRound"]["candidates"]
    # Polls no longer test some candidates (withdrawn, or not running): they start at zero, off every ballot.
    level = {c: averages[c]["mean"] if c in averages else 0.0 for c in active}
    if sum(share > 0 for share in level.values()) < 2:
        raise ValueError("Fewer than two modelled candidates are polled")
    mass = sum(v1["shares"][c] for c in active)
    total = sum(level.values())
    shares = dict(v1["shares"])
    shares.update({c: mass * level[c] / total for c in active})
    shares.update({c: 0.0 for c in inactive})
    previous = v1["metadata"]
    kept = ("validOtherMeaning", "registeredValidIntention", "registeredAbstention", "otherComponents")
    metadata = {
        **{key: previous[key] for key in kept if key in previous},
        "asOf": inputs["asOf"],
        "sourceDates": [inputs["asOf"]],
        "fieldDates": inputs["firstRound"]["fieldDates"],
        "fieldDatesStatus": "provided",
        "shareBasisInput": "valid_vote_intentions",
        "provenance": {
            "kind": "pollster_balanced_average_with_v1_turnout_scenario",
            "description": "Candidate mass of the v1 baseline redistributed in proportion to pollster-balanced first-round averages. Abstention, other and their components are unchanged v1 assumptions.",
            "pollWindow": {key: inputs["firstRound"][key] for key in ("since", "until", "pollCount", "pollsters")},
            "sondaxSha256": inputs["source"]["sha256"],
        },
    }
    checked = from_registered_shares(
        shares, active_candidates=active, inactive_candidates=inactive,
        choice_universe_version=v1["choiceUniverseVersion"], as_of=inputs["asOf"],
    )
    return {"schemaVersion": 2, "shares": dict(checked.shares), "activeCandidates": list(active),
            "inactiveCandidates": list(inactive), "choiceUniverseVersion": v1["choiceUniverseVersion"],
            "shareBasis": "registered_voters", "metadata": metadata}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=CSV_PATH)
    parser.add_argument("--baseline", type=Path, default=BASELINE_V1)
    parser.add_argument("--elections", type=Path, default=ELECTIONS)
    parser.add_argument("--output", type=Path, default=POLL_INPUTS)
    parser.add_argument("--baseline-output", type=Path, default=BASELINE_V2)
    parser.add_argument("--first-days", type=int, default=45, help="first-round window before the latest poll")
    parser.add_argument("--duel-days", type=int, default=106, help="runoff window before the latest poll")
    args = parser.parse_args()
    raw = args.csv.read_bytes()
    rows, elections = list(csv.DictReader(raw.decode("utf-8-sig").splitlines())), json.loads(args.elections.read_text(encoding="utf-8"))
    build = lambda half_life: build_poll_inputs(rows, elections, source_sha256=sha256(raw).hexdigest(),
                                                first_days=args.first_days, duel_days=args.duel_days, half_life=half_life)
    inputs = build(HALF_LIFE_DAYS)
    baseline = build_baseline_v2(json.loads(args.baseline.read_text(encoding="utf-8")), inputs)
    from scripts.trajectories.runoff_ensemble import CONFIG
    config = json.loads(CONFIG.read_text())
    inputs["unmodelled"] = unmodelled(rows, inputs, set(baseline["activeCandidates"]))

    def fitted(polls: dict, shares: Mapping[str, float]) -> dict:
        fit = polls["transferFit"] = fit_transfers(shares, polls["duels"]["pairs"], config)
        polls["error"]["unpolledLogitSd"] = round(math.hypot(polls["error"]["duelLogitSd"], fit["rmsLogit"]), 6)
        return polls

    fitted(inputs, baseline["shares"])
    first = json.loads(args.baseline.read_text(encoding="utf-8"))
    others = [build(days) for days in ALTERNATIVE_HALF_LIVES]
    inputs["alternatives"] = [{k: v for k, v in fitted(other, build_baseline_v2(first, other)["shares"]).items()
                               if k in ("halfLifeDays", "lineups", "duels", "transferFit", "error")} for other in others]
    for path, value in ((args.output, inputs), (args.baseline_output, baseline)):
        path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
