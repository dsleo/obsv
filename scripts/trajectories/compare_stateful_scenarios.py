"""Compare matched synthetic campaign runs; variation is not causal evidence."""
import argparse
import json
import random
from pathlib import Path


def compare(reference, candidate, bootstrap_replicates=2000, seed=2022):
    keys = ('panel', 'propensities', 'events', 'polls')
    if any(not reference.get('inputSha256', {}).get(k) or reference['inputSha256'][k] != candidate.get('inputSha256', {}).get(k) for k in keys):
        raise ValueError('input hashes must match across runs')
    if reference.get('baselineDate') != candidate.get('baselineDate'):
        raise ValueError('baseline dates differ')
    first, second = reference['eventTrace'], candidate['eventTrace']
    if not first or [(e['date'], e['title']) for e in first] != [(e['date'], e['title']) for e in second]:
        raise ValueError('event paths differ')
    a, b = reference['pollScores'], candidate['pollScores']
    if not a or [(r['date'], r['pollster']) for r in a] != [(r['date'], r['pollster']) for r in b]:
        raise ValueError('poll rows differ or are empty')
    if bootstrap_replicates < 1:
        raise ValueError('bootstrap replicates must be positive')
    differences = [y['replayMSE'] - x['replayMSE'] for x, y in zip(a, b)]
    days = {}
    for row, value in zip(a, differences):
        days.setdefault(row['date'], []).append(value)
    groups = list(days.values())
    rng = random.Random(seed)
    draws = []
    for _ in range(bootstrap_replicates):
        sample = [v for group in rng.choices(groups, k=len(groups)) for v in group]
        draws.append(sum(sample) / len(sample))
    draws.sort()
    shares_a, shares_b = first[-1]['shares'], second[-1]['shares']
    if set(shares_a) != set(shares_b):
        raise ValueError('choice universes differ')
    return {'events': len(first), 'polls': len(a), 'pollDates': len(days),
            'referenceMSE': sum(r['replayMSE'] for r in a)/len(a),
            'candidateMSE': sum(r['replayMSE'] for r in b)/len(b),
            'candidateMinusReferenceMSE': sum(differences)/len(differences),
            'pairedPollDateBootstrap90': [draws[int((len(draws)-1)*q)] for q in (.05, .95)],
            'bootstrapReplicates': bootstrap_replicates, 'bootstrapSeed': seed,
            'lastEventShareDifferencePoints': {k: shares_b[k]-shares_a[k] for k in shares_a},
            'referenceSettings': {k: reference.get(k) for k in ('responseMode', 'impactGain', 'reach', 'exposureSeed', 'withdrawalAssumptions')},
            'candidateSettings': {k: candidate.get(k) for k in ('responseMode', 'impactGain', 'reach', 'exposureSeed', 'withdrawalAssumptions')},
            'limitations': 'Retrospective synthetic scenarios, not causal estimates. Runs may use different provider draws; bootstrap covers poll-date variability only. Poll publication and fieldwork dates are unknown.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = compare(json.loads(args.reference.read_text()), json.loads(args.candidate.read_text()))
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(result, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write('\n')


if __name__ == '__main__':
    main()
