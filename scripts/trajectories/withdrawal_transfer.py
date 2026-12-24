"""Where a withdrawn candidate's voters go.

Each remaining candidate gets voters in proportion to its share times
exp(-left-right distance / scale); a fixed part stops expressing a vote. The
two numbers are fitted to the published second-choice table in
configs/trajectories/withdrawal-transfer.json (Ipsos/Cevipof, March 2022).

    python3 -m scripts.trajectories.withdrawal_transfer   # prints the fit
"""
from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
from statistics import fmean

SOURCE = Path(__file__).resolve().parents[2] / "configs/trajectories/withdrawal-transfer.json"


def split(shares: dict, departing: str, active, positions: dict, scale: float) -> dict[str, float]:
    """Fractions of the departing candidate's expressed second choices, by remaining candidate."""
    weight = {c: shares[c] * math.exp(-abs(positions[c] - positions[departing]) / scale)
              for c in active if c in positions and c != departing}
    total = sum(weight.values())
    if total <= 0:
        raise ValueError(f"No candidate can receive the voters of {departing}")
    return {c: w / total for c, w in weight.items()}


def observed() -> tuple[dict, dict, dict]:
    """The table under candidate ids: intentions, rows among candidates, part not expressed per row."""
    from scripts.trajectories.backtest_ensemble import slug  # imported late: it imports the ensemble

    data = json.loads(SOURCE.read_text())
    ids = [slug(n) for n in data["columns"][:-1]]
    shares = dict(zip(ids, data["intentions"]))
    rows, silent = {}, {}
    for name, values in data["secondChoice"].items():
        expressed = sum(values[:-1])
        rows[slug(name)] = {c: v / expressed for c, v in zip(ids, values) if c != slug(name)}
        silent[slug(name)] = values[-1] / sum(values)
    return shares, rows, silent


def mean_gap(scale: float) -> float:
    """Average absolute gap, as a fraction, between the rule and the table (scale=inf: ideology ignored)."""
    from scripts.trajectories.backtest_ensemble import POSITIONS, slug

    shares, rows, _ = observed()
    positions = {slug(n): p for n, p in POSITIONS["2022"].items()}
    return fmean(abs(split(shares, i, shares, positions, scale)[j] - value)
                 for i, row in rows.items() for j, value in row.items())


@lru_cache(maxsize=1)
def fit() -> dict:
    scale = min((i / 100 for i in range(10, 501)), key=mean_gap)
    return {"scale": scale, "nonExpressed": fmean(observed()[2].values()),
            "meanGap": mean_gap(scale), "meanGapProportional": mean_gap(math.inf)}


def row(shares: dict, departing: str, active, positions: dict) -> dict[str, float]:
    """One full withdrawal row over every choice, as apply_withdrawal expects it."""
    result, fitted = dict.fromkeys(shares, 0.0), fit()
    for candidate, fraction in split(shares, departing, active, positions, fitted["scale"]).items():
        result[candidate] = fraction * (1 - fitted["nonExpressed"])
    result["abstention"] = 1 - sum(result.values())
    return result


def published(shares: dict, positions: dict) -> dict:
    """The rule applied to one election's starting shares, for the page."""
    active = [c for c in positions if shares.get(c, 0) > 0]
    data = json.loads(SOURCE.read_text())
    return {"source": data["source"], **{k: round(v, 4) for k, v in fit().items()},
            "rows": {c: {k: round(v, 4) for k, v in row(shares, c, active, positions).items() if v > 0}
                     for c in sorted(active, key=lambda c: -shares[c])}}


if __name__ == "__main__":
    print(json.dumps(fit(), indent=2))
