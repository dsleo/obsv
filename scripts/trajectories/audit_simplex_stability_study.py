"""Audit frozen simplex ensemble study; no persona data in summary."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean

from scripts.trajectories.simplex_stability_study import ROOT,DRAWS,EVENTS,category
from scripts.trajectories.simplex_ensemble import average_simplex_responses


def tv(a,b):
    if set(a)!=set(b): raise ValueError('choice roster mismatch')
    return .5*sum(abs(a[k]-b[k]) for k in a)


def instant(x):return datetime.fromisoformat(x.replace('Z','+00:00'))


def audit(plan_path,folder):
    plan=json.loads(plan_path.read_text()); result=json.loads((folder/'results.json').read_text())
    if sha256(plan_path.read_bytes()).hexdigest()!=result['planSha256']:raise ValueError('plan hash mismatch')
    logs={};raw={};errors=[];calls={};counts=Counter();failures=[]; user_hashes={}; response_ids={};prompt_hashes={}
    max_reconstruction=0.;max_mass=0.;max_other=0.;minimum=1.;transfer_identity=0
    for draw in DRAWS:
        for cat in ('neutral','named'):
            stem=f'{draw}-{cat}'; logs[(draw,cat)]=[json.loads(x) for x in (folder/(stem+'-attempts.jsonl')).read_text().splitlines()]
            for line in (folder/(stem+'-raw.jsonl')).read_text().splitlines():
                rec=json.loads(line);rid=rec['diagnostics'].get('responseId')
                if not rid or rid in raw:raise ValueError('missing or duplicate raw response ID')
                raw[rid]=rec
    for call in result['calls']:
        key=(call['draw'],call['event'],call['repetition'])
        if key in calls:raise ValueError('duplicate task')
        draw,event=call['draw'],call['event'];log=logs[(draw,category(event))]
        start,end=instant(call['startedAt']),instant(call['finishedAt'])
        starts=[x for x in log if x.get('type')=='attempt_started' and start<=instant(x['startedAt'])<=end]
        nums={x['requestAttempt'] for x in starts};terms=[x for x in log if x.get('type')=='attempt_succeeded' and x['requestAttempt'] in nums]
        rid=terms[-1].get('responseId') if terms else None;capture=raw.get(rid);counts[call['status']]+=1
        if capture:
            counts['rawBound']+=1
            paired=[x for x in starts if x['requestAttempt']==terms[-1]['requestAttempt']]
            req=json.dumps({'system':capture['system'],'user':capture['user']},ensure_ascii=False,separators=(',',':')).encode()
            if len(paired)!=1 or sha256(req).hexdigest()!=paired[0].get('requestSha256') or sha256(capture['system'].encode()).hexdigest()!=paired[0].get('promptSha256'):
                errors.append('raw capture prompt or request hash mismatch')
            user=json.loads(capture['user']); target=plan['events'][event]
            if user.get('evenement')!={'titre':target['title'],'description':target['description']} or capture['armOrder']!='constructed_baseline':errors.append('event or constructed-baseline mismatch')
            user_hashes[key]=sha256(capture['user'].encode()).hexdigest()
            rows={v['personaId']:v for v in capture['rawTransfers']}
            if set(rows)!=set(plan['draws'][draw]):raise ValueError('raw persona roster mismatch')
        else: rows={}
        if call['status']!='ok':
            failures.append({'draw':draw,'event':event,'repetition':call['repetition'],'reason':call.get('error'),'rawCaptured':bool(capture)})
            calls[key]=None;continue
        diag=call['provenance']['diagnostics'][0]
        if (len(terms)!=1 or rid!=diag.get('responseId') or capture is None or call['provenance'].get('codeVersion')!=plan['codeVersion']
            or call['provenance'].get('diagnosticPromptVariant')!='simplex_transfer_exploratory' or call['provenance'].get('diagnosticArmOrder')!='constructed_baseline'):
            errors.append('result provenance or capture mismatch');calls[key]=None;continue
        paired=[x for x in starts if x['requestAttempt']==terms[-1]['requestAttempt']]
        if len(paired)!=1 or paired[0].get('requestSha256')!=diag.get('requestSha256') or paired[0].get('promptSha256')!=diag.get('promptSha256') or terms[-1].get('resolvedModel')!=diag.get('resolvedModel'):
            errors.append('result request, prompt or model mismatch')
        response_ids[key]=rid;prompt_hashes[key]=diag['promptSha256']
        outputs=call['responses'];states=plan['draws'][draw]
        if set(outputs)!=set(states):raise ValueError('returned persona roster mismatch')
        for pid,current in states.items():
            row=rows[pid];out=outputs[pid];source,dest,fraction=row['sourceChoice'],row['destinationChoice'],row['transferFraction']
            if set(out)!=set(current) or source not in current or dest not in current or 'other' in (source,dest) or not isinstance(fraction,(int,float)) or not math.isfinite(fraction) or not 0<=fraction<=1:
                errors.append('invalid transfer or output roster');continue
            expected=dict(current)
            if source!=dest:
                amount=current[source]*fraction;expected[source]-=amount;expected[dest]+=amount
            if fraction==0 or source==dest or current[source]==0:transfer_identity+=1
            max_reconstruction=max(max_reconstruction,max(abs(expected[k]-out[k]) for k in current))
            max_mass=max(max_mass,abs(sum(out.values())-sum(current.values())))
            max_other=max(max_other,abs(out['other']-current['other']));minimum=min(minimum,min(out.values()))
        calls[key]=outputs
    expected={(x['draw'],x['event'],x['repetition']) for x in plan['tasks']}
    if set(calls)!=expected:errors.append('completed tasks differ from frozen plan')
    if max_reconstruction>1e-8 or max_mass>1e-8 or max_other>1e-12 or minimum<0:errors.append('single-response invariant failed')
    cells=[];max_ensemble_mass=0.;max_ensemble_other=0.;min_ensemble=1.
    for draw in DRAWS:
        for event in EVENTS:
            keys=[(draw,event,i) for i in range(1,7)];samples=[calls.get(k) for k in keys];states=plan['draws'][draw]
            cell={'draw':draw,'event':event,'validCalls':sum(x is not None for x in samples)}
            if all(x is not None for x in samples):
                if len({user_hashes[k] for k in keys})!=1 or len({prompt_hashes[k] for k in keys})!=1 or len({response_ids[k] for k in keys})!=6:
                    errors.append('cell repetitions do not have matching inputs or distinct response IDs')
                first=average_simplex_responses(states,samples[:3],expected_count=3)
                second=average_simplex_responses(states,samples[3:],expected_count=3)
                for out in (first,second):
                    for pid in states:
                        max_ensemble_mass=max(max_ensemble_mass,abs(sum(out[pid].values())-sum(states[pid].values())))
                        max_ensemble_other=max(max_ensemble_other,abs(out[pid]['other']-states[pid]['other']))
                        min_ensemble=min(min_ensemble,min(out[pid].values()))
                single_a,single_b=samples[0],samples[3]
                cell['singleRepeatTvPp']=100*mean(tv(single_a[p],single_b[p])/(1-states[p]['other']) for p in states)
                cell['ensembleRepeatTvPp']=100*mean(tv(first[p],second[p])/(1-states[p]['other']) for p in states)
                cell['singleMeanMovementTvPp']=100*mean(tv(x[p],states[p])/(1-states[p]['other']) for x in (single_a,single_b) for p in states)
                cell['ensembleMeanMovementTvPp']=100*mean(tv(x[p],states[p])/(1-states[p]['other']) for x in (first,second) for p in states)
                cell['singleRepeatFlag']=cell['singleRepeatTvPp']>plan['comparison']['repeatVariationFlagPp']
                cell['ensembleRepeatFlag']=cell['ensembleRepeatTvPp']>plan['comparison']['repeatVariationFlagPp']
                cell['singleNeutralFlag']=event.startswith('neutral_') and cell['singleMeanMovementTvPp']>plan['comparison']['neutralMovementFlagPp']
                cell['ensembleNeutralFlag']=event.startswith('neutral_') and cell['ensembleMeanMovementTvPp']>plan['comparison']['neutralMovementFlagPp']
            cells.append(cell)
    if max_ensemble_mass>1e-8 or max_ensemble_other>1e-12 or min_ensemble<0:errors.append('ensemble invariant failed')
    summaries={}
    for cat in ('neutral','named'):
        rows=[x for x in cells if category(x['event'])==cat]; complete=[x for x in rows if x['validCalls']==6]
        single=mean(x['singleRepeatTvPp'] for x in complete) if complete else None
        ensemble=mean(x['ensembleRepeatTvPp'] for x in complete) if complete else None
        summaries[cat]={'completeCells':len(complete),'incompleteCells':len(rows)-len(complete),'singleMeanRepeatTvPp':single,'ensembleMeanRepeatTvPp':ensemble,
          'meanReductionPp':single-ensemble if single is not None else None,'relativeReduction':(single-ensemble)/single if single else None,
          'singleRepeatFlags':sum(x['singleRepeatFlag'] for x in complete),'ensembleRepeatFlags':sum(x['ensembleRepeatFlag'] for x in complete),
          'singleNeutralFlags':sum(x['singleNeutralFlag'] for x in complete),'ensembleNeutralFlags':sum(x['ensembleNeutralFlag'] for x in complete),
          'improvedCells':sum(x['ensembleRepeatTvPp']<x['singleRepeatTvPp']-1e-10 for x in complete),
          'worsenedCells':sum(x['ensembleRepeatTvPp']>x['singleRepeatTvPp']+1e-10 for x in complete),
          'tiedCells':sum(abs(x['ensembleRepeatTvPp']-x['singleRepeatTvPp'])<=1e-10 for x in complete)}
    # Post-hoc descriptive decomposition: counts can overlap and are not
    # independent observations or tests of why the model changed its output.
    transfer_variability=Counter()
    for draw in DRAWS:
        for event in EVENTS:
            if category(event)!='named': continue
            keys=[(draw,event,i) for i in range(1,7)]
            if not all(calls.get(k) is not None for k in keys): continue
            for pid,state in plan['draws'][draw].items():
                rows=[next(row for row in raw[response_ids[k]]['rawTransfers'] if row['personaId']==pid) for k in keys]
                pairs=set(); identity=False; fractions=[]
                for row in rows:
                    source,dest,fraction=row['sourceChoice'],row['destinationChoice'],row['transferFraction']
                    if fraction>0 and source!=dest and state[source]>0:
                        pairs.add((source,dest)); fractions.append(fraction)
                    else: identity=True
                transfer_variability['personaEventContexts']+=1
                if len(pairs)>1: transfer_variability['multipleNonzeroSourceDestinationPairs']+=1
                if identity and pairs: transfer_variability['bothIdentityAndNonzero']+=1
                if len(pairs)==1 and len(fractions)>1 and max(fractions)-min(fractions)>1e-12:
                    transfer_variability['oneNonzeroPairVaryingFraction']+=1
                if not pairs: transfer_variability['alwaysIdentity']+=1
    flat=[x for group in logs.values() for x in group];starts=[x for x in flat if x['type']=='attempt_started'];ok=[x for x in flat if x['type']=='attempt_succeeded']
    example=next((x for x in result['calls'] if x['status']=='ok'),None);files=example['provenance']['codeFiles'] if example else []
    mismatches=[x['path'] for x in files if sha256((ROOT/x['path']).read_bytes()).hexdigest()!=x['sha256']]
    if not files or sha256(json.dumps(files,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()!=plan['codeVersion']:errors.append('code fingerprint mismatch')
    return {'status':result['status'],'releaseReady':False,'planSha256':result['planSha256'],'resultsSha256':sha256((folder/'results.json').read_bytes()).hexdigest(),
      'taskCount':len(result['calls']),'okCalls':counts['ok'],'unavailableCalls':counts['unavailable'],'attemptCount':len(starts),'providerSuccessCount':len(ok),
      'providerFailureCount':len([x for x in flat if x['type']=='attempt_failed']),'rawCaptureCount':len(raw),'rawBoundCount':counts['rawBound'],
      'tokenUsage':{k:sum(x.get('usage',{}).get(k,0) for x in ok) for k in ('prompt_tokens','completion_tokens','total_tokens')},
      'models':sorted({x.get('resolvedModel','') for x in ok}),'recordedCodeFiles':len(files),'codeFileMismatches':mismatches,'auditErrors':errors,
      'maxSingleReconstructionGap':max_reconstruction,'maxSingleMassGap':max_mass,'maxSingleOtherGap':max_other,'minSingleShare':minimum,
      'maxEnsembleMassGap':max_ensemble_mass,'maxEnsembleOtherGap':max_ensemble_other,'minEnsembleShare':min_ensemble,'identityTransfers':transfer_identity,
      'comparison':plan['comparison'],'summaries':summaries,'postHocTransferVariability':dict(transfer_variability),'failures':failures,'cells':cells,
      'claimBoundary':'Small synthetic study: repeat stability is not voter accuracy; missing cells are not zero and release remains closed.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--results',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();value=audit(a.plan,a.results)
    with a.output.open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:value[k] for k in ('status','taskCount','okCalls','unavailableCalls','attemptCount','summaries','auditErrors','releaseReady')},indent=2))


if __name__=='__main__':main()
