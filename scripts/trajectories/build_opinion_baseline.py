"""Build a registered-voter 2027 baseline from an explicit polling scenario."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any, Mapping

from scripts.trajectories.opinion_baseline import from_valid_vote_poll


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROSTER = ROOT / "data/trajectories/impact-library/choice-universe-2027-working-v1.json"


def build_baseline(data: Mapping[str, Any], roster: Mapping[str, Any]) -> dict[str, object]:
    if data.get("schemaVersion") != 1 or roster.get("schemaVersion") != 1:
        raise ValueError("unsupported baseline or choice-universe schemaVersion")
    candidates = roster.get("candidateIds")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("working choice universe must have candidateIds")
    active = data.get("activeCandidates")
    inactive = data.get("inactiveCandidates", [])
    if not isinstance(active, list) or not isinstance(inactive, list):
        raise ValueError("activeCandidates and inactiveCandidates must be lists")
    if set(active) | set(inactive) != set(candidates):
        raise ValueError("active and inactive candidates must partition the frozen roster")
    for field in ("validOther", "registeredValidIntention", "registeredAbstention"):
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{field} must be supplied as a finite number in [0, 1]")
        if not 0 <= value <= 1:
            raise ValueError(f"{field} must be supplied as a finite number in [0, 1]")
    if not isinstance(data.get("asOf"), str) or not data["asOf"].strip():
        raise ValueError("asOf must be supplied as an ISO date")
    if not isinstance(data.get("validVoteShares"), Mapping):
        raise ValueError("validVoteShares must map every active candidate to its valid-vote share")
    if not isinstance(data.get("validOtherMeaning"), str) or not data["validOtherMeaning"].strip():
        raise ValueError("validOtherMeaning must explain the poll's valid-vote residual")
    baseline = from_valid_vote_poll(
        data.get("validVoteShares", {}),
        valid_other=data.get("validOther"),
        registered_valid_intention=data.get("registeredValidIntention"),
        registered_abstention=data.get("registeredAbstention"),
        active_candidates=active,
        inactive_candidates=inactive,
        choice_universe_version=str(roster["choiceUniverseVersion"]),
        as_of=str(data.get("asOf", "")),
        source_dates=data.get("sourceDates", []),
        field_dates=data.get("fieldDates", []),
        provenance=data.get("provenance", {}),
        valid_other_meaning=str(data.get("validOtherMeaning", "")),
    )
    return baseline.to_dict()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="completed polling and turnout scenario JSON")
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build_baseline(
        json.loads(args.input.read_text(encoding="utf-8")),
        json.loads(args.roster.read_text(encoding="utf-8")),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote registered-voter baseline: {args.output}")


if __name__ == "__main__":
    main()
