"""Explicit assumptions for a conditional 2027 first-round scenario."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
import random
from typing import Mapping, Sequence

from scripts.trajectories.campaign_options import campaign_options
from scripts.trajectories.ontology import (
    CandidateStatus, CampaignState, build_event, generated_occurrence_id, generation_key_for_slot,
)

POLICY_VERSION = "fr-2027-conditional-v6"


@dataclass(frozen=True)
class ExitAssumptions:
    """ASSUMPTION TABLE for candidates leaving the race. Judgment, not estimated.

    Anchors: in the last 17 weeks, 2017 saw Jadot withdraw (and Bayrou rally without running),
    2022 saw Taubira withdraw, and no leading candidate dropped out. Each active candidate gets
    one draw per campaign, independent of the event-type draw. The probability depends on the
    candidate's share of the baseline vote among candidates (abstention and other excluded).
    """

    # (minimum share among candidates, probability of withdrawing during the campaign)
    withdrawal_by_share: tuple[tuple[float, float], ...] = (
        (0.10, 0.002),  # leading candidates: near zero
        (0.05, 0.02),   # middle
        (0.00, 0.08),   # minor
    )
    overrides: Mapping[str, float] = field(default_factory=dict)  # candidate id -> probability
    max_withdrawals: int = 2       # per campaign
    min_active: int = 3            # never go below this many candidates
    quiet_final_weeks: int = 2     # nobody leaves this close to the first round
    # (ballot slot, successor, probability): the party replaces its candidate. The slot id and its
    # vote share are kept, so the successor inherits the whole share.
    replacements: tuple[tuple[str, str, float], ...] = ()


@dataclass(frozen=True)
class CampaignCalendar:
    """Everything that is specific to one election; pass another one to run_coupled_demo."""

    start_date: str                # Monday of week 0
    first_round_date: str
    weeks: int
    debate_weeks: frozenset[int]   # zero-based; each one always holds a debate
    exits: ExitAssumptions = field(default_factory=ExitAssumptions)
    contest_id: str = "fr-presidential-2027"
    path_prefix: str = "fr-2027"

    def __post_init__(self) -> None:
        if date.fromisoformat(self.first_round_date) < date.fromisoformat(self.start_date):
            raise ValueError("first round must not precede the calendar start")
        if type(self.weeks) is not int or self.weeks < 1 or set(self.debate_weeks) - set(range(self.weeks)):
            raise ValueError("debate weeks must fall inside a positive number of weeks")


CALENDAR_2027 = CampaignCalendar(
    start_date="2026-12-21", first_round_date="2027-04-18", weeks=17,
    debate_weeks=frozenset({4, 8, 12, 15}),
    exits=ExitAssumptions(replacements=(("le-pen", "bardella", 0.03),)),
)
START_DATE = CALENDAR_2027.start_date
FIRST_ROUND_DATE = CALENDAR_2027.first_round_date
WEEKS = CALENDAR_2027.weeks
REPLACEMENT_CLAIM_PREFIX = "ticket-replacement"
INTENSITY_WEIGHTS = (("zero", 0.05), ("ordinary", 0.75), ("high", 0.17), ("extreme", 0.03))
# Cap on the share of untargeted context events (no actors or targets) among all applied events.
# Set just above the pooled 2017 share: 26 of 49 accepted annotations (0.53) were context:* types.
# The share drifts across the window (0.76 in weeks 0-9, 0.41 in weeks 10-19), and the 2022 file
# has no context categories, so this is a ceiling that rarely binds on average, not a calibration.
# Source: data/trajectories/historical/events/benchmark/france-2017-20-week-fitted-parameters.json
# Review: docs/trajectories/context-cap-review-2026-12-18.md (confidence about 55%)
UNTARGETED_CONTEXT_SHARE_CAP = 0.55
# Never drawn from the weekly event-type mix. Withdrawals come from ExitAssumptions instead.
UNSAMPLED_TYPES = frozenset({"primary_candidacy", "primary_result", "candidacy", "non_candidacy",
                             "withdrawal", "withdrawal_with_endorsement"})


def _fraction(seed: int, key: str) -> float:
    return int.from_bytes(sha256(f"{seed}:{key}".encode()).digest()[:8], "big") / 2**64


def draw_exits(seed: int, shares: Mapping[str, float], active: Sequence[str], calendar: CampaignCalendar):
    """Draw, for the whole calendar, who leaves and when.

    Returns (withdrawals, replacements): {candidate: week} and {slot: (successor, week)},
    with weeks counted from the calendar start.
    """
    assumptions = calendar.exits
    total = sum(shares[candidate] for candidate in active)
    last = calendar.weeks - assumptions.quiet_final_weeks

    def week_of(key: str) -> int:
        return int(_fraction(seed, key) * last)

    replaced = {
        slot: (successor, week_of(f"replace-week:{slot}"))
        for slot, successor, probability in assumptions.replacements
        if last > 0 and slot in active and _fraction(seed, f"replace:{slot}") < probability
    }
    drawn = []
    for candidate in sorted(active):
        if candidate in replaced or last <= 0:
            continue
        relative = shares[candidate] / total if total > 0 else 0.0
        probability = assumptions.overrides.get(candidate)
        if probability is None:
            probability = next((p for floor, p in assumptions.withdrawal_by_share if relative >= floor), 0.0)
        if _fraction(seed, f"withdraw:{candidate}") < probability:
            drawn.append((week_of(f"withdraw-week:{candidate}"), _fraction(seed, f"withdraw-order:{candidate}"), candidate))
    limit = max(0, min(assumptions.max_withdrawals, len(active) - assumptions.min_active))
    return {candidate: week for week, _, candidate in sorted(drawn)[:limit]}, replaced


def make_scheduled_events(path_id: str, weeks: int, seed: int, shares: Mapping[str, float],
                          active: Sequence[str], *, week_offset: int = 0,
                          calendar: CampaignCalendar = CALENDAR_2027):
    """Events that happen regardless of the weekly type draw: exits, then debates.

    Returns (events_by_week, exit_weeks, intensities). Week keys are local to the path.
    exit_weeks maps a withdrawn or replaced slot to the week it left, so callers can drop later
    planned events that name it. Exits drawn before week_offset are not replayed: a rolling
    baseline already reflects the roster at its start.
    """
    if type(week_offset) is not int or week_offset < 0:
        raise ValueError("week_offset must be a non-negative integer")
    withdrawals, replaced = draw_exits(seed, shares, active, calendar)
    remaining = set(active)
    by_week: dict[int, tuple] = {}
    exit_weeks: dict[str, int] = {}
    intensities: dict[str, str] = {}

    def event(kind, week, slot, actors, details=None):
        key = generation_key_for_slot(path_id=path_id, week_index=week, slot=slot)
        return build_event(kind, actors=actors, occurrence_id=generated_occurrence_id(key),
                           generation_key=key, week_index=week, details=details)

    for week in range(weeks):
        absolute = week + week_offset
        events = []
        for candidate, exit_week in withdrawals.items():
            if exit_week == absolute:
                events.append(event("withdrawal", week, f"hazard-withdrawal:{candidate}", (candidate,)))
                remaining.discard(candidate)
                exit_weeks[candidate] = week
        for slot, (successor, exit_week) in replaced.items():
            if exit_week == absolute:
                item = event("statement", week, f"replacement:{slot}", (slot,), {
                    "claim_id": f"{REPLACEMENT_CLAIM_PREFIX}-{slot}-{successor}",
                    "statement_kind": "other", "position": successor,
                })
                events.append(item)
                intensities[item.occurrence_id] = "zero"
                exit_weeks[slot] = week
        if absolute in calendar.debate_weeks and len(remaining) >= 2:
            participants = sorted(sorted(remaining), key=lambda c: _fraction(seed, f"debate:{absolute}:{c}"))[:6]
            events.append(event("debate", week, "scheduled-debate", participants,
                                {"debate_id": f"scenario-debate-{absolute}", "format": "multi-candidate debate"}))
        by_week[week] = tuple(events)
    return by_week, exit_weeks, intensities


def make_options(path_id: str, seed: int, *, contest_id: str = CALENDAR_2027.contest_id):
    def options(state: CampaignState, shares: Mapping[str, float], week: int):
        active = {c for c in state.candidates if state.status(c) == CandidateStatus.ACTIVE}

        def details(kind, actors, targets, index):
            if kind == "campaign_visit":
                cities = ("lyon", "lille", "marseille", "nantes", "toulouse", "bordeaux", "strasbourg")
                city = cities[int(_fraction(seed, f"city:{index}:{actors[0]}") * len(cities))]
                return {"visit_id": f"visit-{actors[0]}-{index}", "location_id": city}
            if kind == "proposal":
                areas = ("housing", "education", "health", "transport", "budget", "employment")
                area = areas[int(_fraction(seed, f"area:{index}:{actors[0]}") * len(areas))]
                return {"proposal_id": f"proposal-{actors[0]}-{index}",
                        "policy_area_id": area, "summary": f"Scenario proposal on {area}"}
            if kind == "statement":
                return {"claim_id": f"claim-{actors[0]}-{index}", "statement_kind": "policy_position",
                        "policy_area_id": "public-policy"}
            return None

        offered = campaign_options(
            state, week, path_id=path_id, contest_id=contest_id,
            primary_contest_id="scenario-primary", details=details, solo_interviews=True,
        )
        # A withdrawn or standby candidate cannot act or be targeted. The ontology's endorse()
        # allows post-withdrawal endorsements in general; this scenario does not.
        return [event for event in offered
                if str(event.event_type) not in UNSAMPLED_TYPES
                and set(event.actors + event.targets) <= active]
    return options


def make_selector(options):
    def select(_state, _kind, choices: Sequence, rng: random.Random):
        # The options callback supplies the current shares to the selector.
        shares = options.current_shares
        weights = [0.5 + 0.5 * len(choices) * max(0.0, shares.get(event.actors[0], 0.0))
                   if event.actors else 1.0 for event in choices]
        return rng.choices(choices, weights=weights, k=1)[0]
    return select


def with_selection_shares(options, fixed_shares=None):
    """fixed_shares: weight actor selection by these shares throughout, so the event path does not depend on persuasion."""
    def wrapped(state, shares, week):
        wrapped.current_shares = shares if fixed_shares is None else fixed_shares
        return options(state, shares, week)
    wrapped.current_shares = {}
    return wrapped


def make_intensity_policy(seed: int):
    def intensity(event):
        value = _fraction(seed, f"intensity:{event.occurrence_id}")
        cumulative = 0.0
        for level, weight in INTENSITY_WEIGHTS:
            cumulative += weight
            if value < cumulative:
                return level
        return "extreme"
    return intensity


