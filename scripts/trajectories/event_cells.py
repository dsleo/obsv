"""Apply precomputed, candidate-named event responses to age sub-populations.

The library (``generate-event-cells.ts``) holds, per cell, the one vote transfer
each of 200 synthetic personas makes when it learns of an event. Personas are
grouped by age band; a cell becomes, per band, the fraction of each choice's
voters who move to each other choice, minus the same fraction for neutral control
events (model drift). Fractions apply to any line-up: nothing moves from or to a
candidate who is not standing.

The groups are the "personas" of the coupled simulation's panel, so each
generated event is applied to each age band by the existing pipeline. Each intensity
level has its own wording and its own responses, held to the usual constraint that a
stronger version never moves less than a weaker one. Every response here is synthetic.

OBSV's targeting step (``generate-event-targeting.ts``) names the publics each event
concerns, at any intensity. Their personas react in full, the others by ``OUTSIDE_REACH``.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.monotonic_response import _bounded_isotonic
from scripts.trajectories.persona_panel import PanelResponseUnavailable, PersonaPanel
from scripts.trajectories.policy_2027 import REPLACEMENT_CLAIM_PREFIX

ROOT = Path(__file__).resolve().parents[2]
LIBRARY = ROOT / "configs/trajectories/event-cells-2027-v1.json"
TARGETING = ROOT / "configs/trajectories/event-targeting-2027-v1.json"
# Assumption: how much of their reaction the publics an event does not concern keep. Past campaigns cannot
# tell values apart, because the gain is refitted to whatever is chosen (backtest_events.py).
OUTSIDE_REACH = 0.5
BANDS = (("18-24", 24), ("25-34", 34), ("35-49", 49), ("50-64", 64), ("65+", 200))
LEVELS = ("ordinary", "high", "extreme")
# Size calibration: ordinary cells, with the reach below, against 55 events of 2017 and 2022
# (backtest_events.py) fit 0.65 (0.63 and 0.67 on each election alone), 90% interval 0.32 to 1.06.
GAIN = 0.65
PLACEBO = "placebo"
# Announcements can land badly; which one does is not modelled.
ANNOUNCEMENTS = ("proposal", "statement")
# Assumption: as likely to land badly as well. Past campaigns lean higher (backtest_events.py).
UNPOPULAR_SHARE = 0.5
# Assumption: the k-th story of one kind of context news counts k ** -0.5 as much as the first (a fourth
# counts half). No past data set this strength.
REPEAT_DISCOUNT = 0.5
# Directed support (actor -> target): the event is about whoever receives it.
BENEFICIARY_EVENTS = ("endorsement", "agreement_ratified")
# Assumption: filing an appeal is shown in the campaign but wins or loses no votes.
NO_EFFECT = ("appeal_filed",)


def level_keys(base: str) -> list[str]:
    """The ordinary, high and extreme cell ids of one event."""
    separator = "" if base.endswith("|") else "|"
    return [base] + [f"{base}{separator}{level}" for level in LEVELS[1:]]


def base_key(key: str) -> str:
    """The ordinary cell id of a cell of any intensity."""
    head, _, last = key.rpartition("|")
    return key if last not in LEVELS[1:] else head if "|" in head else f"{head}|"


def wording(library: Path = LIBRARY) -> dict[str, str]:
    """The exact sentence each event type and level showed the personas, with ``{name}`` for the candidate."""
    result = {}
    for key, cell in json.loads(library.read_text())["cells"].items():
        kind, subject, *level = key.split("|")
        if kind.startswith("context:"):
            subject, level = "", [subject] if subject else []
        if kind != PLACEBO and subject in ("attal", ""):
            result[f"{kind}|{level[0] if level else LEVELS[0]}"] = cell["stimulus"].replace("Gabriel Attal", "{name}")
    return result


def band_of(age: float) -> str:
    return next(name for name, top in BANDS if age <= top)


class EventCells:
    """The library, reduced to one net transfer matrix per cell and age band."""

    def __init__(self, path: Path = LIBRARY, targeting: Path | None = TARGETING,
                 outside_reach: float = OUTSIDE_REACH) -> None:
        targets = json.loads(targeting.read_text())["cells"] if targeting and targeting.exists() else {}
        raw = path.read_bytes()
        library = json.loads(raw)
        self.sha256 = sha256(raw).hexdigest()
        personas = library["personas"]
        members: dict[str, list[str]] = defaultdict(list)
        for persona_id, persona in personas.items():
            members[band_of(persona["age"])].append(persona_id)
        self.bands = tuple(name for name, _ in BANDS if name in members)
        self.weights = {b: sum(personas[p]["weight"] for p in members[b]) for b in self.bands}
        self.choices = tuple(next(iter(personas.values()))["state"])
        # Persona-weighted starting shares of each band.
        self.states = {b: {c: sum(personas[p]["weight"] * personas[p]["state"][c] for p in members[b]) / self.weights[b]
                           for c in self.choices} for b in self.bands}
        mass = {b: {c: self.states[b][c] * self.weights[b] for c in self.choices} for b in self.bands}

        def matrix(transfers: dict, reach: dict[str, float]) -> dict[str, dict[tuple[str, str], float]]:
            result: dict[str, dict] = {b: defaultdict(float) for b in self.bands}
            for b in self.bands:
                for persona_id in members[b]:
                    if persona_id not in transfers:
                        continue
                    source, destination, fraction = transfers[persona_id]
                    moved = personas[persona_id]["weight"] * personas[persona_id]["state"][source] * fraction
                    moved *= reach.get(persona_id, 1.0)
                    if source != destination and mass[b][source] > 0:
                        result[b][source, destination] += moved / mass[b][source]
            return result

        placebos = [value["transfers"] for key, value in library["cells"].items() if key.startswith(f"{PLACEBO}|")]
        if not placebos:
            raise ValueError("The event library needs neutral control cells")
        self.concerned = {}  # cell id -> panel profiles of the publics its sentence concerns
        cells = {}
        for key, value in library["cells"].items():
            if key.startswith(f"{PLACEBO}|"):
                continue
            segments = targets.get(base_key(key), {}).get("segments", [])
            inside = {p for segment in segments for p in segment["members"] if p in personas}
            # No group matched anyone in the panel: the event reaches everyone alike.
            reach = dict.fromkeys(personas.keys() - inside, outside_reach) if inside else {}
            if inside:
                self.concerned[key] = {"segments": segments, "members": inside}
            cells[key] = matrix(value["transfers"], reach)
            # Model drift, measured on the neutral controls with the same reach.
            for placebo in placebos:
                drift = matrix(placebo, reach)
                for b in self.bands:
                    for pair, amount in drift[b].items():
                        cells[key][b][pair] -= amount / len(placebos)
        self.profiles = len(personas)
        self.adjusted = self._monotonic(cells)
        self.cells = cells

    def groups(self) -> dict[str, dict]:
        """For the page: the publics each event concerns, keyed ``type|subject``."""
        return {"|".join(base_key(key).split("|")[:2]).removesuffix("|") if key.startswith("context:") else base_key(key):
                {"publics": list(dict.fromkeys(segment.get("label", segment.get("name")) for segment in found["segments"])),
                 "share": round(len(found["members"]) / self.profiles, 3)}
                for key, found in self.concerned.items()}

    def size(self, matrix: dict, band: str) -> float:
        """Total variation between a band's shares before and after one cell."""
        change: dict[str, float] = defaultdict(float)
        for (source, destination), fraction in matrix.items():
            moved = fraction * self.states[band][source]
            change[source] -= moved
            change[destination] += moved
        return sum(abs(v) for v in change.values()) / 2

    def _monotonic(self, cells: dict) -> list[tuple[str, str]]:
        """Scale cells so a stronger level never moves less, as monotonic_response does; return what moved."""
        adjusted = []
        for base in list(cells):
            keys = level_keys(base)
            if not all(key in cells for key in keys):
                continue
            for b in self.bands:
                raw = [self.size(cells[key][b], b) for key in keys]
                for key, before, after in zip(keys, raw, _bounded_isotonic(raw, [1.0] * len(keys))):
                    if before > 1e-12 and abs(after - before) > 1e-12:
                        cells[key][b] = {pair: v * after / before for pair, v in cells[key][b].items()}
                        adjusted.append((key, b))
        return adjusted

    def respond(self, cell_ids: list[str], states: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
        """Each band's shares once everyone in it knows of the event."""
        missing = [key for key in cell_ids if key not in self.cells]
        if missing:
            raise PanelResponseUnavailable(f"no precomputed cell for {missing}")
        result = {}
        for band, state in states.items():
            after = dict(state)
            for key in cell_ids:
                if key.split("|")[0] in NO_EFFECT:
                    continue
                for (source, destination), fraction in self.cells[key][band].items():
                    # A candidate who is not standing neither gains nor loses.
                    if state.get(source, 0) > 0 and state.get(destination, 0) > 0:
                        moved = fraction * state[source]
                        after[source] -= moved
                        after[destination] += moved
            clipped = {c: max(0.0, v) for c, v in after.items()}
            scale = (1 - state["other"]) / (sum(clipped.values()) - clipped["other"])
            result[band] = {c: v if c == "other" else v * scale for c, v in clipped.items()}
        return result

    def panel(self, shares: dict[str, float]) -> PersonaPanel:
        """Age bands raked so that together they equal the line-up's starting shares."""
        choices = tuple(shares)
        table = {b: {c: self.weights[b] * self.states[b].get(c, 0.0) for c in choices} for b in self.bands}
        for _ in range(500):
            for c in choices:
                total = sum(table[b][c] for b in self.bands)
                if shares[c] > 0 and total <= 0:
                    raise ValueError(f"No persona support for {c}")
                for b in self.bands:
                    table[b][c] *= shares[c] / total if total > 0 else 0.0
            error = 0.0
            for b in self.bands:
                total = sum(table[b].values())
                error = max(error, abs(total - self.weights[b]))
                table[b] = {c: v * self.weights[b] / total for c, v in table[b].items()}
            if error < 1e-12:
                break
        states = {b: {c: table[b][c] / self.weights[b] for c in choices} for b in self.bands}
        return PersonaPanel.create(states, self.weights, choices, expected_shares=shares,
                                   weight_basis="200 synthetic personas, age x sex x region weights, grouped by age band")


class Responder:
    """The response and exposure callbacks of one simulated path."""

    precomputed = True  # self-contained: the simulation needs no other impact library
    response_source = "precomputed_event_cell"

    def __init__(self, cells: EventCells, seed: int, replacements: dict[str, tuple[str, int]]) -> None:
        self.cells, self.seed, self.replacements = cells, seed, replacements
        self.stories: dict[str, list[str]] = defaultdict(list)  # context type -> occurrences seen

    def lands_badly(self, occurrence_id: str) -> bool:
        """Whether an announcement is badly received (a seeded draw, not a model)."""
        # ponytail: open issue, like the debate draw. No content is generated, so nothing says which lands badly.
        draw = int.from_bytes(sha256(f"{self.seed}:{occurrence_id}:reception".encode()).digest()[:8], "big")
        return draw / 2**64 < UNPOPULAR_SHARE

    def performers(self, actors, occurrence_id: str) -> tuple[str, str]:
        """Who is judged to have done best and worst in a debate (a seeded draw, not a model)."""
        # ponytail: open issue. Every participant is equally likely to win or flop, whatever their
        # size or past form. Replace with a model of debate performance when there is data for one.
        order = sorted(actors, key=lambda c: sha256(f"{self.seed}:{occurrence_id}:{c}".encode()).digest())
        return order[0], order[-1]

    def cell_ids(self, event) -> list[str]:
        level = event.impact_intensity
        return [level_keys(base)[LEVELS.index(level)] for base in self._bases(event)]

    def _bases(self, event) -> list[str]:
        def named(slot: str) -> str:
            successor, week = self.replacements.get(slot, (slot, 0))
            return successor if event.week_index >= week else slot

        kind = event.event_type
        if kind.startswith("context:"):
            return [f"{kind}|"]
        if kind in ANNOUNCEMENTS and self.lands_badly(event.occurrence_id):
            kind += "_unpopular"
        if kind == "debate":
            best, worst = self.performers(event.actors, event.occurrence_id)
            return [f"debate_strong|{named(best)}", f"debate_weak|{named(worst)}"]
        return [f"{kind}|{named((event.targets if kind in BENEFICIARY_EVENTS else event.actors)[0])}"]

    def exposure(self, event, panel: PersonaPanel) -> dict[str, float]:
        # Intensity is in the wording of each cell, so reach is not scaled a second time.
        return dict.fromkeys(panel.persona_ids, 1.0)

    def __call__(self, event, states):
        if str((event.details or {}).get("claim_id", "")).startswith(REPLACEMENT_CLAIM_PREFIX):
            return {key: dict(value) for key, value in states.items()}
        after = self.cells.respond(self.cell_ids(event), states)
        if not event.event_type.startswith("context:"):
            return after
        seen = self.stories[event.event_type]
        if event.occurrence_id not in seen:
            seen.append(event.occurrence_id)
        strength = (seen.index(event.occurrence_id) + 1) ** -REPEAT_DISCOUNT
        return {band: {c: v + strength * (after[band][c] - v) for c, v in state.items()} for band, state in states.items()}
