"""Continuous additive replay of frozen 2022 synthetic responses, not a stateful panel."""
import argparse
import json
from datetime import date
from pathlib import Path
from .backtest_2022_events import ROSTER, POLLS


def project(values):
    ordered = sorted(values, reverse=True)
    rho = max(i for i in range(1, len(values) + 1) if ordered[i-1] - (sum(ordered[:i])-100)/i > 0)
    theta = (sum(ordered[:rho])-100)/rho
    return [max(v-theta, 0) for v in values]


def replay(events, polls, gain=0.5):
    if gain < 0:
        raise ValueError('gain must be nonnegative')
    compatible = sorted((p for p in polls if set(ROSTER) <= set(p['s']) and sum(p['s'][c] for c in ROSTER) > 0), key=lambda p:p['d'])
    if not compatible:
        raise ValueError('no compatible polls')
    dated_events = [e['date'] for e in events if e.get('predictedFullReach') and e.get('source') != 'control']
    if not dated_events:
        raise ValueError('no response events')
    eligible = [p for p in compatible if p['d'] < min(dated_events)]
    if not eligible:
        raise ValueError('no poll before first event')
    first = eligible[-1]
    compatible = [p for p in compatible if p['d'] > first['d']]
    total = sum(first['s'][c] for c in ROSTER)
    baseline = [100 * first['s'][c]/total for c in ROSTER]
    state = baseline[:]
    # Keep only strictly earlier archive dates in the rolling poll comparator.
    prior_by_date = {first['d']: [baseline]}
    usable = sorted((e for e in events if e.get('predictedFullReach') and e.get('source') != 'control' and e['date'] > first['d']), key=lambda e:e['date'])
    cursor = 0
    rows = []
    projections = 0
    for poll in compatible:
        # Poll date is a single archive date, not a known fieldwork window.
        while cursor < len(usable) and usable[cursor]['date'] < poll['d']:
            event = usable[cursor]
            raw = [v + gain * event['predictedFullReach'][c] for c,v in zip(ROSTER,state)]
            adjusted = project(raw)
            projections += int(any(abs(a-b)>1e-8 for a,b in zip(raw,adjusted)))
            state = adjusted
            cursor += 1
        total = sum(poll['s'][c] for c in ROSTER)
        observed = [100*poll['s'][c]/total for c in ROSTER]
        prior_date = max(d for d in prior_by_date if d < poll['d'])
        prior_polls = prior_by_date[prior_date]
        last_poll = [sum(row[i] for row in prior_polls) / len(prior_polls) for i in range(len(ROSTER))]
        mse = lambda prediction: sum((a-b)**2 for a,b in zip(prediction,observed))/len(ROSTER)
        rows.append({'date':poll['d'],'pollster':poll['i'],'eventsApplied':cursor,'replayMSE':mse(state),'noChangeMSE':mse(baseline),'lastPollMSE':mse(last_poll)})
        prior_by_date.setdefault(poll['d'], []).append(observed)
    if not rows:
        raise ValueError('no subsequent compatible polls')
    return {'method':'continuous additive frozen-response replay', 'limitations':'Fixed response vectors were generated from observed pre-event states, not the evolving replay state, and may contain retrospective information. Retrospective synthetic diagnostic; poll dates are not fieldwork or publication windows. The last-poll comparator averages polls on the most recent earlier archive date; actual availability is unknown. Events on the poll date are excluded; same-day events are applied in input order. Projection onto the candidate simplex can change response directions. No withdrawals or exposure dynamics.', 'baselineDate':first['d'], 'gain':gain,'polls':len(rows),'eventsApplied':cursor,'simplexProjections':projections,'meanPollMSE':{k:sum(r[k] for r in rows)/len(rows) for k in ('replayMSE','noChangeMSE','lastPollMSE')},'pollScores':rows}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--responses',type=Path,default=Path('data/trajectories/historical/backtest-2022-v5/summary.json'))
    p.add_argument('--polls',type=Path,default=POLLS)
    p.add_argument('--gain',type=float,default=0.5)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    result=replay(json.loads(a.responses.read_text())['events'],json.loads(a.polls.read_text())['sondages'],a.gain)
    content=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if a.output:
        with a.output.open('x', encoding='utf-8') as output:
            output.write(content)
    else: print(content)
if __name__ == '__main__': main()
