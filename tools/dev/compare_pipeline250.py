"""Derive honest local processing/viewer metrics from the matched raw traces."""
from pathlib import Path
from collections import Counter
import json,math,statistics
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.5.0'
def stats(values):
    values=sorted(values)
    return dict(n=len(values),p50_ms=statistics.median(values),p95_ms=values[math.ceil(len(values)*.95)-1],min_ms=min(values),max_ms=max(values),stdev_ms=statistics.stdev(values)) if values else dict(n=0)
reports={};comparisons=[]
for mode in ('user','streamer'):
    for phase in ('before','after'):
        label=phase+'-'+mode;raw=json.loads((QA/(label+'-pipeline.json')).read_text(encoding='utf-8'))
        events=raw['events'];metrics={}
        for kind in (False,True):
            group=[e for e in events if e.get('cache_hit') is kind]
            definitions={
                'processing_ms':('capture_available','translation_ready'),
                'source_to_native_paint_ms':('source_painted','painted'),
                'ready_to_paint_ms':('translation_ready','painted'),
                'http_ms':('http_start','http_end'),
                'ocr_end_to_accept_ms':('ocr_end','stable_accepted')}
            computed={name:stats([(e[b]-e[a])*1000 for e in group if a in e and b in e]) for name,(a,b) in definitions.items()}
            if kind:computed['http_ms']=stats([0. for e in group])
            if mode=='streamer':computed['paint_minus_L_ms']=stats([(e['painted']-e['source_painted'])*1000-2000 for e in group if 'painted' in e])
            metrics['cache' if kind else 'cold']=computed
        reports[label]=dict(source_occurrences=len(events),accepted=sum('stable_accepted' in e for e in events),painted=sum('painted' in e for e in events),statuses=dict(Counter(e['status'] for e in events)),calls=raw['counts'],metrics=metrics)
    for group in ('cold','cache'):
        # Streamer's residual subtracts deliberate L; it is not processing time.
        for metric in ('processing_ms','source_to_native_paint_ms'):
            for percentile in ('p50_ms','p95_ms'):
                before=reports['before-'+mode]['metrics'][group][metric][percentile]
                after=reports['after-'+mode]['metrics'][group][metric][percentile]
                change=(after/before-1)*100
                comparisons.append(dict(mode=mode,group=group,metric=metric,percentile=percentile,before_ms=before,after_ms=after,change_percent=change,within_10_percent=change<=10))
result=dict(method='One before/after run per mode; 36 occurrences, 18 cold+18 cache, real WGC/WindowsOCR/native upload, mocked200ms HTTP; not live provider or OBS latency.',reports=reports,comparisons=comparisons,target_passed=all(c['within_10_percent'] for c in comparisons),reruns=0)
(QA/'latency-comparison.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
