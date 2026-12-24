"""Compare a complete synthetic campaign endpoint with the 2022 first round."""
import argparse
import json
from pathlib import Path

from .backtest_2022_events import POLLS, ROOT, ROSTER, slug


def score(run, events, polls, historical):
    election = historical['resultats']['date_premier_tour']
    usable = [e for e in events if e.get('source') != 'control' and e['date'] < election]
    if run.get('maxEvents') is not None or run.get('scoreThrough') is not None:
        raise ValueError('endpoint requires an unrestricted campaign replay')
    if run['eventsApplied'] != len(usable) or len(run['eventTrace']) != len(usable):
        raise ValueError('not all historical events were applied')
    compatible = sorted((p for p in polls if p['d'] < election and set(ROSTER) <= set(p['s']) and sum(p['s'][c] for c in ROSTER) > 0), key=lambda p: p['d'])
    if not compatible or max(e['date'] for e in usable) >= compatible[-1]['d']:
        raise ValueError('last archived poll must follow all modeled events')
    latest = compatible[-1]['d']
    if not run['pollScores'] or run['pollScores'][-1]['date'] != latest:
        raise ValueError('replay did not score the latest archived poll date')
    same_day = [p for p in compatible if p['d'] == latest]
    poll_values = []
    for p in same_day:
        total = sum(p['s'][c] for c in ROSTER)
        poll_values.append({c: 100 * p['s'][c] / total for c in ROSTER})
    latest_poll = {c: sum(p[c] for p in poll_values) / len(poll_values) for c in ROSTER}
    predicted = {c: run['eventTrace'][-1]['shares'][slug(c)] for c in ROSTER}
    actual = historical['resultats']['premier_tour']
    if set(ROSTER) != set(actual):
        raise ValueError('election results and replay roster differ')
    mse = lambda p: sum((p[c] - actual[c]) ** 2 for c in ROSTER) / len(ROSTER)
    top_two = lambda p: sorted(ROSTER, key=lambda c: p[c], reverse=True)[:2]
    return {'electionDate': election, 'latestPollDate': latest, 'mode': run['responseMode'],
            'candidateMSE': {'syntheticReplay': mse(predicted), 'latestPoll': mse(latest_poll)},
            'topTwo': {'syntheticReplay': top_two(predicted), 'latestPoll': top_two(latest_poll), 'actual': top_two(actual)},
            'shares': {'syntheticReplay': predicted, 'latestPoll': latest_poll, 'actual': actual},
            'limitations': 'Retrospective synthetic scenario; response model may know the result. Last simulated event precedes the last poll, so the endpoint assumes no later changes. Poll fieldwork and publication times are unknown.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--events', type=Path, default=ROOT / 'data/trajectories/historical/backtest-2022/events-2022-v5.json')
    parser.add_argument('--polls', type=Path, default=POLLS)
    parser.add_argument('--history', type=Path, default=ROOT / 'data/trajectories/historical/prevision-2022.json')
    args = parser.parse_args()
    print(json.dumps(score(json.loads(args.run.read_text()), json.loads(args.events.read_text()), json.loads(args.polls.read_text())['sondages'], json.loads(args.history.read_text())), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
