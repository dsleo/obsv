"""Release gates from docs/rank-signal-rules.md.
Run: python3 scripts/check-rank-gates.py data/rank-movement-positive-controls/final-v2-4subgroups.json data/rank-signals/placebos-v2.json
"""
import json, sys
FLOOR = 0.015  # "2 points" with rounding tolerance: the model moves in whole points, so exact 0.02 must not hinge on float noise
from collections import defaultdict

pos_path, placebo_path = sys.argv[1], sys.argv[2]
rank = lambda d: {k: i + 1 for i, k in enumerate(sorted(d, key=lambda k: (-d[k], k)))}

# Gate 2: positive controls, active moves computed from raw answers.
pos = json.load(open(pos_path))
print(f"Positive controls  prompt={pos.get('promptVariant')}  batch={pos.get('batch')}  models={pos.get('resolvedModels')}")
share, ok_strong = {}, []
for r in pos["rows"]:
    t, want = r["target"], r["expected"]
    per, eligible = [], False
    for run in r["raw"]:
        k = 0
        for a in run:
            b, e = rank(a["no"]), rank(a["ev"])
            if b[t] <= 4 or e[t] <= 4: eligible = True
            else: continue
            dp = a["ev"][t] - a["no"][t]
            k += (want == "worsened" and e[t] > b[t] and dp <= -FLOOR) or (want == "improved" and e[t] < b[t] and dp >= FLOOR)
        per.append(k)
    s = sum(per) / (len(per) * r["sampleSize"])
    share[(t, r["subgroup"], r["dose"])] = s
    flag = ""
    if r["dose"] == "strong":
        passed = (not eligible) or sum(x > 0 for x in per) >= 5
        ok_strong.append(passed)
        flag = "PASS" if passed else ("FAIL" if eligible else "n/a (not in top 4)")
    print(f"  {r['scenarioId']:22} {r['subgroupName'][:40]:40} active {s:6.1%}  runs {per}  {flag}")
series = defaultdict(dict)
for (t, g, dose), s in share.items(): series[(t, g)][dose] = s
mono = [v["weak"] <= v["medium"] <= v["strong"] for v in series.values()]
for (t, g), v in series.items():
    print(f"  DOSE {t:10} {g:24} {v['weak']:6.1%} {v['medium']:6.1%} {v['strong']:6.1%}  {'ok' if v['weak'] <= v['medium'] <= v['strong'] else 'NOT monotone'}")
g2a, g2b = all(ok_strong), sum(mono) / len(mono)
print(f"GATE 2a strong scenarios: {'PASS' if g2a else 'FAIL'}   GATE 2b monotone series: {g2b:.0%} ({'PASS' if g2b >= 0.8 else 'FAIL'}, need >= 80 %)\n")

# Gate 1: placebos, signals as defined in the rules.
pl = json.load(open(placebo_path))
checks = fp = anymove = extended = 0
for r in pl["rows"]:
    extended += r["extended"]
    nruns = len(r["runs"])
    for cand in r["runs"][0]:
        if cand == "abstention": continue
        for key in ("activeImproved", "activeWorsened"):
            xs = [run[cand][key] for run in r["runs"]]
            checks += 1
            anymove += sum(xs) > 0
            # Unextended jobs had no movement at all; a signal needs >= 5 of 7 runs.
            if nruns == 7 and sum(x > 0 for x in xs) >= 5 and sum(xs) / (7 * r["sampleSize"]) >= 0.05:
                fp += 1
                print(f"  FALSE POSITIVE {r['eventId']} on {r['name']}: {cand} {key} {xs}")
rate = fp / checks
print(f"Placebos: {len(pl['rows'])} events, {extended} extended to 7 runs, {checks} candidate-direction checks, "
      f"{anymove} with any active move, {fp} false positives = {rate:.2%}  models={pl.get('resolvedModels')}")
print(f"GATE 1 placebos: {'PASS' if rate <= 0.01 else 'FAIL'} (need <= 1 %)")
