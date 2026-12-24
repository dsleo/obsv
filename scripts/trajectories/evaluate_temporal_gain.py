"""Evaluate 2022 event effects with strictly earlier-event gain fitting.

This evaluates isolated event responses, not a forward campaign simulation.
"""
import argparse
import json
from datetime import date
from pathlib import Path

from scripts.trajectories.gain_loo_2022 import fit_gain


def evaluate(events, minimum_training_events=5, minimum_gap_days=9):
    if minimum_gap_days < 1:
        raise ValueError('minimum gap must be positive')
    events = sorted(events, key=lambda event: event['date'])
    errors = {'no_change': [], 'gain_one': [], 'gain_half': [], 'past_fitted': []}
    evaluated = []
    for event in events:
        # Backtest observations use post-event days 2–8. Leave a nine-day
        # event-date gap so those nominal windows end before the held-out day.
        held_date = date.fromisoformat(event['date'])
        training = [item for item in events
                    if (held_date - date.fromisoformat(item['date'])).days >= minimum_gap_days]
        if len(training) < minimum_training_events:
            continue
        denominator = sum(p * p for item in training for p, _ in item['cells'])
        if not denominator:
            continue
        gain = fit_gain(training)
        for predicted, observed in event['cells']:
            for name, value in [('no_change', 0), ('gain_one', predicted),
                                ('gain_half', .5 * predicted), ('past_fitted', gain * predicted)]:
                errors[name].append((value - observed) ** 2)
        evaluated.append({'date': event['date'], 'trainingEvents': len(training), 'fittedGain': gain})
    if not evaluated or not errors['no_change']:
        raise ValueError('Insufficient earlier scored events and candidate cells')
    return {'method': 'earlier event dates with a minimum gap; shared held-out cells',
            'minimumGapDays': minimum_gap_days,
            'limitations': 'Retrospective isolated events; nominal poll-date gap does not establish publication or fieldwork availability; poll changes include concurrent causes; not a full campaign backtest.',
            'events': len(evaluated), 'cells': len(errors['no_change']),
            'mse': {name: sum(values) / len(values) for name, values in errors.items()},
            'heldOut': evaluated}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('summary', type=Path, help='2022 backtest summary.json')
    parser.add_argument('--minimum-training-events', type=int, default=5)
    parser.add_argument('--minimum-gap-days', type=int, default=9, help='minimum event-date gap (default 9 days, nominal post-event window ends by day 8)')
    args = parser.parse_args()
    if args.minimum_training_events < 1:
        parser.error('minimum training events must be positive')
    if args.minimum_gap_days < 1:
        parser.error('minimum gap must be positive')
    data = json.loads(args.summary.read_text())
    events = [{'date': e['date'], 'cells': [(e['predictedFullReach'][c], o)
              for c, o in e['observed'].items() if c in e['predictedFullReach']]}
              for e in data['events'] if e.get('status') == 'scored' and e.get('observed')]
    print(json.dumps(evaluate(events, args.minimum_training_events, args.minimum_gap_days), indent=2))


if __name__ == '__main__':
    main()
