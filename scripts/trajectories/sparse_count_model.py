"""Small Bayesian weekly Poisson regression; no optional numerical dependencies.

Slopes have an explicit finite, Gaussian-shaped shrinkage prior. Conditional on
each slope vector the baseline rate has a conjugate Gamma posterior, so both
fitting and one-step prediction integrate uncertainty exactly for this finite
model. This is not a Laplace approximation to a continuous Gaussian posterior.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import math
import random
from typing import Sequence


FEATURES = ("calendar", "recent_own", "previous_other")
MODEL_FEATURES = {
    "baseline": (),
    "calendar_only": ("calendar",),
    "option1": FEATURES,
}
SLOPE_GRID = tuple(i / 4 for i in range(-4, 5))
PRIOR_SD = 0.35


def _counts(values: Sequence[int]) -> None:
    if any(type(n) is not int or n < 0 for n in values):
        raise ValueError("Counts must be non-negative integers")


def weekly_features(own: Sequence[int], other: Sequence[int], week: int,
                    *, window_weeks: int = 20) -> dict[str, float]:
    """Use strictly earlier weeks; calendar scaling is fixed by the study window.

    Week zero is a conditioning observation, never a regression training target.
    Missing pre-window history is not fabricated as zero. Recent history uses up
    to four available preceding weeks, with no centering fitted on future data.
    """
    if type(week) is not int or week < 1 or week > len(own) or week > len(other):
        raise ValueError("A prediction requires at least one preceding week")
    if type(window_weeks) is not int or window_weeks < 2 or week >= window_weeks:
        raise ValueError("Prediction lies outside the declared campaign window")
    _counts(own[:week])
    _counts(other[:week])
    recent = own[max(0, week - 4):week]
    return {
        "calendar": (week - (window_weeks - 1) / 2) / (window_weeks / 2),
        "recent_own": math.log1p(sum(recent) / len(recent)),
        "previous_other": math.log1p(other[week - 1]),
    }


@dataclass(frozen=True)
class RateComponent:
    coefficients: tuple[float, ...]
    probability: float
    shape: float
    rate: float


@dataclass(frozen=True)
class DrawnCountModel:
    feature_names: tuple[str, ...]
    coefficients: tuple[float, ...]
    baseline_rate: float

    def mean(self, features: dict[str, float]) -> float:
        eta = sum(b * features[k] for k, b in zip(self.feature_names, self.coefficients))
        value = self.baseline_rate * math.exp(eta)
        if not math.isfinite(value) or value < 0:
            raise ValueError("Non-finite simulated count intensity")
        return value


@dataclass(frozen=True)
class CountPosterior:
    feature_names: tuple[str, ...]
    components: tuple[RateComponent, ...]
    observations: int
    total_events: int
    prior_sd: float

    def predictive_pmf(self, features: dict[str, float], *, limit: int = 512) -> list[float]:
        """Gamma-Poisson mixtures at one-week exposure; retain the tail check."""
        if type(limit) is not int or limit < 1:
            raise ValueError("Predictive support must be positive")
        values = [0.0] * limit
        for component in self.components:
            eta = sum(b * features[k] for k, b in zip(self.feature_names, component.coefficients))
            multiplier = math.exp(eta)
            p = component.rate / (component.rate + multiplier)
            mass = math.exp(component.shape * math.log(p))
            values[0] += component.probability * mass
            for n in range(1, limit):
                mass *= (component.shape + n - 1) / n * (1 - p)
                values[n] += component.probability * mass
        if sum(values) < 1 - 1e-10:
            raise ValueError("Predictive support truncates material probability mass")
        return values

    def predictive_mean(self, features: dict[str, float]) -> float:
        return sum(c.probability * c.shape / c.rate * math.exp(sum(
            b * features[k] for k, b in zip(self.feature_names, c.coefficients)))
                   for c in self.components)

    def sample_parameters(self, rng: random.Random) -> DrawnCountModel:
        component = rng.choices(self.components, [c.probability for c in self.components])[0]
        return DrawnCountModel(self.feature_names, component.coefficients,
                               rng.gammavariate(component.shape, 1 / component.rate))

    def summary(self) -> dict:
        slopes = {}
        for j, name in enumerate(self.feature_names):
            marginal = {}
            for c in self.components:
                marginal[c.coefficients[j]] = marginal.get(c.coefficients[j], 0.) + c.probability
            slopes[name] = {
                "posteriorMean": sum(b * p for b, p in marginal.items()),
                "probabilityPositive": sum(p for b, p in marginal.items() if b > 0),
                "probabilityZero": marginal.get(0., 0.),
                "probabilityNegative": sum(p for b, p in marginal.items() if b < 0),
                "boundaryMass": marginal[min(marginal)] + marginal[max(marginal)],
            }
        return {"trainingTargets": self.observations, "trainingEvents": self.total_events,
                "features": list(self.feature_names), "slopePriorScale": self.prior_sd,
                "posteriorGridComponents": len(self.components), "slopes": slopes}


def fit_count_model(targets: Sequence[int], features: Sequence[dict[str, float]], *,
                    model: str = "option1", prior_sd: float = PRIOR_SD,
                    slope_grid: Sequence[float] = SLOPE_GRID) -> CountPosterior:
    if model not in MODEL_FEATURES:
        raise ValueError("Unknown count model")
    if not targets or len(targets) != len(features):
        raise ValueError("Non-empty aligned targets/features are required")
    _counts(targets)
    if not math.isfinite(prior_sd) or prior_sd <= 0:
        raise ValueError("Slope prior scale must be positive and finite")
    grid = tuple(slope_grid)
    if not grid or len(set(grid)) != len(grid) or any(not math.isfinite(b) for b in grid):
        raise ValueError("Slope grid must be finite, non-empty and unique")
    names = MODEL_FEATURES[model]
    if any(not math.isfinite(row[k]) for row in features for k in names):
        raise ValueError("Features must be finite")
    shape = sum(targets) + 0.5
    candidates = []
    for slopes in product(grid, repeat=len(names)):
        eta = [sum(b * row[k] for k, b in zip(names, slopes)) for row in features]
        rate = sum(math.exp(v) for v in eta)
        # Common Gamma/factorial constants cancel across slope configurations.
        log_weight = (sum(y * v for y, v in zip(targets, eta)) - shape * math.log(rate)
                      - sum((b / prior_sd) ** 2 / 2 for b in slopes))
        candidates.append((slopes, rate, log_weight))
    largest = max(c[2] for c in candidates)
    normalizer = sum(math.exp(c[2] - largest) for c in candidates)
    components = tuple(RateComponent(b, math.exp(w - largest) / normalizer, shape, rate)
                       for b, rate, w in candidates)
    return CountPosterior(names, components, len(targets), sum(targets), prior_sd)


def fit_prefix(own: Sequence[int], other: Sequence[int], cutoff: int, *,
               model: str = "option1", prior_sd: float = PRIOR_SD) -> CountPosterior:
    """Weeks [1, cutoff) are likelihood targets; week zero seeds lag features."""
    if type(cutoff) is not int or cutoff < 2 or cutoff > min(len(own), len(other)):
        raise ValueError("Invalid training cutoff")
    return fit_count_model(own[1:cutoff], [weekly_features(own, other, w)
                           for w in range(1, cutoff)], model=model, prior_sd=prior_sd)
