"""Audit one private ensemble operations pilot without publishing persona data."""
from __future__ import annotations

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from scripts.trajectories.investigate_stateful_responses import ROOT
from scripts.trajectories.simplex_ensemble import average_simplex_responses


def instant(x):return datetime.fromisoformat(x.replace('Z','+00:00'))


def estimated_standard_cost(inputs, cached, writes, outputs):
    if any(type(x) is not int or x < 0 for x in (inputs, cached, writes, outputs)) or cached + writes > inputs:
        raise ValueError('incompatible token accounting')
    return ((inputs-cached-writes)*.10+cached*.01+writes*.125+outputs*.50)/1_000_000


def audit(plan_path, folder):
    plan=json.loads(plan_path.read_text()); result=json.loads((folder/'result.json').read_text())
    if sha256(plan_path.read_bytes()).hexdigest()!=result['planSha256']:raise ValueError('plan hash mismatch')
    for name in ('attempts.jsonl','raw.jsonl'):
        if sha256((folder/name).read_bytes()).hexdigest()!=result.get(name+'Sha256'):raise ValueError('audit file hash mismatch')
    logs=[json.loads(line) for line in (folder/'attempts.jsonl').read_text().splitlines()]
    captures=[json.loads(line) for line in (folder/'raw.jsonl').read_text().splitlines()]
    starts={x['requestAttempt']:x for x in logs if x['type']=='attempt_started'}
    success={x['requestAttempt']:x for x in logs if x['type']=='attempt_succeeded'}
    errors=[]; reconstructed=[]; raw_by_id={}
    for capture in captures:
        rid=capture['diagnostics'].get('responseId')
        if not rid or rid in raw_by_id:raise ValueError('missing or duplicate raw response ID')
        raw_by_id[rid]=capture
    members=result.get('provenance',{}).get('members',[])
    if result.get('status')!='completed_operational_pilot' or len(members)!=3:errors.append('incomplete or unsuccessful pilot')
    ids=set(); request_hashes=set();models=set();prompts=set();code_versions=set()
    for member in members:
        diag=member['diagnostics'][0];rid=diag['responseId'];ids.add(rid);models.add(member['model']);prompts.add(member['promptSha256']);code_versions.add(member['codeVersion'])
        found=[n for n,x in success.items() if x.get('responseId')==rid]
        if len(found)!=1 or rid not in raw_by_id:errors.append('response ID not bound');continue
        n=found[0]; capture=raw_by_id[rid]; req=json.dumps({'system':capture['system'],'user':capture['user']},ensure_ascii=False,separators=(',',':')).encode(); reqhash=sha256(req).hexdigest();request_hashes.add(reqhash)
        if (starts[n]['requestSha256']!=reqhash or diag['requestSha256']!=reqhash or
            starts[n]['promptSha256']!=sha256(capture['system'].encode()).hexdigest() or diag['promptSha256']!=starts[n]['promptSha256']
            or success[n]['resolvedModel']!=diag['resolvedModel'] or member['codeVersion']!=plan['codeVersion']):errors.append('request, prompt, model or code mismatch')
        user=json.loads(capture['user']); event=plan['event']
        if user['evenement']!={'titre':event['title'],'description':event['description']} or capture['armOrder']!='constructed_baseline':errors.append('event or baseline treatment mismatch')
        rows={x['personaId']:x for x in capture['rawTransfers']}
        if set(rows)!=set(plan['states']):errors.append('persona roster mismatch');continue
        sample={}
        for pid,current in plan['states'].items():
            row=rows[pid];source,dest,fraction=row['sourceChoice'],row['destinationChoice'],row['transferFraction']
            if source not in current or dest not in current or 'other' in (source,dest) or not isinstance(fraction,(int,float)) or not 0<=fraction<=1:raise ValueError('invalid raw transfer')
            value=dict(current)
            if source!=dest:
                amount=current[source]*fraction;value[source]-=amount;value[dest]+=amount
            sample[pid]=value
        reconstructed.append(sample)
    max_gap=None
    if len(reconstructed)==3:
        expected=average_simplex_responses(plan['states'],reconstructed,expected_count=3)
        max_gap=max(abs(expected[p][k]-result['response'][p][k]) for p in expected for k in expected[p])
        if max_gap>1e-8:errors.append('reconstructed ensemble differs')
    if len(ids)!=3 or len(request_hashes)!=1 or len(models)!=1 or len(prompts)!=1 or code_versions!={plan['codeVersion']}:errors.append('member independence or configuration mismatch')
    files=members[0]['codeFiles'] if members else []
    bad_files=[x['path'] for x in files if sha256((ROOT/x['path']).read_bytes()).hexdigest()!=x['sha256']]
    if not files or sha256(json.dumps(files,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()!=plan['codeVersion']:errors.append('code fingerprint mismatch')
    python_paths = {'scriptSha256':'scripts/trajectories/ensemble_operational_pilot.py',
        'wrapperSha256':'scripts/trajectories/experimental_simplex_ensemble.py',
        'ensembleSha256':'scripts/trajectories/simplex_ensemble.py',
        'bridgeSha256':'scripts/trajectories/persona_panel.py'}
    bad_python=[path for key,path in python_paths.items() if sha256((ROOT/path).read_bytes()).hexdigest()!=plan[key]]
    if bad_python: errors.append('frozen Python code mismatch')
    durations=[(instant(success[n]['finishedAt'])-instant(starts[n]['startedAt'])).total_seconds() for n in sorted(success)]
    usage=[x.get('usage',{}) for x in success.values()]; inputs=sum(x.get('prompt_tokens',0) for x in usage); outputs=sum(x.get('completion_tokens',0) for x in usage)
    cached=sum(x.get('prompt_tokens_details',{}).get('cached_tokens',0) for x in usage);writes=sum(x.get('prompt_tokens_details',{}).get('cache_write_tokens',0) for x in usage);uncached=inputs-cached-writes
    if uncached<0:raise ValueError('incompatible token accounting')
    # Public standard list prices per million tokens, checked 2026-12-17. This
    # is an assumption, not a billing record; cache-write lifetime is assumed 30m.
    estimate=estimated_standard_cost(inputs,cached,writes,outputs)
    return {'status':result['status'],'releaseReady':False,'voterEvaluationStatus':'not_assessed',
      'planSha256':result['planSha256'],'resultSha256':sha256((folder/'result.json').read_bytes()).hexdigest(),
      'providerAttempts':len(starts),'providerSuccesses':len(success),'providerFailures':len([x for x in logs if x['type']=='attempt_failed']),
      'memberCount':len(members),'distinctResponseIds':len(ids),'sameRequestHashes':len(request_hashes)==1,'rawCaptureCount':len(captures),
      'models':sorted(models),'recordedCodeFiles':len(files),'codeFileMismatches':bad_files,'pythonCodeMismatches':bad_python,'maxReconstructionGap':max_gap,'auditErrors':errors,
      'sessionWallSeconds':result['sessionWallSeconds'],'responderWallSeconds':result.get('responderWallSeconds'),
      'individualProviderSeconds':durations,'medianProviderSeconds':median(durations) if durations else None,
      'tokenUsage':{'input':inputs,'cachedInput':cached,'cacheWrite':writes,'otherInput':uncached,'output':outputs,'total':inputs+outputs},
      'costEstimate':{'amountUsd':estimate,'currency':'USD','basis':'standard public list rates; 30-minute cache writes if any; excludes taxes, account contracts, regional and service-tier premiums; not a bill',
        'ratesPerMillion':{'input':.10,'cachedInput':.01,'cacheWrite30m':.125,'output':.50},'ratesChecked':'2026-12-17',
        'source':'https://developers.openai.com/api/docs/models/gpt-6-luna'},
      'claimBoundary':'One synthetic four-person batch; no held-out voter accuracy, production latency distribution or verified billing.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',type=Path,required=True);p.add_argument('--results',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args(); value=audit(a.plan,a.results)
    with a.output.open('x') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:value[k] for k in ('status','voterEvaluationStatus','providerAttempts','sessionWallSeconds','responderWallSeconds','tokenUsage','costEstimate','auditErrors','releaseReady')},indent=2))


if __name__=='__main__':main()
