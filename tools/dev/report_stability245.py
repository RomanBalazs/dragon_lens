"""Summarize retained offline evidence; no capture, network or user dialogue."""
from pathlib import Path
import json,math,hashlib,collections
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'.tools/native-verification/2.4.5'
from probe_background245 import caption

def read(name):return json.loads((OUT/name).read_text(encoding='utf-8'))
def digest(text):return hashlib.sha256(' '.join(text.split()).encode()).hexdigest()[:12]
def timing(values):
    values=sorted(values)
    return dict(n=len(values),p50=values[len(values)//2] if values else None,p95=values[max(0,math.ceil(len(values)*.95)-1)] if values else None)

native=read('native-background-samples.json')
report={'native':{},'replays':{},'benchmarks':{}}
for back in ('none','translucent','opaque'):
    rows=[r for r in native['rows'] if r['back']==back]
    text=[r for r in rows if r['expected']]
    report['native'][back]=dict(samples=len(rows),caption_samples=len(text),caption_exact=sum(r['exact'] for r in text),
        false_blanks=sum(r['false_blank'] for r in text),blank_samples=len(rows)-len(text),blank_exact=sum(r['exact'] for r in rows if not r['expected']),
        clean=sum(r['raw_clean'] for r in rows),ocr_ms=timing([(r['ocr_end']-r['ocr_start'])*1000 for r in rows]))
report['native_resources']={k:native[k] for k in ('cpu_sec','wall_sec','feedback','confidence_exposed')}

for label in ('baseline-release','after-release','baseline-raw','after-release-raw','after-deadline','after-deadline-raw'):
    d=read(label+'-lifecycle.json');trials=[]
    for trial in range(6):
        allrows=[r for r in d['transitions'] if r['trial']==trial]
        n=allrows[0]['regions'];back=allrows[0]['back'];captions=[]
        for region in range(n):
            rows=[r for r in allrows if r['region']==str(region)]
            for event,start,end,frame in ((1,.4,3.4,4),(2,3.4,6.4,34),(3,7.,7.5,70),(4,7.5,8.,75)):
                expected=digest(caption(frame)[1])
                sequence=[r for r in rows if start<=r['at']<end]
                # Reconstruct held states, rather than counting diagnostic records as repaint events.
                prior=[r for r in rows if r['at']<=start]
                held=prior[-1] if prior else None
                segments=[];stamp=start
                for r in sequence:
                    if held is not None:segments.append((stamp,r['at'],held))
                    held=r;stamp=r['at']
                if held is not None:segments.append((stamp,end,held))
                correct=[r for a,b,r in segments if r['visible'] and r['ocr_id']==expected and b>a]
                first=next((a for a,b,r in segments if r['visible'] and r['ocr_id']==expected and b>a),None)
                # After first correct paint, count actual unavailable/wrong intervals before the next genuine source boundary.
                lost=sum(max(0,b-max(a,first)) for a,b,r in segments if first is not None and (not r['visible'] or r['ocr_id']!=expected))
                unique=lambda field:len({json.dumps(r[field],sort_keys=True) for r in correct})
                anchors=[g[:2] for r in correct for g in r['geometry']]
                axis_span=[max(x[i] for x in anchors)-min(x[i] for x in anchors) for i in (0,1)] if anchors and all(len(r['geometry'])==1 for r in correct) else None
                captions.append(dict(region=region,event=event,painted=first is not None,first_paint_ms=(first-start)*1000 if first is not None else None,
                    lost_after_first_ms=lost*1000,accepted_generations=len({r['generation'] for r in correct}),
                    wording_ids=unique('translation_id'),layouts=unique('geometry'),styles=unique('style_id'),anchor_span_single_line=axis_span))
        # Real blank at 6.4 s; report observed end, do not erase failures or infer a source clock from wall time.
        clear=[]
        for region in range(n):
            rows=[r for r in allrows if r['region']==str(region)]
            previous=next((r for r in reversed(rows) if r['at']<6.4),None)
            ended=next((r for r in rows if 6.4<=r['at']<7. and not r['visible']),None)
            clear.append((ended['at']-6.4)*1000 if ended and previous and previous['visible'] else None)
        stats=next((s for s in d.get('trials',[]) if s['trial']==trial),{})
        trials.append(dict(regions=n,back=back,captions=captions,clear_from_true_blank_ms=clear,resources=stats))
    report['replays'][label]=dict(dispatches=len(d['dispatches']),backend_calls=len(d['requests']),
        cache_hits=sum(bool(r.get('cache_hit')) for r in d['dispatches']),cpu_sec=d['cpu_sec'],wall_sec=d['wall_sec'],trials=trials)

for label in ('baseline-speed','after-speed','after-speed-fixed','after-speed-lazy','after-speed-final','after-speed-deadline'):
    d=read(label+'-pipeline.json')
    stages={}
    for name,a,b in [('capture','source_painted','capture_available'),('ocr_queue','capture_available','ocr_start'),
                     ('ocr','ocr_start','ocr_end'),('added_stability','ocr_end','stable_accepted'),
                     ('ready_to_paint','translation_ready','painted')]:
        stages[name]=timing([(r[b]-r[a])*1000 for r in d['events'] if a in r and b in r])
    report['benchmarks'][label]={k:d[k] for k in ('cache','cold','counts','cpu_sec','wall_sec')}
    report['benchmarks'][label].update(cadence={str(c):dict(collections.Counter(r['status'] for r in d['events'] if r['cadence_ms']==c)) for c in (250,500,1000,1500)},
        ocr_exact=sum(r.get('ocr_exact') is True for r in d['events']),events=len(d['events']),stages_ms=stages)
(OUT/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('RAW:',report['native'])
for label,d in report['replays'].items():
    print(label,'dispatch/backend',d['dispatches'],d['backend_calls'],'CPU/wall',d['cpu_sec'],d['wall_sec'])
    for t in d['trials']:
        long=[c for c in t['captions'] if c['event'] in (1,2)]
        print(t['regions'],t['back'],'painted',sum(c['painted'] for c in t['captions']),'/',len(t['captions']),
            'long lost ms',round(sum(c['lost_after_first_ms'] for c in long)),
            'long layouts/wordings',[(c['layouts'],c['wording_ids']) for c in long], 'clear',t['clear_from_true_blank_ms'])
print('See summary.json for all per-caption and stage metrics; no sample is filtered from the source evidence.')
