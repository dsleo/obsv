"""Load attributed campaign files and score poll and forecast baselines.

This scores poll persistence, archived terminal-winner forecasts, and first-round
share interval coverage/median error. It is not a causal event-impact evaluation.
The upstream archive harmonizes poll hypotheses; we preserve its provenance and
match poll pairs by pollster and exact tested candidate set.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
import math
from pathlib import Path
from statistics import mean
from typing import Any


@dataclass(frozen=True, slots=True)
class Poll:
    field_date: date
    pollster: str
    shares: dict[str, float]  # expressed shares, 0..1

    @property
    def candidate_set(self) -> tuple[str, ...]:
        return tuple(sorted(self.shares))


@dataclass(frozen=True, slots=True)
class HistoricalCampaign:
    year: int
    first_round_date: date
    polls: tuple[Poll, ...]
    events: tuple[dict[str, Any], ...]
    winner_forecasts: tuple[tuple[date, dict[str, float]], ...]
    first_round_forecasts: tuple[tuple[date, dict[str, tuple[float, float, float]]], ...]
    first_round_results: dict[str, float]
    second_round_results: dict[str, float]
    source_url: str
    license: str


@dataclass(frozen=True, slots=True)
class PersistenceReport:
    year: int
    pair_count: int
    candidate_observations: int
    mean_gap_days: float
    persistence_level_mae: float
    persistence_change_mae: float


@dataclass(frozen=True, slots=True)
class TerminalForecastReport:
    year: int
    episode_winner: str
    snapshot_count: int
    mean_brier: float
    mean_log_loss: float | None
    latest_date: date
    latest_winner_probability: float
    latest_brier: float
    latest_log_loss: float | None
    snapshots_are_independent: bool = False


@dataclass(frozen=True, slots=True)
class FirstRoundForecastReport:
    year: int
    snapshot_count: int
    mean_ballot_coverage: float
    mean_interval_coverage: float
    mean_median_mae_percentage_points: float
    latest_date: date
    latest_candidate_count: int
    latest_ballot_coverage: float
    latest_interval_coverage: float
    latest_median_mae_percentage_points: float
    snapshots_are_independent: bool = False


def load_campaign(path: str | Path) -> HistoricalCampaign:
    """Load D'après les sondages `prevision-YYYY.json` campaign format."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    year = int(raw["annee"])
    polls: list[Poll] = []
    for row in raw.get("sondages", []):
        raw_shares = row.get("s")
        if not isinstance(raw_shares, dict) or not raw_shares:
            continue
        values = {str(name): float(value) for name, value in raw_shares.items()}
        if any(not math.isfinite(value) or value < 0 for value in values.values()):
            continue
        total = sum(values.values())
        if total <= 0:
            continue
        # Published values are percent expressed vote. Normalize rounding to simplex.
        shares = {name: value / total for name, value in values.items()}
        polls.append(Poll(date.fromisoformat(row["d"]), str(row.get("i", "unknown")), shares))

    result = raw.get("resultats", {}).get("premier_tour", {})
    results = _normalise_shares(result)
    second_results = _normalise_shares(raw.get("resultats", {}).get("second_tour", {}))
    forecasts: list[tuple[date, dict[str, float]]] = []
    first_round_forecasts: list[tuple[date, dict[str, tuple[float, float, float]]]] = []
    for row in raw.get("timeline", []):
        probabilities = row.get("victoire")
        if isinstance(probabilities, dict) and probabilities:
            normalized = _normalise_shares(probabilities)
            if normalized:
                forecasts.append((date.fromisoformat(row["date"]), normalized))
        raw_intervals = row.get("premier_tour")
        intervals: dict[str, tuple[float, float, float]] = {}
        if isinstance(raw_intervals, dict):
            for candidate, raw_interval in raw_intervals.items():
                if not isinstance(raw_interval, list) or len(raw_interval) != 3:
                    continue
                low, median, high = (float(value) for value in raw_interval)
                if (all(math.isfinite(value) for value in (low, median, high))
                        and 0 <= low <= median <= high <= 100):
                    intervals[str(candidate)] = (low, median, high)
        if intervals:
            first_round_forecasts.append((date.fromisoformat(row["date"]), intervals))
    return HistoricalCampaign(
        year=year,
        first_round_date=date.fromisoformat(raw["date_premier_tour"]),
        polls=tuple(sorted(polls, key=lambda poll: poll.field_date)),
        events=tuple(raw.get("evenements", [])),
        winner_forecasts=tuple(sorted(forecasts, key=lambda item: item[0])),
        first_round_forecasts=tuple(sorted(first_round_forecasts, key=lambda item: item[0])),
        first_round_results=results,
        second_round_results=second_results,
        source_url=str(raw.get("source", "")),
        license=str(raw.get("licence", "")),
    )


def _normalise_shares(raw_shares: object) -> dict[str, float]:
    if not isinstance(raw_shares, dict) or not raw_shares:
        return {}
    values = {str(name): float(value) for name, value in raw_shares.items()}
    if any(not math.isfinite(value) or value < 0 for value in values.values()):
        return {}
    total = sum(values.values())
    if total <= 0:
        return {}
    return {name: value / total for name, value in values.items()}


def terminal_forecast_report(campaign: HistoricalCampaign) -> TerminalForecastReport:
    """Score archived, frozen weekly win-probability snapshots vs final winner.

    This scores D'après les sondages' historical forecasts as an episode-level
    example. Repeated weekly snapshots from one election are not independent
    elections and are not used here as independent training rows.
    """
    if not campaign.winner_forecasts:
        raise ValueError(f"no winner-probability forecasts for {campaign.year}")
    if not campaign.second_round_results:
        raise ValueError(f"no second-round result for {campaign.year}")
    winner = max(campaign.second_round_results, key=campaign.second_round_results.get)
    candidate_universe = set(campaign.second_round_results)
    for _, probabilities in campaign.winner_forecasts:
        candidate_universe.update(probabilities)

    briers: list[float] = []
    log_losses: list[float | None] = []
    for _, probabilities in campaign.winner_forecasts:
        winner_probability = probabilities.get(winner, 0.0)
        briers.append(sum(
            (probabilities.get(candidate, 0.0) - float(candidate == winner)) ** 2
            for candidate in candidate_universe
        ))
        log_losses.append(-math.log(winner_probability) if winner_probability > 0 else None)

    latest_date, latest_probabilities = campaign.winner_forecasts[-1]
    latest_winner_probability = latest_probabilities.get(winner, 0.0)
    return TerminalForecastReport(
        year=campaign.year,
        episode_winner=winner,
        snapshot_count=len(campaign.winner_forecasts),
        mean_brier=mean(briers),
        mean_log_loss=(mean(value for value in log_losses if value is not None)
                       if all(value is not None for value in log_losses) else None),
        latest_date=latest_date,
        latest_winner_probability=latest_winner_probability,
        latest_brier=briers[-1],
        latest_log_loss=log_losses[-1],
    )


def first_round_forecast_report(campaign: HistoricalCampaign) -> FirstRoundForecastReport:
    """Score archived first-round share intervals and medians against results.

    Intervals are evaluated directly for coverage; no distribution is imputed
    from their low/median/high summaries, so this report does not call CRPS.
    Candidates absent from the final official lineup are excluded from each
    snapshot's interval and MAE scores. The separate ballot-coverage metric is
    represented-candidate count divided by final-ballot count, averaged over all
    source snapshots. Weekly snapshots are repeated forecasts in one episode.
    """
    if not campaign.first_round_forecasts:
        raise ValueError(f"no first-round share forecasts for {campaign.year}")
    if not campaign.first_round_results:
        raise ValueError(f"no first-round results for {campaign.year}")
    scored: list[tuple[date, int, float, float]] = []
    ballot_coverages: list[float] = []
    for snapshot_date, intervals in campaign.first_round_forecasts:
        common = set(intervals) & set(campaign.first_round_results)
        ballot_coverages.append(len(common) / len(campaign.first_round_results))
        if not common:
            continue
        covered = 0
        absolute_errors: list[float] = []
        for candidate in common:
            low, median, high = intervals[candidate]
            actual = campaign.first_round_results[candidate] * 100
            covered += int(low <= actual <= high)
            absolute_errors.append(abs(median - actual))
        scored.append((snapshot_date, len(common), covered / len(common), mean(absolute_errors)))
    if not scored:
        raise ValueError(f"no forecast candidates match first-round results for {campaign.year}")
    latest = scored[-1]
    return FirstRoundForecastReport(
        year=campaign.year,
        snapshot_count=len(scored),
        mean_ballot_coverage=mean(ballot_coverages),
        mean_interval_coverage=mean(row[2] for row in scored),
        mean_median_mae_percentage_points=mean(row[3] for row in scored),
        latest_date=latest[0],
        latest_candidate_count=latest[1],
        latest_ballot_coverage=latest[1] / len(campaign.first_round_results),
        latest_interval_coverage=latest[2],
        latest_median_mae_percentage_points=latest[3],
    )


def persistence_report(campaign: HistoricalCampaign, *, min_gap_days: int = 3,
                       max_gap_days: int = 35) -> PersistenceReport:
    """Score zero-change forecasts on successive same-pollster, same-lineup polls.

    For each eligible pair, the persistence forecast for the later poll is the
    earlier poll's shares. This measures poll-to-poll predictability, including
    poll noise; it is not an estimate of latent voter movement or event causality.
    """
    if min_gap_days < 0 or max_gap_days < min_gap_days:
        raise ValueError("invalid poll-pair date gap")
    groups: dict[tuple[str, tuple[str, ...]], list[Poll]] = {}
    for poll in campaign.polls:
        groups.setdefault((poll.pollster, poll.candidate_set), []).append(poll)

    errors: list[float] = []
    change_errors: list[float] = []
    gaps: list[int] = []
    for group in groups.values():
        group.sort(key=lambda poll: poll.field_date)
        for earlier, later in zip(group, group[1:]):
            gap = (later.field_date - earlier.field_date).days
            if gap < min_gap_days or gap > max_gap_days:
                continue
            for candidate in earlier.candidate_set:
                observed = later.shares[candidate]
                predicted = earlier.shares[candidate]
                errors.append(abs(observed - predicted))
                change_errors.append(abs((observed - predicted) - 0.0))
            gaps.append(gap)
    if not gaps:
        raise ValueError(f"no same-pollster, same-lineup poll pairs for {campaign.year}")
    return PersistenceReport(
        year=campaign.year,
        pair_count=len(gaps),
        candidate_observations=len(errors),
        mean_gap_days=mean(gaps),
        persistence_level_mae=mean(errors),
        persistence_change_mae=mean(change_errors),
    )


def summarize_campaign(campaign: HistoricalCampaign) -> dict[str, Any]:
    report = persistence_report(campaign)
    terminal = terminal_forecast_report(campaign)
    first_round = first_round_forecast_report(campaign)
    return {
        "year": campaign.year,
        "source": campaign.source_url,
        "license": campaign.license,
        "pollCount": len(campaign.polls),
        "eventCount": len(campaign.events),
        "firstRoundDate": campaign.first_round_date.isoformat(),
        "terminalForecasts": {
            "source": "D'après les sondages weekly timeline (`victoire` probabilities)",
            "episodeWinner": terminal.episode_winner,
            "snapshotCount": terminal.snapshot_count,
            "snapshotsAreIndependent": terminal.snapshots_are_independent,
            "meanBrier": terminal.mean_brier,
            "meanLogLoss": terminal.mean_log_loss,
            "latestDate": terminal.latest_date.isoformat(),
            "latestWinnerProbability": terminal.latest_winner_probability,
            "latestBrier": terminal.latest_brier,
            "latestLogLoss": terminal.latest_log_loss,
            "interpretation": "Repeated frozen weekly forecasts scored against one terminal result within each election episode; not independent election samples.",
        },
        "firstRoundForecasts": {
            "source": "D'après les sondages weekly timeline (`premier_tour` low/median/high percentages)",
            "snapshotCount": first_round.snapshot_count,
            "snapshotsAreIndependent": first_round.snapshots_are_independent,
            "meanFinalBallotCandidateCoverage": first_round.mean_ballot_coverage,
            "meanIntervalCoverage": first_round.mean_interval_coverage,
            "meanMedianMAEPercentagePoints": first_round.mean_median_mae_percentage_points,
            "latestDate": first_round.latest_date.isoformat(),
            "latestCandidateCount": first_round.latest_candidate_count,
            "finalBallotCandidateCount": len(campaign.first_round_results),
            "latestBallotCoverage": first_round.latest_ballot_coverage,
            "latestIntervalCoverage": first_round.latest_interval_coverage,
            "latestMedianMAEPercentagePoints": first_round.latest_median_mae_percentage_points,
            "interpretation": "Average over forecast snapshots and only the final-ballot candidates present in each snapshot; direct interval coverage and median absolute error, not CRPS.",
        },
        "persistenceBaseline": {
            "pairCount": report.pair_count,
            "candidateObservations": report.candidate_observations,
            "meanGapDays": report.mean_gap_days,
            "levelMAEShare": report.persistence_level_mae,
            "levelMAEPercentagePoints": 100 * report.persistence_level_mae,
            "changeMAEShare": report.persistence_change_mae,
            "changeMAEPercentagePoints": 100 * report.persistence_change_mae,
            "interpretation": "Poll-to-poll baseline including measurement noise; not latent opinion accuracy or causal event effect.",
        },
    }
