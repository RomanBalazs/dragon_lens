"""Sanitized paired metric aggregation. Complete raw events stay beside it."""
from pathlib import Path
import json,math,collections,hashlib
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.7'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def stats(values):
    v=sorted(values)
    return dict(n=len(v),p50=v[len(v)//2] if v else None,p95=v[max(0,math.ceil(.95*len(v))-1)] if v else None,
                max=max(v) if v else None)
report=dict(native={},latency={},lifecycle={},worker={},resources={})
for path in QA.glob('*-background.json'):
    d=read(path);group={}
    for back in ('none','translucent','opaque'):
        rows=[r for r in d['rows'] if r['back']==back];text=[r for r in rows if r['expected']]
        group[back]=dict(n=len(rows),caption_samples=len(text),caption_exact=sum(r['exact'] for r in text),
            false_blanks=sum(r['false_blank'] for r in rows),blank_exact=sum(r['exact'] for r in rows if not r['expected']),
            clean_frames=sum(r['raw_clean'] for r in rows),ocr_ms=stats([(r['ocr_end']-r['ocr_start'])*1000 for r in rows]))
    report['native'][path.stem]=dict(groups=group,feedback=d['feedback'],cpu_sec=d['cpu_sec'],wall_sec=d['wall_sec'])
for path in QA.glob('*-pipeline.json'):
    d=read(path)
    report['latency'][path.stem]={k:d[k] for k in ('cache','cold','counts','cpu_sec','wall_sec')}
    report['latency'][path.stem].update(ocr_exact=sum(e.get('ocr_exact') is True for e in d['events']),events=len(d['events']),
        cadence={str(c):dict(collections.Counter(e['status'] for e in d['events'] if e['cadence_ms']==c)) for c in (250,500,1000,1500)},
        accepted_to_paint_ms=stats([(e['painted']-e['stable_accepted'])*1000 for e in d['events'] if 'painted' in e and 'stable_accepted' in e]),
        ready_to_paint_ms=stats([(e['painted']-e['translation_ready'])*1000 for e in d['events'] if 'painted' in e and 'translation_ready' in e]))
for path in QA.glob('*-worker-replay.json'):
    d=read(path);report['worker'][path.stem]={k:d[k] for k in ('translated_occurrences','expected_occurrences','cache_hits','cpu_sec','wall_sec')}
    report['worker'][path.stem].update(service_calls=len(d['dispatches']),backend_calls=len(d['backend_calls']),actual_paint_verified=d['actual_paint_verified'])
for path in QA.glob('*-resources.json'):report['resources'][path.stem]=read(path)
for path in QA.glob('*-lifecycle.json'):
    d=read(path);trials=[]
    for trial in range(6):
        rows=[r for r in d['transitions'] if r['trial']==trial];n=rows[0]['regions'];captions=[];clear=[]
        for region in range(n):
            selected=[r for r in rows if r['region']==str(region)]
            for eid,start,end in ((1,.4,3.4),(2,3.4,6.4),(3,7.,7.5),(4,7.5,8.)):
                # Digest is normalized exactly like the recorded tracker text.
                text=('Maya: We should use gate 101 now.' if eid==1 else
                      'Maya: We should use gate 102 now. Do not open the second door.' if eid==2 else 'Go!' if eid==3 else 'No!')
                expected=hashlib.sha256(text.encode()).hexdigest()[:12]
                prior=next((r for r in reversed(selected) if r['at']<=start),None)
                segments=[];at=start;held=prior
                for row in [r for r in selected if start<=r['at']<end]:
                    if held is not None:segments.append((at,row['at'],held))
                    held=row;at=row['at']
                if held is not None:segments.append((at,end,held))
                correct=[(a,b,r) for a,b,r in segments if r['visible'] and r['ocr_id']==expected and b>a]
                first=correct[0][0] if correct else None
                lost=sum(max(0,b-max(a,first)) for a,b,r in segments if first is not None and (not r['visible'] or r['ocr_id']!=expected))
                captions.append(dict(region=region,event=eid,painted=first is not None,first_paint_ms=(first-start)*1000 if first is not None else None,
                    lost_after_first_ms=lost*1000,wordings=len({r['translation_id'] for _,_,r in correct}),
                    layouts=len({json.dumps(r['geometry']) for _,_,r in correct}),styles=len({r['style_id'] for _,_,r in correct})))
            previous=next((r for r in reversed(selected) if r['at']<6.4),None)
            blank=next((r for r in selected if 6.4<=r['at']<7 and not r['visible']),None)
            clear.append((blank['at']-6.4)*1000 if previous and previous['visible'] and blank else None)
        trials.append(dict(regions=n,back=rows[0]['back'],captions=captions,clear_from_true_blank_ms=clear))
    report['lifecycle'][path.stem]=dict(dispatches=len(d['dispatches']),backend_calls=len(d['requests']),
        cache_hits=sum(bool(r.get('cache_hit')) for r in d['dispatches']),trials=trials,cpu_sec=d['cpu_sec'],wall_sec=d['wall_sec'])
(QA/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k in ('native','latency','worker')},indent=2))
