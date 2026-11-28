"""Point-shift measure (docs/rank-signal-rules.md v3), on saved raw answers (no new calls).
Per subgroup × candidate: d = expressed-vote share with event − without, in the same answer (abstention removed from the
denominator, like polls). Effect D = mean over profiles and runs. 95 % Student's t interval on the 24 per-profile means.
Retained: |D| >= 0.5 pt and the interval excludes 0. Abstention is never a headline.
Reads every data/rank-signals/*.raw.json except placebos (a later file wins for the same event × subgroup).
Run: python3 scripts/analyze-point-shift.py   (also writes data/rank-signals/point-signals.json, read by the site)
"""
import glob, json
from collections import defaultdict

MIN_POINTS = 0.005
T975 = {23: 2.069}  # df = profiles - 1

def expressed(dist, c):
    cast = 1 - dist.get("abstention", 0)
    return dist[c] / cast if cast > 0 else 0

def effect(runs, c):
    per_profile = defaultdict(list)
    for run in runs:
        for a in run:
            per_profile[a["id"]].append(expressed(a["ev"], c) - expressed(a["no"], c))
    xs = [sum(v) / len(v) for v in per_profile.values()]
    n = len(xs); m = sum(xs) / n
    sd = (sum((x - m) ** 2 for x in xs) / (n - 1)) ** 0.5
    half = T975.get(n - 1, 2.0) * sd / n ** 0.5
    return m, m - half, m + half, n

def retained(m, lo, hi):
    return abs(m) >= MIN_POINTS and (lo > 0 or hi < 0)

def hits(raw):
    for r in raw:
        for c in r["runs"][0][0]["no"]:
            if c == "abstention": continue
            m, lo, hi, n = effect(r["runs"], c)
            if retained(m, lo, hi): yield r, c, m, lo, hi

if __name__ == "__main__":
    meta, by_key = {}, {}
    for raw_path in sorted(glob.glob("data/rank-signals/*.raw.json")):
        if "placebo" in raw_path: continue
        meta.update({(r["eventId"], r["segmentId"]): r for r in json.load(open(raw_path.replace(".raw.json", ".json")))["rows"]})
        by_key.update({(r["eventId"], r["segmentId"]): r for r in json.load(open(raw_path))["raw"]})
    archive = list(by_key.values())
    placebos = json.load(open("data/rank-signals/placebos-v2.raw.json"))["raw"]
    pos = json.load(open("data/rank-movement-positive-controls/final-v2-4subgroups.json"))["rows"]

    pl = list(hits(placebos))
    print(f"Placebos: {len(pl)} hits out of {sum(len(r['runs'][0][0]['no']) - 1 for r in placebos)} checks")
    for d in ("weak", "medium", "strong"):
        rows = [p for p in pos if p["dose"] == d]
        res = [effect(p["raw"], p["target"]) for p in rows]
        ok = sum(retained(*x[:3]) and (x[0] > 0) == (p["expected"] == "improved") for x, p in zip(res, rows))
        print(f"Controls {d:6}: target retained in expected direction {ok}/{len(rows)}   "
              f"effects {', '.join(f'{x[0] * 100:+.1f}' for x, _ in zip(res, rows))} pt")

    found = sorted(hits(archive), key=lambda h: -abs(h[2]))
    events = {}
    for r, c, m, lo, hi in found: events.setdefault(r["eventId"], (r, c, m, lo, hi))
    print(f"\nArchive: {len(found)} subgroup × candidate hits on {len(events)} events. Headline per event (largest |D|):")
    for r, c, m, lo, hi in sorted(events.values(), key=lambda h: meta[(h[0]['eventId'], h[0]['segmentId'])]["title"]):
        mt = meta[(r["eventId"], r["segmentId"])]
        print(f"  {c:11} {m * 100:+.1f} pt [{lo * 100:+.1f}; {hi * 100:+.1f}] {len(r['runs'])} runs | {mt['name'][:36]:36} | {r['eventId']} {mt['title'][:55]}")

    labels = {"le-pen": "Le Pen", "melenchon": "Mélenchon", "dupont-aignan": "Dupont-Aignan"}  # others: id title-cased
    signals = [dict(eventId=r["eventId"], segmentId=r["segmentId"], segmentName=meta[(r["eventId"], r["segmentId"])]["name"],
                    candidate=c, label=labels.get(c, c.title()),
                    points=round(m * 100, 2), low=round(lo * 100, 2), high=round(hi * 100, 2), runs=len(r["runs"]))
               for r, c, m, lo, hi in sorted(found, key=lambda h: (h[0]["eventId"], -abs(h[2])))]
    json.dump({"rules": "docs/rank-signal-rules.md v3", "unit": "points of expressed vote", "signals": signals},
              open("data/rank-signals/point-signals.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nExported {len(signals)} signals on {len(events)} events to data/rank-signals/point-signals.json")
