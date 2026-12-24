"""Summarize exported scenario cases as assumption sensitivity, not prediction intervals."""
import argparse
import json
from pathlib import Path


def summarize(paths):
    rows = []
    for path in paths:
        data = json.loads(path.read_text(encoding='utf-8'))
        for name, case in data['cases'].items():
            week = case['weeks'][-1]
            zero, selected = week['zeroShares'], week['selectedShares']
            if set(zero) != set(selected):
                raise ValueError('choice universes differ within case')
            rows.append({'source': str(path), 'case': name, 'start': data['start'],
                         'reach': case['assumedReach'], 'retention': case['weeklyRetention'],
                         'fixedEventPath': case['fixedEventPath'], 'unavailable': case['unavailableCount'],
                         'baselineSha256': case['provenance']['baselineSha256'],
                         'deltaPercentagePoints': {k: 100 * (selected[k] - zero[k]) for k in zero}})
    if not rows:
        raise ValueError('no cases')
    return {'claimBoundary': 'Assumption sensitivity only; ranges are not confidence or forecast intervals. Different inputs may have different paths and baselines.', 'cases': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exports', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.exports)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    main()
