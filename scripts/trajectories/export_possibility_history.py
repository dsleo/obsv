"""Export the small, public subset used by the scenario graph.

Run from the repository root: python3 scripts/trajectories/export_possibility_history.py
"""
import json
from pathlib import Path

root = Path("data/trajectories")
def read(path):
    return json.loads((root / path).read_text())

historical = read("historical/prevision-2017.json")
paths = []
for seed in range(2027, 2047):
    run = read(f"runs/france-2017-path-experiment-2026-12-16-v3/path-{seed}.json")
    paths.append({"seed": seed, "weeks": [
        {"week": week["week"], "types": [event["type"] for event in week["planned"] + week["sampled"]]}
        for week in run["weeksTrace"]
    ]})
events_2017 = [{"date": event["date"], "title": event["texte"]}
               for event in historical["evenements"] if "2016-12-04" <= event["date"] <= "2017-04-22"]
events_2022 = [{key: event[key] for key in ("date", "title", "description", "url")}
               for event in read("historical/backtest-2022/events-2022-v4.json") if event["source"] != "control"]
runs = []
for variant in ("persistent", "jadot-to-melenchon", "jadot-to-abstention"):
    run = read(f"runs/france-2022-gain05-{variant}/summary.json")
    runs.append({"id": variant, "trace": [{key: event[key] for key in ("date", "title", "shares")}
                                         for event in run["eventTrace"]]})
Path("src/data/scenario-history.json").write_text(json.dumps({
    "events2017": events_2017, "paths2017": paths, "events2022": events_2022, "runs2022": runs,
}, ensure_ascii=False, separators=(",", ":")) + "\n")

# Archived poll-based forecasts are independent of the event-path simulations.
# Retain the source and licence alongside the extracted results and duel estimates.
rounds = {}
for year in (2017, 2022):
    forecast = read(f"historical/prevision-{year}.json")
    rounds[str(year)] = {
        "datePrevision": forecast["date_prevision"],
        "results": forecast["resultats"],
        "duels": forecast["scenarios"][0]["duels"],
        "source": forecast["source"],
        "licence": forecast["licence"],
    }
Path("src/data/scenario-election-results.json").write_text(json.dumps(rounds, ensure_ascii=False, indent=2) + "\n")
