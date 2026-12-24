"""Audit bounded representation study; output only aggregates and cell diagnostics."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean

from scripts.trajectories.simplex_representation_study import ROOT, METHODS, DRAWS, EVENTS


def tv(a,b):
    if set(a)!=set(b): raise ValueError('choice roster mismatch')
    return .5*sum(abs(a[k]-b[k]) for k in a)


def instant(x): return datetime.fromisoformat(x.replace('Z','+00:00'))


def audit(plan_path, folder):
    plan=json.loads(plan_path.read_text()); result=json.loads((folder/'results.json').read_text())
    if sha256(plan_path.read_bytes()).hexdigest()!=result['planSha256']: raise ValueError('plan hash mismatch')
    logs={}; raw={}; errors=[]; counts=Counter(); failures=[]; calls={}; input_hashes={}
    max_sum_error=0.; min_share=1.; max_other_gap=0.; baseline_gap=0.; reconstruction_gap=0.; zero_transfers=0; raw_count=Counter()
    for method in METHODS:
        for draw in DRAWS:
            stem=f'{method}-{draw}'; logs[(method,draw)]=[json.loads(x) for x in (folder/(stem+'-attempts.jsonl')).read_text().splitlines()]
            for line in (folder/(stem+'-raw.jsonl')).read_text().splitlines():
                record=json.loads(line); rid=record['diagnostics'].get('responseId')
                if not rid or rid in raw: raise ValueError('missing or duplicate raw response ID')
                raw[rid]=record
    for call in result['calls']:
        key=(call['method'],call['draw'],call['event'],call['repetition'])
        if key in calls: raise ValueError('duplicate task')
        method,draw=call['method'],call['draw']; log=logs[(method,draw)]
        start,end=instant(call['startedAt']),instant(call['finishedAt'])
        starts=[x for x in log if x.get('type')=='attempt_started' and start<=instant(x['startedAt'])<=end]
        numbers={x['requestAttempt'] for x in starts}
        terminals=[x for x in log if x.get('type')=='attempt_succeeded' and x['requestAttempt'] in numbers]
        rid=terminals[-1].get('responseId') if terminals else None; capture=raw.get(rid)
        counts[(method,call['status'])]+=1
        if capture:
            raw_count[method]+=1
            paired=[x for x in starts if x['requestAttempt']==terminals[-1]['requestAttempt']]
            request=json.dumps({'system':capture['system'],'user':capture['user']},ensure_ascii=False,separators=(',',':')).encode()
            if len(paired)!=1 or sha256(request).hexdigest()!=paired[0].get('requestSha256') or sha256(capture['system'].encode()).hexdigest()!=paired[0].get('promptSha256'):
                errors.append('raw capture prompt or request hash mismatch')
            user=json.loads(capture['user']); event=plan['events'][call['event']]
            if user.get('evenement')!={'titre':event['title'],'description':event['description']}: errors.append('event mismatch')
            input_hashes[key]=sha256(capture['user'].encode()).hexdigest()
            values=capture.get('rawTransfers') if method.startswith('simplex') else capture.get('rawResponses')
            rows={v['personaId']:v for v in values}
            if set(rows)!=set(plan['draws'][draw]): raise ValueError('raw persona roster mismatch')
        else: rows={}
        if call['status']!='ok':
            failures.append({'method':method,'draw':draw,'event':call['event'],'repetition':call['repetition'],'reason':call.get('error'),'rawCaptured':bool(capture)})
            calls[key]=None; continue
        diag=call['provenance']['diagnostics'][0]
        if (len(terminals)!=1 or rid!=diag.get('responseId') or capture is None or
            call['provenance'].get('codeVersion')!=plan['codeVersion'] or call['provenance'].get('diagnosticPromptVariant')!=method):
            errors.append('result provenance or capture mismatch'); calls[key]=None; continue
        expected_order='constructed_baseline' if method.startswith('simplex') else 'control_first'
        if capture['armOrder']!=expected_order or call['provenance'].get('diagnosticArmOrder')!=expected_order:
            errors.append('representation arm order mismatch')
        if starts[-1].get('requestSha256')!=diag.get('requestSha256') or starts[-1].get('promptSha256')!=diag.get('promptSha256') or terminals[-1].get('resolvedModel')!=diag.get('resolvedModel'):
            errors.append('result request, prompt or model mismatch')
        responses=call['responses']; inputs=plan['draws'][draw]
        if set(responses)!=set(inputs): raise ValueError('returned persona roster mismatch')
        for pid,current in inputs.items():
            out=responses[pid]; row=rows[pid]; represented=1-current['other']
            if set(out)!=set(current) or any(not math.isfinite(x) or x<0 for x in out.values()): errors.append('invalid reconstructed output')
            max_sum_error=max(max_sum_error,abs(sum(out.values())-sum(current.values())))
            min_share=min(min_share,min(out.values())); max_other_gap=max(max_other_gap,abs(out['other']-current['other']))
            if method.startswith('simplex'):
                source,dest,fraction=row['sourceChoice'],row['destinationChoice'],row['transferFraction']
                if source not in current or dest not in current or 'other' in (source,dest) or not isinstance(fraction,(int,float)) or not math.isfinite(fraction) or not 0<=fraction<=1:
                    errors.append('invalid raw transfer'); continue
                expected=dict(current)
                if source!=dest:
                    amount=current[source]*fraction; expected[source]-=amount; expected[dest]+=amount
                if fraction==0 or source==dest or current[source]==0: zero_transfers+=1
            else:
                no=row['ifNoEvent']; base={k:v/represented for k,v in current.items() if k!='other'}
                baseline_gap=max(baseline_gap,max(abs(no[k]-base[k]) for k in base))
                event=row['ifEvent']; total=sum(event.values())
                expected={k:(event[k]/total*represented if k!='other' else current['other']) for k in current}
            reconstruction_gap=max(reconstruction_gap,max(abs(out[k]-expected[k]) for k in current))
        calls[key]=responses
    expected={(x['method'],x['draw'],x['event'],x['repetition']) for x in plan['tasks']}
    if set(calls)!=expected: errors.append('completed tasks differ from frozen plan')
    if max_sum_error>1e-8 or min_share<0 or max_other_gap>1e-12 or reconstruction_gap>1e-8 or baseline_gap>1e-8:
        errors.append('response reconstruction invariant failed')
    matched_input_pairs=0; matching_inputs=0
    for draw in DRAWS:
        for event in EVENTS:
            for rep in (1,2):
                a=input_hashes.get((METHODS[0],draw,event,rep)); b=input_hashes.get((METHODS[1],draw,event,rep))
                if a and b: matched_input_pairs+=1; matching_inputs+=a==b
    if matching_inputs!=matched_input_pairs: errors.append('methods received different user payloads')
    cells=[]
    for method in METHODS:
        for draw in DRAWS:
            for event in EVENTS:
                pair=[calls.get((method,draw,event,r)) for r in (1,2)]
                cell={'method':method,'draw':draw,'event':event,'validCalls':sum(x is not None for x in pair)}
                if all(x is not None for x in pair):
                    states=plan['draws'][draw]
                    cell['meanEventTvPp']=100*mean(tv(x[p],states[p])/(1-states[p]['other']) for x in pair for p in states)
                    cell['repeatMeanTvPp']=100*mean(tv(pair[0][p],pair[1][p])/(1-states[p]['other']) for p in states)
                    cell['neutralFlag']=event.startswith('neutral_') and cell['meanEventTvPp']>plan['tolerances']['neutralCellMeanTvPp']
                    cell['repeatFlag']=cell['repeatMeanTvPp']>plan['tolerances']['repeatCellMeanTvPp']
                    cell['identityPersonaCalls']=sum(tv(x[p],states[p])<=1e-8 for x in pair for p in states)
                cells.append(cell)
    summaries={}
    for method in METHODS:
        allcells=[c for c in cells if c['method']==method]; complete=[c for c in allcells if c['validCalls']==2]; neutral=[c for c in complete if c['event'].startswith('neutral_')]; named=[c for c in complete if c['event'].startswith('named_')]
        summaries[method]={'okCalls':counts[(method,'ok')],'unavailableCalls':counts[(method,'unavailable')],
          'completeCells':len(complete),'incompleteCells':len(allcells)-len(complete),
          'neutralCompleteCells':len(neutral),'neutralFlagCells':sum(c['neutralFlag'] for c in neutral),
          'repeatFlagCells':sum(c['repeatFlag'] for c in complete),'namedCompleteCells':len(named),
          'neutralMeanTvPp':mean(c['meanEventTvPp'] for c in neutral) if neutral else None,
          'repeatMeanTvPp':mean(c['repeatMeanTvPp'] for c in complete) if complete else None,
          'namedMeanTvPp':mean(c['meanEventTvPp'] for c in named) if named else None,
          'maxRepeatMeanTvPp':max((c['repeatMeanTvPp'] for c in complete),default=None)}
    flat=[x for group in logs.values() for x in group]; started=[x for x in flat if x['type']=='attempt_started']; succeeded=[x for x in flat if x['type']=='attempt_succeeded']
    example=next((x for x in result['calls'] if x['status']=='ok'),None); files=example['provenance']['codeFiles'] if example else []
    mismatches=[x['path'] for x in files if sha256((ROOT/x['path']).read_bytes()).hexdigest()!=x['sha256']]
    if not files or sha256(json.dumps(files,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()!=plan['codeVersion']: errors.append('code fingerprint mismatch')
    return {'status':result['status'],'releaseReady':False,'planSha256':result['planSha256'],'resultsSha256':sha256((folder/'results.json').read_bytes()).hexdigest(),
      'taskCount':len(result['calls']),'attemptCount':len(started),'providerSuccessCount':len(succeeded),'providerFailureCount':len([x for x in flat if x['type']=='attempt_failed']),
      'rawCaptureCount':len(raw),'rawCaptureCountByMethod':dict(raw_count),'matchedUserPayloadPairs':matched_input_pairs,'identicalUserPayloadPairs':matching_inputs,
      'tokenUsage':{k:sum(x.get('usage',{}).get(k,0) for x in succeeded) for k in ('prompt_tokens','completion_tokens','total_tokens')},
      'models':sorted({x.get('resolvedModel','') for x in succeeded}),'recordedCodeFiles':len(files),'codeFileMismatches':mismatches,
      'maximumOutputSumDifference':max_sum_error,'minimumOutputShare':min_share,'maximumOtherDifference':max_other_gap,'maximumBaselineGap':baseline_gap,'maximumReconstructionGap':reconstruction_gap,
      'zeroOrIdentityTransfers':zero_transfers,'auditErrors':errors,'tolerances':plan['tolerances'],'summaries':summaries,'failures':failures,'cells':cells,
      'claimBoundary':'Exploratory synthetic controls; not voter validation, calibration, or a release decision. Missing cells are not zero.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--results',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); value=audit(a.plan,a.results)
    with a.output.open('x') as f: json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:value[k] for k in ('status','taskCount','attemptCount','rawCaptureCount','summaries','auditErrors','releaseReady')},indent=2))


if __name__=='__main__': main()
