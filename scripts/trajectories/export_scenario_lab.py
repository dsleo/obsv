"""Export three verified offline 2027 scenario runs as a persona-free UI artifact.

The input runs must use the same path and baseline, with zero/half/full reach.
An unavailable event makes selected-path values unavailable from that week on.
This export never opens the release gate and never substitutes missing effects.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import gzip
from hashlib import sha256
import json
from pathlib import Path

from scripts.trajectories.coupled_simulation import _hash_json
from scripts.trajectories.persona_panel import replay_panel_trace

ROOT=Path(__file__).resolve().parents[2]
CASES={'none':0.0,'half':0.5,'full':1.0}


def verify_weekly(record):
    previous=record['baseline']['shares']
    for index,week in enumerate(record['weekly']):
        if week['weekIndex']!=index or any(abs(week.get('sharesBeforeFade',week['sharesBefore'])[k]-previous[k])>1e-8 for k in previous):
            raise ValueError('weekly start does not match preceding state')
        rows=[row for row in record['eventTrace'] if row['weekIndex']==index]
        if week['eventOccurrenceIds']!=[row['occurrenceId'] for row in rows]:
            raise ValueError('weekly event inventory differs from trace')
        expected=rows[-1]['sharesAfter'] if rows else week['sharesBefore']
        if set(week['sharesAfter'])!=set(expected) or any(abs(week['sharesAfter'][k]-expected[k])>1e-8 for k in expected):
            raise ValueError('weekly end does not match event trace')
        previous=week['sharesAfter']


def scenario_metadata(summary, info):
    # Older frozen runs may not have recorded these settings.
    return {'seed': info.get('seed'), 'impactGain': summary.get('impactGain')}


def export(dirs):
    cases={}; reference_path=None; reference_baseline=None; reference_zero=None; reference_start=None; reference_panel=None; reference_exposure=None
    for name,rate in CASES.items():
        root=dirs[name]
        summary=json.loads((root/'summary.json').read_text())
        if (summary.get('releaseReady') is not False or type(summary.get('onlineObsvEnabled')) is not bool
            or summary.get('opinionStateMode')!='stateful_persona_panel' or summary.get('pathCount')!=1
            or summary.get('exposurePlanStatus')!='scenario_assumption'
            or summary.get('exposureScenario')!=name or summary.get('exposureAssumedReachRate')!=rate):
            raise ValueError(f'{name}: incompatible or non-diagnostic run')
        info=summary['paths'][0]; filename=info['file']
        if Path(filename).name!=filename: raise ValueError('invalid path filename')
        raw=(root/filename).read_bytes()
        pair=json.loads(gzip.decompress(raw))
        if pair.get('recordHash')!=info['recordHash'] or _hash_json({k:v for k,v in pair.items() if k!='recordHash'})!=pair['recordHash']:
            raise ValueError('pair record hash mismatch')
        selected,zero=pair['selected'],pair['zeroPersuasion']
        for record in (selected,zero):
            if _hash_json({k:v for k,v in record.items() if k!='recordHash'})!=record.get('recordHash'):
                raise ValueError('path record hash mismatch')
        for record in (selected,zero):
            replay_panel_trace(record)
            verify_weekly(record)
        if selected['eventPath']!=zero['eventPath'] or not pair['pathComparison']['samePath']:
            raise ValueError('zero comparator must use the identical full event path')
        if selected.get('persuasionEnabled') is not True or zero.get('persuasionEnabled') is not False:
            raise ValueError('selected and zero comparator modes are required')
        for row in zero['eventTrace']:
            transition=row['response']['transition']
            if transition.get('kind')=='persona_panel_update':
                raise ValueError('zero comparator contains an ordinary panel update')
            if not row.get('structuralTransitions') and any(abs(row['sharesBefore'][k]-row['sharesAfter'][k])>1e-8 for k in row['sharesBefore']):
                raise ValueError('zero comparator contains an ordinary share change')
        selected_panel=selected['scenarioInputs']['personaPanel']['initialFingerprint']
        if zero['scenarioInputs']['personaPanel']['initialFingerprint']!=selected_panel:
            raise ValueError('zero comparator panel differs')
        baseline=selected['baseline']; path=selected['eventPath']; zweeks=zero['weekly']
        if zero['baseline']!=baseline: raise ValueError('zero comparator baseline differs')
        if reference_path is None:
            reference_path,reference_baseline,reference_zero,reference_start=path,baseline,zweeks,summary['start']
            reference_panel=(selected_panel,summary['personaPanelSha256'],summary['baselineSha256'],summary['impactLibrarySha256'])
            reference_exposure=summary['exposurePlanSha256']
        elif (path!=reference_path or baseline!=reference_baseline or zweeks!=reference_zero or summary['start']!=reference_start
              or (selected_panel,summary['personaPanelSha256'],summary['baselineSha256'],summary['impactLibrarySha256'])!=reference_panel or summary['exposurePlanSha256']!=reference_exposure):
            raise ValueError('reach cases must share an exact path, panel, exposure plan, baseline and zero comparator')
        if len(path)!=len(selected['eventTrace']) or len(selected['weekly'])!=len(zweeks):
            raise ValueError('path, trace or weekly record is incomplete')
        events=[]; first_unavailable=None
        for event,row in zip(path,selected['eventTrace']):
            if any(row.get(k)!=v for k,v in event.items()):raise ValueError('event trace does not match path')
            status=row['response']['status']; transition=row['response']['transition']
            if status=='impact_unavailable':
                display='unavailable'; first_unavailable=event['weekIndex'] if first_unavailable is None else first_unavailable
            elif status in ('structural_transfer_only','roster_transition_only'):display='structural'
            elif event.get('impactIntensity')=='zero':display='zero_control'
            elif transition.get('kind')=='persona_panel_update' and transition.get('exposedPersonaCount')==0:display='not_exposed'
            elif status=='selected_obsv_panel_response':display='applied'
            else:raise ValueError(f'unrecognized response status {status!r}')
            events.append({'id':event['occurrenceId'],'week':event['weekIndex'],'order':event['order'],
              'type':event['eventType'],'actors':event['actors'],'targets':event['targets'],
              'intensity':event.get('impactIntensity'),'status':display})
        coverage=summary['coverage']
        if sum(x['status']=='unavailable' for x in events)!=coverage['unavailableImpactCount']:
            raise ValueError('unavailable coverage does not match event trace')
        weeks=[]
        for index,(week,zw) in enumerate(zip(selected['weekly'],zweeks)):
            if week['weekIndex']!=index or zw['weekIndex']!=index:raise ValueError('weekly order mismatch')
            weeks.append({'week':index,'weekStart':(date.fromisoformat(summary['start'])+timedelta(weeks=index)).isoformat(),
              'zeroShares':zw['sharesAfter'],
              'selectedShares':None if first_unavailable is not None and index>=first_unavailable else week['sharesAfter']})
        cases[name]={'assumedReach':rate,**scenario_metadata(summary,info),'status':summary['status'],'modelResponses':summary['onlineObsvEnabled'] or summary.get('obsvCacheOnly', False),
          'responseFormat':summary.get('obsvResponseFormat'),'fixedEventPath':summary.get('fixedEventPath',False),'weeklyRetention':summary.get('persuasionWeeklyRetention',1.0),'unavailableCount':coverage['unavailableImpactCount'],
          'firstUnavailableWeek':first_unavailable,'events':events,'weeks':weeks,
          'provenance':{'recordHash':pair['recordHash'],'compressedSha256':sha256(raw).hexdigest(),
                        'panelSha256':summary['personaPanelSha256'],'exposurePlanSha256':summary['exposurePlanSha256'],
                        'baselineSha256':summary['baselineSha256'],'impactLibrarySha256':summary['impactLibrarySha256']}}
    assert reference_baseline is not None
    meta=reference_baseline['metadata']
    return {'schemaVersion':1,'releaseReady':False,'label':'Conditional scenario; not an election forecast',
      'start':reference_start,'baseline':{'shares':reference_baseline['shares'],'asOf':meta['asOf'],
        'sources':[{'name':x['name'],'url':x['url'],'fieldwork':x['fieldwork']} for x in meta['provenance']['sources']]},
      'cases':cases}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in CASES:parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    # ponytail: freshness gate reads only the feed's `through` stamp; the explorer's path does not ingest events.
    parser.add_argument('--event-decisions',type=Path,default=Path('data/event-decisions.json'))
    parser.add_argument('--allow-stale-feed',action='store_true')
    args=parser.parse_args()
    feed_through=json.loads(args.event_decisions.read_text(encoding='utf-8'))['through']
    today=datetime.now(ZoneInfo('Europe/Paris')).date()
    if date.fromisoformat(feed_through[:10])<today-timedelta(days=1) and not args.allow_stale_feed:
        parser.error(f'event feed ends {feed_through[:10]}, before {today}; run npm run data:collect or pass --allow-stale-feed')
    result=export({name:getattr(args,name) for name in CASES})
    result['eventsThrough']=feed_through
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'output':str(args.output),'cases':{k:v['unavailableCount'] for k,v in result['cases'].items()},'releaseReady':False}))


if __name__=='__main__':main()
