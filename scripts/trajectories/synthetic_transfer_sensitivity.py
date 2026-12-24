"""Toy synthetic mechanics sensitivity, not a provider or historical backtest."""
import argparse
import json
from pathlib import Path
from .backtest_2022_events import ROOT, ROSTER, POLLS, slug
from .replay_2022_stateful import replay


def evaluate(events, polls):
    choices = [slug(c) for c in ROSTER]
    states = {str(i): {**{c: .8 / len(choices) for c in choices}, 'abstention': .2} for i in range(100)}
    weights = {p: .01 for p in states}
    target, withdrawing = choices[0], choices[4]
    cases = []
    for magnitude in (0, .01, .03):
        def response(event, current):
            out = {p: dict(v) for p, v in current.items()}
            for vector in out.values():
                shift = min(vector['abstention'], magnitude)
                vector['abstention'] -= shift
                vector[target] += shift
            return out
        for label, assumptions in [('none', []), ('abstention', [{'date': '2022-02-01', 'candidate': withdrawing}]), ('candidate', [{'date': '2022-02-01', 'candidate': withdrawing, 'transfer': {target: 1.0}}])]:
            result = replay(events, polls, states, weights, response, reach=.5, exposure_seed=2022, withdrawals=assumptions)
            cases.append({'responseTransferPerEvent': magnitude, 'withdrawalScenario': label, 'events': result['eventsApplied'], 'polls': result['polls'], 'meanPollMSE': result['meanPollMSE'], 'finalEventShares': result['eventTrace'][-1]['shares']})
    return {'claim': 'Artificial equal-weight personas and hand-written responses; withdrawal is hypothetical. Mechanics sensitivity only, not a provider response or historical backtest.', 'withdrawalCandidate': withdrawing, 'transferTarget': target, 'reach': .5, 'cases': cases}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    events = json.loads((ROOT / 'data/trajectories/historical/backtest-2022/events-2022-v5.json').read_text())
    polls = json.loads(POLLS.read_text())['sondages']
    result = evaluate(events, polls)
    with a.output.open('x') as out: json.dump(result, out, ensure_ascii=False, indent=2)

if __name__ == '__main__': main()
