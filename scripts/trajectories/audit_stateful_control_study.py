"""Summarize a frozen stateful control study; raw records stay private."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from scripts.trajectories.stateful_control_study import ROOT, PROMPTS, ORDERS, DRAWS, EVENT_IDS


def tv(a,b):
    if set(a)!=set(b): raise ValueError('choice roster mismatch in audit')
    return .5*sum(abs(a[k]-b[k]) for k in a)


def instant(x): return datetime.fromisoformat(x.replace('Z','+00:00'))


def audit(plan_path, folder):
    plan=json.loads(plan_path.read_text()); result=json.loads((folder/'results.json').read_text())
    if sha256(plan_path.read_bytes()).hexdigest()!=result['planSha256']: raise ValueError('plan hash mismatch')
    logs={}; raw={}; audit_errors=[]
    for prompt in PROMPTS:
        for order in ORDERS:
            stem=f'{prompt}-{order}'
            logs[(prompt,order)]=[json.loads(line) for line in (folder/(stem+'-attempts.jsonl')).read_text().splitlines()]
            for line in (folder/(stem+'-raw.jsonl')).read_text().splitlines():
                record=json.loads(line); rid=record['diagnostics'].get('responseId')
                if not rid or rid in raw: raise ValueError('missing or duplicate raw response ID')
                raw[rid]=record
    valid={}; counts=Counter(); provenance=Counter(); failures=[]
    max_baseline_gap=0.0; max_event_sum_gap=0.0; invalid_event_vectors=Counter(); raw_baseline_mismatches=Counter()
    for call in result['calls']:
        key=(call['prompt'],call['armOrder'],call['draw'],call['event'],call['repetition'])
        if key in valid: raise ValueError('duplicate task')
        group=(call['prompt'],call['armOrder']); log=logs[group]
        start,end=instant(call['startedAt']),instant(call['finishedAt'])
        matched=[entry for entry in log if entry.get('type')=='attempt_started' and start<=instant(entry['startedAt'])<=end]
        attempt_ids={entry['requestAttempt'] for entry in matched}
        terminals=[entry for entry in log if entry.get('requestAttempt') in attempt_ids and entry.get('type')=='attempt_succeeded']
        rid=terminals[-1].get('responseId') if terminals else None
        capture=raw.get(rid)
        counts[(call['prompt'],call['status'])]+=1
        if capture is not None:
            provenance['capturedRaw']+=1
            if capture['armOrder']!=call['armOrder']: audit_errors.append('arm order mismatch')
            paired=[x for x in matched if x.get('requestAttempt')==terminals[-1]['requestAttempt']]
            req=json.dumps({'system':capture['system'],'user':capture['user']},ensure_ascii=False,separators=(',',':')).encode()
            if (len(paired)!=1 or sha256(req).hexdigest()!=paired[0].get('requestSha256')
                or sha256(capture['system'].encode()).hexdigest()!=paired[0].get('promptSha256')):
                audit_errors.append('raw capture prompt or request hash mismatch')
            content=json.loads(capture['user'])
            if content.get('evenement')!={'titre':plan['events'][call['event']]['title'],'description':plan['events'][call['event']]['description']}:
                audit_errors.append('raw capture event differs from frozen plan')
            rawrows={row['personaId']:row for row in capture['rawResponses']}
            if set(rawrows)!=set(plan['draws'][call['draw']]): raise ValueError('raw persona roster mismatch')
            for pid, row in rawrows.items():
                state=plan['draws'][call['draw']][pid]
                expected={k:v/(1-state['other']) for k,v in state.items() if k!='other'}
                gap=max(abs(row['ifNoEvent'][k]-expected[k]) for k in expected)
                max_baseline_gap=max(max_baseline_gap,gap)
                if gap>1e-8: raw_baseline_mismatches[call['prompt']]+=1
                event_gap=abs(sum(row['ifEvent'].values())-1)
                max_event_sum_gap=max(max_event_sum_gap,event_gap)
                if event_gap>1e-6: invalid_event_vectors[call['prompt']]+=1
        if call['status']!='ok':
            failures.append({'prompt':call['prompt'],'armOrder':call['armOrder'],'draw':call['draw'],'event':call['event'],'repetition':call['repetition'],'reason':call.get('error'),'rawCaptured':capture is not None})
            valid[key]=None
            continue
        diag=call['provenance']['diagnostics'][0]
        if (call['provenance'].get('codeVersion')!=plan['codeVersion'] or
            call['provenance'].get('diagnosticPromptVariant')!=call['prompt'] or
            call['provenance'].get('diagnosticArmOrder')!=call['armOrder']):
            audit_errors.append('result code or experimental treatment mismatch')
        if len(terminals)!=1 or rid!=diag.get('responseId') or capture is None:
            audit_errors.append('result to attempt or raw capture mismatch'); valid[key]=None; continue
        corresponding=[x for x in matched if x.get('requestAttempt')==terminals[-1]['requestAttempt']]
        if (len(corresponding)!=1 or corresponding[0].get('requestSha256')!=diag.get('requestSha256')
            or corresponding[0].get('promptSha256')!=diag.get('promptSha256')
            or terminals[-1].get('resolvedModel')!=diag.get('resolvedModel')):
            audit_errors.append('request, prompt or resolved-model mismatch')
        rows={row['personaId']:row for row in capture['rawResponses']}
        if set(rows)!=set(plan['draws'][call['draw']]): raise ValueError('raw persona roster mismatch')
        for pid,row in rows.items():
            state=plan['draws'][call['draw']][pid]
            expected={k:v/(1-state['other']) for k,v in state.items() if k!='other'}
            if set(row['ifNoEvent'])!=set(expected) or max(abs(row['ifNoEvent'][k]-expected[k]) for k in expected)>1e-8:
                audit_errors.append('accepted raw baseline mismatch')
        valid[key]=rows
    expected={(x['prompt'],x['armOrder'],x['draw'],x['event'],x['repetition']) for x in plan['tasks']}
    if set(valid)!=expected: audit_errors.append('completed tasks differ from frozen plan')
    cells=[]
    for prompt in PROMPTS:
        for order in ORDERS:
            for draw in DRAWS:
                for event in EVENT_IDS:
                    pairs=[valid.get((prompt,order,draw,event,r)) for r in (1,2)]
                    row={'prompt':prompt,'armOrder':order,'draw':draw,'event':event,'validCalls':sum(x is not None for x in pairs)}
                    if all(x is not None for x in pairs):
                        p1,p2=pairs
                        row['meanEventTvPp']=100*mean(tv(x['ifEvent'],x['ifNoEvent']) for p in pairs for x in p.values())
                        row['repeatMeanTvPp']=100*mean(tv(p1[p]['ifEvent'],p2[p]['ifEvent']) for p in p1)
                        row['neutralFlag']=event.startswith('neutral_') and row['meanEventTvPp']>plan['tolerances']['neutralCellMeanTvPp']
                        row['repeatFlag']=row['repeatMeanTvPp']>plan['tolerances']['repeatCellMeanTvPp']
                        if event.startswith('named_'):
                            row['meanCandidateDeltaPp']={choice:100*mean(x['ifEvent'][choice]-x['ifNoEvent'][choice] for p in pairs for x in p.values()) for choice in ('philippe','attal','melenchon','le-pen')}
                    cells.append(row)
    summaries={}
    for prompt in PROMPTS:
        selected=[c for c in cells if c['prompt']==prompt]; complete=[c for c in selected if c['validCalls']==2]; neutral=[c for c in complete if c['event'].startswith('neutral_')]
        summaries[prompt]={'okCalls':counts[(prompt,'ok')], 'unavailableCalls':counts[(prompt,'unavailable')],
            'completeCells':len(complete),'incompleteCells':len(selected)-len(complete),
            'neutralCompleteCells':len(neutral),'neutralFlagCells':sum(c['neutralFlag'] for c in neutral),
            'repeatFlagCells':sum(c['repeatFlag'] for c in complete),
            'neutralMeanTvPp':mean(c['meanEventTvPp'] for c in neutral) if neutral else None,
            'repeatMeanTvPp':mean(c['repeatMeanTvPp'] for c in complete) if complete else None,
            'maxRepeatMeanTvPp':max((c['repeatMeanTvPp'] for c in complete),default=None)}
    flat=[x for group in logs.values() for x in group]; starts=[x for x in flat if x['type']=='attempt_started']; succeeded=[x for x in flat if x['type']=='attempt_succeeded']
    models=sorted({x.get('resolvedModel','') for x in succeeded})
    examples=next((x for x in result['calls'] if x['status']=='ok'),None)
    if examples:
        files=examples['provenance']['codeFiles']
        code_mismatches=[x['path'] for x in files if sha256((ROOT/x['path']).read_bytes()).hexdigest()!=x['sha256']]
        encoded=json.dumps(files,ensure_ascii=False,separators=(',',':')).encode()
        if sha256(encoded).hexdigest()!=plan['codeVersion']: audit_errors.append('code fingerprint mismatch')
    else: files=[]; code_mismatches=[]; audit_errors.append('no successful code provenance')
    return {'status':result['status'],'releaseReady':False,'planSha256':result['planSha256'],
        'resultsSha256':sha256((folder/'results.json').read_bytes()).hexdigest(),'taskCount':len(result['calls']),
        'attemptCount':len(starts),'providerSuccessCount':len(succeeded),'providerFailureCount':len([x for x in flat if x['type']=='attempt_failed']),
        'rawCaptureCount':len(raw),'boundRawCaptureCount':provenance['capturedRaw'],
        'rawBaselineMismatchCount':dict(raw_baseline_mismatches),'maximumRawBaselineGap':max_baseline_gap,
        'invalidEventVectorSumCount':dict(invalid_event_vectors),'maximumEventVectorSumGap':max_event_sum_gap,
        'tokenUsage':{key:sum(x.get('usage',{}).get(key,0) for x in succeeded) for key in ('prompt_tokens','completion_tokens','total_tokens')},
        'models':models,'recordedCodeFiles':len(files),'codeFileMismatches':code_mismatches,'auditErrors':audit_errors,
        'tolerances':plan['tolerances'],'summaries':summaries,'failures':failures,'cells':cells,
        'claimBoundary':'Descriptive synthetic controls; not voter validation or a release decision. Missing cells are not zero.'}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--plan',type=Path,required=True); p.add_argument('--results',type=Path,required=True); p.add_argument('--output',type=Path,required=True)
    args=p.parse_args(); value=audit(args.plan,args.results)
    with args.output.open('x') as f: json.dump(value,f,indent=2,allow_nan=False); f.write('\n')
    print(json.dumps({k:value[k] for k in ('status','taskCount','attemptCount','providerSuccessCount','rawCaptureCount','summaries','auditErrors','releaseReady')},indent=2))


if __name__=='__main__': main()
