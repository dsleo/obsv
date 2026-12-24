"""Compare stateful campaign and frozen replay on exactly matching poll rows."""
import argparse
import json
import random
from pathlib import Path
from .replay_2022_frozen import replay
from .backtest_2022_events import POLLS


def compare(stateful, frozen, bootstrap_replicates=2000, seed=2022):
    a, b = stateful['pollScores'], frozen['pollScores']
    if [(r['date'], r['pollster']) for r in a] != [(r['date'], r['pollster']) for r in b]:
        raise ValueError('poll rows differ; cannot compare baselines')
    if not a:
        raise ValueError('no poll rows')
    days = {}
    for current, reference in zip(a, b):
        days.setdefault(current['date'], []).append((current['replayMSE'], reference['lastPollMSE']))
    if bootstrap_replicates < 1:
        raise ValueError('bootstrap replicates must be positive')
    rng = random.Random(seed)
    groups = list(days.values())
    differences = []
    for _ in range(bootstrap_replicates):
        draw = [pair for group in rng.choices(groups, k=len(groups)) for pair in group]
        differences.append(sum(x-y for x, y in draw) / len(draw))
    differences.sort()
    interval = [differences[int((len(differences)-1) * q)] for q in (.05, .95)]
    return {'polls': len(a), 'pollDates': len(days), 'statefulMSE': sum(r['replayMSE'] for r in a) / len(a),
            'noChangeMSE': sum(r['noChangeMSE'] for r in a) / len(a),
            'latestEarlierPollMSE': sum(r['lastPollMSE'] for r in b) / len(b),
            'statefulMinusLatestPollMSEBootstrap90': interval, 'bootstrapReplicates': bootstrap_replicates,
            'limitations': 'Retrospective comparison; poll dates do not establish publication or fieldwork availability. Day-cluster bootstrap describes poll-date variation only, not model, event or campaign uncertainty.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stateful', type=Path)
    p.add_argument('--responses', type=Path, default=Path('data/trajectories/historical/backtest-2022-v5/summary.json'))
    p.add_argument('--polls', type=Path, default=POLLS)
    args = p.parse_args()
    stateful = json.loads(args.stateful.read_text())
    frozen = replay(json.loads(args.responses.read_text())['events'], json.loads(args.polls.read_text())['sondages'])
    print(json.dumps(compare(stateful, frozen), indent=2))


if __name__ == '__main__':
    main()
