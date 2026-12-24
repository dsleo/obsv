"""Score poll persistence and archived weekly forecasts for the historical pilot."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.trajectories.historical import (
    load_campaign,
    summarize_campaign,
)


ROOT = Path(__file__).resolve().parents[2]
HISTORICAL = ROOT / "data/trajectories/historical"


def build_report() -> dict[str, object]:
    campaigns = [load_campaign(HISTORICAL / f"prevision-{year}.json") for year in (2017, 2022)]
    return {
        "schemaVersion": 1,
        "method": "same-pollster poll persistence, terminal winner Brier/log score, and first-round interval coverage/median MAE",
        "campaigns": [summarize_campaign(campaign) for campaign in campaigns],
    }


def main() -> None:
    output = build_report()
    path = HISTORICAL / "pilot-report.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for campaign in output["campaigns"]:
        base = campaign["persistenceBaseline"]
        print(
            f"{campaign['year']}: {campaign['pollCount']} polls, {campaign['eventCount']} events; "
            f"{base['pairCount']} matched pairs, {base['candidateObservations']} candidate observations, "
            f"persistence MAE={base['levelMAEPercentagePoints']:.2f} pp, mean gap={base['meanGapDays']:.1f} days"
        )
        terminal = campaign["terminalForecasts"]
        print(
            f"  archived weekly forecasts: {terminal['snapshotCount']} snapshots in one election episode; "
            f"winner={terminal['episodeWinner']}, mean Brier={terminal['meanBrier']:.3f}, "
            f"mean log loss={terminal['meanLogLoss'] if terminal['meanLogLoss'] is not None else 'unbounded'}"
        )
        first_round = campaign["firstRoundForecasts"]
        print(
            f"  first-round share forecasts: mean ballot candidate coverage={first_round['meanFinalBallotCandidateCoverage']:.1%}, "
            f"mean interval coverage={first_round['meanIntervalCoverage']:.1%}, "
            f"median MAE={first_round['meanMedianMAEPercentagePoints']:.2f} pp; "
            f"latest={first_round['latestDate']} coverage={first_round['latestIntervalCoverage']:.1%}, "
            f"MAE={first_round['latestMedianMAEPercentagePoints']:.2f} pp, "
            f"{first_round['latestCandidateCount']}/{first_round['finalBallotCandidateCount']} candidates"
        )
    print(f"Wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
