"""First-round opinion uncertainty: weekly drift plus one final polling error.

Both act on each candidate's share *among candidates*, as independent Gaussian
log shocks followed by renormalisation. Tails are Student-t: each candidate
draws one volatility factor for the whole campaign, and one for election day.
The log-scale standard deviation depends
on size: ``scale * share ** -exponent``. Drift accumulates as a random walk; the
final error is applied once, on top of the last week.

The CLI fits both pairs of parameters from the 2017 and 2022 poll histories and
prints an in-sample and cross-election coverage check. See
docs/trajectories/first-round-uncertainty.md.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date
import json
import math
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[2]
HISTORY = ROOT / "data/trajectories/historical"
RESULTS = ROOT / "src/data/scenario-election-results.json"
CONFIG = ROOT / "configs/trajectories/first-round-noise.json"

UNTOUCHED = ("abstention", "other")
SHARE_FLOOR = 0.005  # keeps small-candidate shocks bounded; also floors 0% polls
DRIFT_LAG = 4  # weeks; one-week changes are inflated by poll sampling noise
HORIZON = 17

# Rows naming one of these describe a ballot that could not happen.
HYPOTHETICAL = {"François Hollande", "Alain Juppé", "Nicolas Sarkozy", "Manuel Valls", "Xavier Bertrand"}
# Rows must name all of these, so that weeks are comparable.
REQUIRED = {
    "2017": {"Emmanuel Macron", "Marine Le Pen", "François Fillon", "Jean-Luc Mélenchon", "Benoît Hamon"},
    "2022": {"Emmanuel Macron", "Marine Le Pen", "Jean-Luc Mélenchon", "Éric Zemmour", "Valérie Pécresse"},
}


def _normalise(values: dict[str, float]) -> dict[str, float]:
    total = sum(values.values())
    return {k: v / total for k, v in values.items()} if total > 0 else dict(values)


def _sigma(share: float, block: dict) -> float:
    return block["scale"] * max(share, SHARE_FLOOR) ** -block["exponent"]


def apply_noise(weekly: list[dict[str, float]], params: dict, seed: int,
                lead_weeks: float = 0.0) -> tuple[list[dict[str, float]], dict[str, float]]:
    """Return (perturbed weekly share vectors, simulated election-day vector).

    ``params`` is one fitted block (``config["pooled"]`` or
    ``config["elections"][year]``). ``weekly[t]`` is taken to be ``t + 1`` weeks
    after the starting point. ``lead_weeks`` is how long before it the polls were
    taken on average: that drift (``params["lead"]``, by default the weekly drift)
    is applied first. Abstention, other and zero shares are kept.
    """
    if not weekly:
        raise ValueError("At least one week is required")
    rng = random.Random(f"first-round-noise:{seed}")
    tails = random.Random(f"first-round-tails:{seed}")

    def volatility(block: dict) -> dict[str, float]:
        df = block.get("df")  # absent: Gaussian
        return {name: math.sqrt((df - 2) / tails.gammavariate(df / 2, 2)) if df else 1.0
                for name in sorted(weekly[-1]) if name not in UNTOUCHED}

    offsets: dict[str, float] = defaultdict(float)

    def shifted(vector: dict[str, float]) -> dict[str, float]:
        candidates = {k: v for k, v in vector.items() if k not in UNTOUCHED}
        total = sum(candidates.values())
        moved = _normalise({k: v * math.exp(offsets[k]) for k, v in candidates.items()})
        return {k: moved[k] * total if k in moved else v for k, v in vector.items()}

    def shock(vector: dict[str, float], block: dict, factor: dict[str, float]) -> None:
        current = shifted(vector)
        names = sorted(k for k in vector if k not in UNTOUCHED)
        total = sum(current[k] for k in names)
        for name in names:
            # Draw even for withdrawn candidates, so a withdrawal does not
            # reshuffle everyone else's random numbers.
            z = rng.gauss(0, 1)
            if total > 0:
                offsets[name] += _sigma(current[name] / total, block) * z * factor.get(name, 1.0)

    path = []
    campaign = volatility(params["drift"])
    if lead_weeks > 0:
        block = params.get("lead", params["drift"])
        shock(weekly[0], {**block, "scale": block["scale"] * math.sqrt(lead_weeks)}, campaign)
    for vector in weekly:
        shock(vector, params["drift"], campaign)
        path.append(shifted(vector))
    shock(weekly[-1], params["finalError"], volatility(params["finalError"]))
    return path, shifted(weekly[-1])


def weekly_polls(year: str) -> tuple[dict[int, dict[str, float]], dict[str, float]]:
    """Return ({weeks before the first round: shares}, actual shares).

    Shares are among final-ballot candidates. Each pollster counts once per week.
    """
    result = json.loads(RESULTS.read_text())[year]["results"]
    actual = result["premier_tour"]
    election = date.fromisoformat(result["date_premier_tour"])
    cells: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for row in json.loads((HISTORY / f"prevision-{year}.json").read_text())["sondages"]:
        names = set(row["s"])
        if names & HYPOTHETICAL or not REQUIRED[year] <= names:
            continue
        week = (election - date.fromisoformat(row["d"])).days // 7
        if week < 0:
            continue
        for name, share in row["s"].items():
            if name in actual:
                cells[week][name][row["i"]].append(share / 100)
    polls = {}
    for week, candidates in cells.items():
        polls[week] = _normalise({
            name: max(SHARE_FLOOR / 2, sum(sum(v) / len(v) for v in houses.values()) / len(houses))
            for name, houses in candidates.items()})
    return polls, _normalise({k: v / 100 for k, v in actual.items()})


def changes(before: dict[str, float], after: dict[str, float], steps: int) -> list[tuple]:
    """Log changes over ``steps`` shocks, with what is needed for their variance."""
    common = sorted(set(before) & set(after))
    a = _normalise({k: before[k] for k in common})
    b = _normalise({k: after[k] for k in common})
    field = [max(a[k], SHARE_FLOOR) for k in common]
    return [(math.log(b[k] / a[k]), max(a[k], SHARE_FLOOR), field, steps) for k in common]


def fit_block(observations: list[tuple]) -> dict:
    """Gaussian maximum likelihood for scale and exponent (exponent on a grid).

    Renormalisation changes the variance of the observed log change: to first
    order it is scale² · [p_i^-2b (1 - 2 p_i) + Σ_j p_j^(2 - 2b)] per step.
    """
    best = None
    for step in range(101):
        exponent = step / 100
        factors = [
            steps * (p ** (-2 * exponent) * (1 - 2 * p) + sum(q ** (2 - 2 * exponent) for q in field))
            for _, p, field, steps in observations]
        variance = sum(o[0] ** 2 / f for o, f in zip(observations, factors)) / len(observations)
        loss = sum(math.log(variance * f) for f in factors)
        if best is None or loss < best[0]:
            best = (loss, math.sqrt(variance), exponent)
    _, scale, exponent = best
    z = [change / (scale * math.sqrt(steps * (p ** (-2 * exponent) * (1 - 2 * p) + sum(q ** (2 - 2 * exponent) for q in field))))
         for change, p, field, steps in observations]
    return {"scale": round(scale, 6), "exponent": exponent, "observations": len(observations), "df": fit_df(z)}


def fit_df(z: list[float]) -> int:
    """Student-t degrees of freedom for unit-variance residuals, by likelihood."""
    def loglik(df: int) -> float:
        s2 = (df - 2) / df
        constant = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi * s2)
        return sum(constant - (df + 1) / 2 * math.log1p(x * x / s2 / df) for x in z)
    return max((3, 4, 5, 6, 8, 10, 15, 30, 100), key=loglik)


def fit(years: list[str]) -> dict:
    drift, final = [], []
    for year in years:
        polls, actual = weekly_polls(year)
        for week in sorted(polls, reverse=True):
            if week - DRIFT_LAG in polls:
                drift += changes(polls[week], polls[week - DRIFT_LAG], DRIFT_LAG)
        final += changes(polls[min(polls)], actual, 1)
    return {"drift": fit_block(drift), "finalError": fit_block(final)}


def build_config() -> dict:
    years = sorted(REQUIRED)
    return {"schemaVersion": 1,
            "model": "log-share random walk plus final poll error; sd = scale * share^-exponent; share among candidates",
            "units": {"drift": "per week", "finalError": "once"},
            "shareFloor": SHARE_FLOOR, "driftLagWeeks": DRIFT_LAG,
            "pooled": fit(years), "elections": {year: fit([year]) for year in years}}


def coverage(year: str, params: dict, final_only: bool = False, draws: int = 4000) -> dict:
    """Count actual results inside the simulated central ranges.

    Runs HORIZON weeks of drift plus the final error from the poll average about
    HORIZON weeks out, or with ``final_only`` the final error alone from the last
    week of polls.
    """
    polls, actual = weekly_polls(year)
    start_week = min(polls) if final_only else min(polls, key=lambda w: (abs(w - HORIZON), -w))
    if final_only:
        params = {**params, "drift": {"scale": 0.0, "exponent": 0.0}}
    start = polls[start_week]
    truth = _normalise({k: actual[k] for k in start})
    weekly = [{**start, "abstention": 0.0, "other": 0.0}] * (1 if final_only else HORIZON)
    simulated = [apply_noise(weekly, params, seed)[1] for seed in range(draws)]
    inside = {50: 0, 90: 0}
    for name, value in truth.items():
        values = sorted(s[name] for s in simulated)
        for level in inside:
            tail = (1 - level / 100) / 2
            inside[level] += values[int(tail * (draws - 1))] <= value <= values[int((1 - tail) * (draws - 1))]
    return {"startWeek": start_week, "candidates": len(truth), "inside50": inside[50], "inside90": inside[90]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=CONFIG)
    args = parser.parse_args()
    config = build_config()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(config, indent=2) + "\n")
    print(f"Wrote {args.output}")
    print(json.dumps({"pooled": config["pooled"], **config["elections"]}, indent=2))
    elections = config["elections"]
    for year in elections:
        other = next(y for y in elections if y != year)
        for label, params in (("own", elections[year]), ("other", elections[other]), ("pooled", config["pooled"])):
            for final_only in (False, True):
                c = coverage(year, params, final_only)
                n = c["candidates"]
                kind = "final error only" if final_only else "drift + final error"
                print(f"{year} fitted on {label:6s} from week -{c['startWeek']:<2} ({kind}): "
                      f"50% range {c['inside50']}/{n}, 90% range {c['inside90']}/{n}")


if __name__ == "__main__":
    main()
