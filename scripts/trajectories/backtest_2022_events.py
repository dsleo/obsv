"""Retrospective 2022 check of the event-response engine against real poll movement.

For each dated 2022 campaign event, a synthetic panel is set to the poll average
just before the event, every persona is exposed (full reach), and the simulated
change is compared with the same-pollster poll change across the event.

Claim boundary: the model was trained after 2022 and knows the outcome, the poll
archive has one date per poll (no fieldwork window), poll changes mix every
concurrent cause, and the event list is short. This measures whether simulated
movements have a plausible sign and size; it does not validate voter responses.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
import random
import statistics
import unicodedata
from datetime import date, timedelta
from pathlib import Path

from .calibrate_persona_baselines import calibrate
from .persona_panel import ObsvNodeBridge, PanelResponseUnavailable

ROOT = Path(__file__).resolve().parents[2]
POLLS = ROOT / "data/trajectories/historical/prevision-2022.json"
INDEX = ROOT / "data/radar/complete-communes-calibrated-v5.jsonl"
ABSTENTION = 0.26  # assumption: 2022 first-round abstention was 26.3% of registered voters
ROSTER = ["Emmanuel Macron", "Marine Le Pen", "Jean-Luc Mélenchon", "Éric Zemmour", "Valérie Pécresse",
          "Yannick Jadot", "Jean Lassalle", "Fabien Roussel", "Nicolas Dupont-Aignan", "Anne Hidalgo",
          "Philippe Poutou", "Nathalie Arthaud"]

# source "annotated": data/trajectories/historical/events/annotations/occurrences.json.
# source "draft": added from memory for this check, dates not independently reviewed.
# Descriptions state what was known on the day, without later outcomes.
EVENTS = [
    ("2022-02-13", "annotated", ["Valérie Pécresse"], "Grand meeting de Valérie Pécresse au Zénith de Paris",
     "Valérie Pécresse tient son premier grand meeting de campagne au Zénith de Paris. Sa prestation oratoire est largement commentée et critiquée, y compris dans son camp."),
    ("2022-02-24", "annotated", [], "La Russie lance l'invasion de l'Ukraine",
     "L'armée russe envahit l'Ukraine. Emmanuel Macron, président en exercice et pas encore candidat déclaré, s'adresse aux Français. La guerre domine toute l'actualité."),
    ("2022-03-03", "annotated", ["Emmanuel Macron"], "Emmanuel Macron officialise sa candidature",
     "Emmanuel Macron annonce sa candidature à sa réélection dans une « Lettre aux Français » publiée dans la presse régionale, en pleine guerre en Ukraine."),
    ("2022-03-10", "annotated", ["Emmanuel Macron"], "Le camp Macron confirme la retraite à 65 ans",
     "Le porte-parole du gouvernement confirme qu'Emmanuel Macron proposera de reporter l'âge légal de départ à la retraite à 65 ans."),
    ("2022-03-17", "annotated", ["Emmanuel Macron"], "Emmanuel Macron présente son programme",
     "Lors d'une longue conférence de presse, Emmanuel Macron présente son programme : retraite à 65 ans, RSA conditionné à une activité, baisses d'impôts."),
    ("2022-03-20", "draft", ["Jean-Luc Mélenchon"], "Marche de Jean-Luc Mélenchon pour la VIe République à Paris",
     "Jean-Luc Mélenchon réunit plusieurs dizaines de milliers de personnes à Paris, de Bastille à République, pour une marche suivie d'un discours."),
    ("2022-03-27", "draft", ["Éric Zemmour"], "Meeting d'Éric Zemmour au Trocadéro",
     "Éric Zemmour tient un grand meeting en plein air place du Trocadéro à Paris. Des slogans « Macron assassin » scandés par la foule font polémique."),
    ("2022-03-31", "annotated", ["Nathalie Arthaud", "Nicolas Dupont-Aignan", "Jean Lassalle", "Marine Le Pen", "Jean-Luc Mélenchon", "Fabien Roussel"],
     "Six candidats interrogés sur France 2",
     "Nathalie Arthaud, Nicolas Dupont-Aignan, Jean Lassalle, Marine Le Pen, Jean-Luc Mélenchon et Fabien Roussel sont interrogés successivement dans une émission politique sur France 2."),
    ("2022-04-02", "draft", ["Emmanuel Macron"], "Unique grand meeting d'Emmanuel Macron à La Défense Arena",
     "Emmanuel Macron tient son seul grand meeting de campagne du premier tour devant environ 30 000 personnes à Paris La Défense Arena."),
    ("2022-04-05", "annotated", ["Anne Hidalgo", "Yannick Jadot", "Valérie Pécresse", "Philippe Poutou", "Éric Zemmour"],
     "Cinq candidats interrogés sur France 2",
     "Anne Hidalgo, Yannick Jadot, Valérie Pécresse, Philippe Poutou et Éric Zemmour sont interrogés successivement dans une émission politique sur France 2."),
    # Neutral controls: no observed comparison, simulated movement should be near zero.
    ("2022-03-14", "control", [], "Météo-France annonce un week-end ensoleillé sur la majeure partie du pays", "Les prévisions annoncent un temps doux et sec pour le week-end."),
    ("2022-03-23", "control", [], "La Poste présente une nouvelle série de timbres consacrée aux jardins", "Une nouvelle série de timbres de collection est mise en vente dans les bureaux de poste."),
]


def slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return ascii_name.lower().replace(" ", "-")


def poll_pairs(polls, day: date, before_days=7, after_from=2, after_to=8):
    """Same-pollster pairs straddling `day` with an identical candidate list."""
    pairs = []
    for pollster in sorted({p["i"] for p in polls}):
        own = sorted((p for p in polls if p["i"] == pollster), key=lambda p: p["d"])
        before = [p for p in own if day - timedelta(days=before_days) <= date.fromisoformat(p["d"]) < day]
        after = [p for p in own if day + timedelta(days=after_from) <= date.fromisoformat(p["d"]) <= day + timedelta(days=after_to)]
        if before and after and set(before[-1]["s"]) == set(after[0]["s"]) and set(ROSTER) <= set(before[-1]["s"]):
            pairs.append((before[-1], after[0]))
    return pairs


def observed(polls, day: date, **window):
    pairs = poll_pairs(polls, day, **window)
    if not pairs:
        return None
    return {"pairCount": len(pairs),
            "before": {c: statistics.fmean(b["s"][c] for b, _ in pairs) for c in ROSTER},
            "delta": {c: statistics.fmean(a["s"][c] - b["s"][c] for b, a in pairs) for c in ROSTER}}


def valid_points(states, weights):
    """Weighted panel aggregate as percentage points of valid votes on the roster."""
    ids = [slug(c) for c in ROSTER]
    total = {k: sum(weights[p] * states[p][k] for p in states) for k in ids}
    scale = sum(total.values())
    return {k: 100 * total[k] / scale for k in ids}


def load_propensities(panel_ids, cache: Path):
    if cache.exists():
        return json.loads(cache.read_text())
    wanted, found = set(panel_ids), {}
    with INDEX.open() as handle:
        for line in handle:
            if line[7:48] not in wanted and line[7:line.find('"', 7)] not in wanted:
                continue
            row = json.loads(line)
            prop = row["historicalPropensity"]
            by_name = {label.casefold(): prop["probabilities"][key] for key, label in prop["choiceLabels"].items()}
            state = {slug(c): by_name[c.casefold()] for c in ROSTER}
            state["abstention"] = by_name["abstention"] + by_name.get("blank or null ballot", 0)
            total = sum(state.values())
            found[row["id"]] = {k: v / total for k, v in state.items()}
            if len(found) == len(wanted):
                break
    if set(found) != wanted:
        raise SystemExit("some panel personas are missing from the persona index")
    cache.write_text(json.dumps(found))
    return found


def score(rows):
    """rows: (event, candidate, predicted, observed, is_actor). Slope is observed on predicted through the origin."""
    def slope(cells):
        denominator = sum(p * p for _, _, p, _, _ in cells)
        return sum(p * o for _, _, p, o, _ in cells) / denominator if denominator else None
    events = sorted({r[0] for r in rows})
    rng = random.Random(2022)
    boot = sorted(s for s in (slope([r for e in rng.choices(events, k=len(events)) for r in rows if r[0] == e])
                              for _ in range(2000)) if s is not None)
    actors = [r for r in rows if r[4] and abs(r[2]) > 1e-9]
    preds, obs = [r[2] for r in rows], [r[3] for r in rows]
    return {"cells": len(rows), "events": len(events),
            "pearson": statistics.correlation(preds, obs) if len(set(preds)) > 1 else None,
            "slopeObservedOnPredicted": slope(rows),
            "slopeBootstrap90": [boot[int(0.05 * len(boot))], boot[int(0.95 * len(boot)) - 1]] if boot else None,
            "meanAbsPredicted": statistics.fmean(abs(p) for p in preds), "meanAbsObserved": statistics.fmean(abs(o) for o in obs),
            "actorCells": len(actors), "actorSignAgreement": sum((r[2] > 0) == (r[3] > 0) for r in actors)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--panel", type=Path, required=True, help="persona-panel artifact (IDs and weights are reused)")
    parser.add_argument("--output", type=Path, required=True, help="directory; per-event responses are cached there")
    parser.add_argument("--events", type=Path, help="JSON list of {date, source, actors, title, description}; default: the built-in list")
    parser.add_argument("--no-calls", action="store_true", help="score cached responses only")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--max-attempts", type=int, default=900)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    polls = json.loads(POLLS.read_text())["sondages"]
    panel = json.loads(args.panel.read_text())
    weights = panel["weights"]
    propensity = load_propensities(list(weights), args.output / "panel-2022-propensities.json")
    ids = sorted(weights)
    roster_file = args.output / "roster-2022.json"
    roster_file.write_text(json.dumps([{"id": slug(c), "name": c} for c in ROSTER], ensure_ascii=False))
    os.environ["OBSV_ROSTER_JSON"] = str(roster_file)
    os.environ["OBSV_LOCAL_CONTEXT_ELECTIONS"] = ""  # commune results in the index postdate these events
    command = ["node", "--env-file-if-exists=.env", "--env-file-if-exists=.env.local", "--import", "tsx",
               str(ROOT / "scripts/trajectories/obsv-panel-bridge.ts"), "--diagnostic-simplex"]
    bridge, results, rows, late_rows = None, [], [], []
    try:
        events = EVENTS if args.events is None else [
            (e["date"], e["source"], e["actors"], e["title"], e["description"]) for e in json.loads(args.events.read_text())]
        for day_text, source, actors, title, description in events:
            day = date.fromisoformat(day_text)
            obs = observed(polls, day)
            # Controls and events without a poll pair start from the nearest earlier poll average.
            if obs:
                before = obs["before"]
            else:
                recent = [p["s"] for p in polls if set(ROSTER) <= set(p["s"])
                          and day - timedelta(days=10) <= date.fromisoformat(p["d"]) < day]
                if not recent:
                    results.append({"date": day_text, "title": title, "source": source, "status": "no_poll_before_event"})
                    continue
                before = {c: statistics.fmean(shares[c] for shares in recent) for c in ROSTER}
            scale = sum(before.values())
            target = {slug(c): (1 - ABSTENTION) * before[c] / scale for c in ROSTER} | {"abstention": ABSTENTION}
            fitted = calibrate([propensity[p] for p in ids], [weights[p] for p in ids], target, tolerance=1e-9)["baselines"]
            states = {p: {**row, "other": 0.0} for p, row in zip(ids, fitted)}
            cache = args.output / f"responses-{day_text}-{sha256(title.encode()).hexdigest()[:8]}.json"
            if cache.exists():
                responses = json.loads(cache.read_text())
            elif args.no_calls:
                continue
            else:
                bridge = bridge or ObsvNodeBridge(persona_index=INDEX, batch=4, concurrency=args.concurrency, command=command,
                                                  max_provider_attempts=args.max_attempts, deadline_seconds=3600,
                                                  audit_path=args.output / f"provider-attempts-{os.getpid()}.jsonl")
                try:
                    responses = bridge({"title": title, "description": description, "occurredAt": day_text}, states)
                except PanelResponseUnavailable as error:
                    results.append({"date": day_text, "title": title, "source": source, "status": f"unavailable: {error}"})
                    continue
                cache.write_text(json.dumps(responses))
            start, end = valid_points(states, weights), valid_points(responses, weights)
            predicted = {c: end[slug(c)] - start[slug(c)] for c in ROSTER}
            moved = sum(any(abs(responses[p][k] - states[p][k]) > 1e-9 for k in states[p]) for p in ids)
            results.append({"date": day_text, "title": title, "source": source, "actors": actors, "status": "scored" if obs and source != "control" else source if source == "control" else "no_poll_pair",
                            "personasMoved": moved, "pollPairs": obs["pairCount"] if obs else 0,
                            "predictedFullReach": predicted, "observed": obs["delta"] if obs and source != "control" else None})
            if obs and source != "control":
                key = f"{day_text} {title}"
                rows += [(key, c, predicted[c], obs["delta"][c], c in actors) for c in ROSTER]
                late = observed(polls, day, after_from=9, after_to=15)  # same event, one week later
                if late:
                    late_rows += [(key, c, predicted[c], late["delta"][c], c in actors) for c in ROSTER]
    finally:
        if bridge is not None:
            bridge.close()
    summary = {"schemaVersion": 1, "status": "retrospective_exploratory_check", "releaseReady": False,
               "claimBoundary": __doc__.split("Claim boundary: ")[1].strip().replace("\n", " "),
               "assumptions": {"abstention": ABSTENTION, "reach": 1.0, "panelSize": len(ids), "units": "percentage points of valid votes"},
               "all": score(rows) if rows else None,
               "annotatedOnly": score([r for r in rows if any(f'{e["date"]} {e["title"]}' == r[0] and e["source"] == "annotated" for e in results)]) if rows else None,
               "oneWeekLater": score(late_rows) if late_rows else None,
               "controls": [{"title": e["title"], "personasMoved": e["personasMoved"], "maxAbsChange": max(abs(v) for v in e["predictedFullReach"].values())}
                            for e in results if e["source"] == "control" and "predictedFullReach" in e],
               "events": results}
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({k: summary[k] for k in ("all", "annotatedOnly", "oneWeekLater")}, indent=1))
    for event in results:
        if "predictedFullReach" not in event:
            print(event["date"], event["status"]); continue
        top = max(ROSTER, key=lambda c: abs(event["predictedFullReach"][c]))
        line = f'{event["date"]} {event["source"]:9} moved={event["personasMoved"]:3} top={top.split()[-1]} pred={event["predictedFullReach"][top]:+.2f}'
        if event["observed"]:
            line += f' obs={event["observed"][top]:+.2f} pairs={event["pollPairs"]}'
        print(line, "|", event["title"][:50])


if __name__ == "__main__":
    main()
