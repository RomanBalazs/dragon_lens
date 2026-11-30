"""Paired-stage summaries from existing owned fixture artifacts; no network."""
from pathlib import Path
import json,math,statistics
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'.tools/native-verification/2.4.4'
STAGES={
 'source_to_capture':('source_painted','capture_available'),
 'availability_to_mailbox':('capture_available','mailbox_published'),
 'mailbox_to_ocr_dequeue':('mailbox_published','ocr_dequeued'),
 'ocr_dispatch':('ocr_dequeued','ocr_start'), 'ocr_execution':('ocr_start','ocr_end'),
 'stability':('ocr_end','stable_accepted'), 'translation_queue':('translation_queued','translation_dequeued'),
 'cache_lookup':('cache_lookup_start','cache_lookup_end'),
 'provider_gate':('provider_queued','provider_acquired'), 'http_lease':('lease_queued','lease_acquired'),
 'http':('http_start','http_end'), 'cache_write':('cache_write_start','cache_write_end'),
 'completion_dispatch':('translation_ready','completion_dispatched'),
 'gui_dispatch':('completion_dispatched','render_submitted'), 'paint':('render_submitted','painted'),
 'accepted_to_paint':('stable_accepted','painted'),'source_to_paint':('source_painted','painted')}
def stats(values):
    values=sorted(values)
    return dict(n=len(values),p50_ms=values[len(values)//2],p95_ms=values[math.ceil(len(values)*.95)-1]) if values else dict(n=0)
def summary(label):
    data=json.loads((OUT/(label+'-pipeline.json')).read_text(encoding='utf-8'));events=data['events']
    result={key:data[key] for key in ('counts','wall_sec','cpu_sec','backend')}
    result.update(total_events=len(events),ocr_exact=sum(e.get('ocr_exact',False) for e in events),
        painted=sum('painted' in e for e in events),
        accepted_not_painted=sum(e['status']=='accepted_not_painted' for e in events),
        skipped_before_acceptance=sum(e['status']=='skipped_before_acceptance' for e in events))
    for kind in ('cache','cold'):
        rows=[e for e in events if e.get('cache_hit')==(kind=='cache') and 'painted' in e]
        result[kind]={name:stats((e[b]-e[a])*1000 for e in rows if a in e and b in e) for name,(a,b) in STAGES.items()}
        internal=[]
        for event in rows:
            excluded=[]
            for stage in ('provider_gate','http_lease','http'):
                a,b=STAGES[stage]
                if a in event and b in event:excluded.append((event[a],event[b]))
            excluded.sort();union=[]
            for a,b in excluded:
                if union and a<=union[-1][1]:union[-1]=(union[-1][0],max(b,union[-1][1]))
                else:union.append((a,b))
            internal.append((event['painted']-event['source_painted']-sum(b-a for a,b in union))*1000)
        result[kind]['internal_excluding_provider_union']=stats(internal)
    result['cadences']={str(ms):dict(events=sum(e['cadence_ms']==ms for e in events),painted=sum(e['cadence_ms']==ms and 'painted' in e for e in events),
        total=stats(e['total_ms'] for e in events if e['cadence_ms']==ms and 'total_ms' in e)) for ms in (250,500,1000,1500)}
    return result
result=dict(baseline=summary('baseline'),after=summary('after-isolated'),
 percentile_method='p50 upper middle as original fixture; p95 nearest rank',
 notes=['QPC native source Qt paint completion to overlay Qt paint completion, not photons.',
 'Fixed corpus: 96 changes/three regions, real Windows OCR, owned 200 ms mock HTTP. No live API.',
 'The prewarm two-line pattern has a fixed offset: only 16 of 48 nominal warm keys match. Compare actual hits, not wanted_cache.',
 'Preliminary first-attempt attribution is invalid. after-final overlapped tests and is excluded. after-isolated is the final paired run.',
 'Stage percentiles overlap and must not be added. Internal time subtracts the UNION of measured provider gate, session lease and HTTP intervals for each event.',
 'Google batch/pacing/backoff covered by separate fake-clock tests, not by the mock Microsoft timing fixture.'])
(OUT/'paired-summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({name:{k:result[name][k] for k in ('painted','ocr_exact','accepted_not_painted','skipped_before_acceptance','cpu_sec','wall_sec')} for name in ('baseline','after')}))
for name in ('baseline','after'):
    for kind in ('cache','cold'):
        print(name,kind,json.dumps({stage:result[name][kind][stage] for stage in ('source_to_paint','accepted_to_paint','internal_excluding_provider_union')}))
