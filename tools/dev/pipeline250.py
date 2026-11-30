"""Matched, bounded existing workload: actual WGC/OCR/parser + mocked HTTP only."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.5.0'
phase=sys.argv[1];mode=sys.argv[2];label=phase+'-'+mode
sys.path[:0]=[str(QA/'baseline-src') if phase=='before' else str(ROOT),str(Path(__file__).parent)]
import dragonlens
script=Path(__file__).with_name('benchmark_pipeline244.py');source=script.read_text(encoding='utf-8')
source=source.replace("ROOT/'.tools/native-verification/2.4.4'","ROOT/'.tools/native-verification/2.5.0'")
source=source.replace("'ui':{'mode':'user'},","'ui':{'mode':"+repr(mode)+"},'streamer':{'target_latency_ms':"+str(2000 if mode=='streamer' else 0)+"},")
source=source.replace("mode='user',deliberate_delay_ms=0","mode="+repr(mode)+",deliberate_delay_ms="+str(2000 if mode=='streamer' else 0))
source=source.replace("    def json(self):return {'translation':'Őrizd a kaput '+re.search(r'\d+',self.text).group()+'. Ne nyisd ki!'}","    def raise_for_status(self):pass\n    def json(self):return [{'translations':[{'text':'Őrizd a kaput '+re.search(r'\d+',self.text).group()+'. Ne nyisd ki!'}]}]")
source=source.replace("kw['json']['text']","kw['json'][0]['Text']")
source=source.replace("Response(text).json()['translation']","Response(text).json()[0]['translations'][0]['text']")
override=next(line for line in source.splitlines() if line.startswith('OfficialBackend.translate='))
source=source.replace(override,"import dragonlens.credentials as credentials,dragonlens.provider_http as provider_http\ncredentials.read_key=lambda target:'owned-fixture-placeholder' if target and target.endswith('Microsoft') else None\nprovider_http.read_key=credentials.read_key")
begin=source.index('schedule=[]\n');end=source.index('\ndef phrase(',begin)
source=source[:begin]+"schedule=[(warm,1500,repeat) for warm in (False,True) for repeat in range(6)]\n"+source[end:]
source=source.replace("window=MainWindow(settings,runtime,LogTail());window.show()",r'''window=MainWindow(settings,runtime,LogTail());window.show()
window.output.setWindowTitle('DragonLens owned250 '+label)
enqueue=runtime.enqueue_job
def enqueue_measured(key,item):
    number=re.search(r'\d+',item[0]);eid=numbers.get(int(number.group()),0) if number else 0
    job_ids[(key,item[-1])]=eid;mark('stable_accepted',eid)
    return enqueue(key,item)
runtime.enqueue_job=enqueue_measured
pop_job=runtime.pop_job
def pop_measured():
    item=pop_job()
    if item:
        key,payload=item;tls.eid=job_ids.get((key,payload[-1]),getattr(tls,'eid',0));mark('translation_dequeued')
    return item
runtime.pop_job=pop_measured
if settings.get()['ui']['mode']=='streamer':
    uploaded=window.output.surface.present
    def uploaded_measured(hwnd,image):
        result=uploaded(hwnd,image)
        for payload in window.stream_queue.visible.values():
            if payload.get('translation'):
                number=re.search(r'\d+',payload.get('source_text',''))
                eid=numbers.get(int(number.group()),0) if number else 0
                if eid:mark('painted',eid)
        return result
    window.output.surface.present=uploaded_measured
''')
source=source.replace("QTimer.singleShot(2500,finish)","QTimer.singleShot(4500,finish)")
source=source.replace("QTimer.singleShot(100000,finish)","QTimer.singleShot(35000,finish)")
source=source.replace("if 'painted' in item and 'source_painted' in item:item['total_ms']=(item['painted']-item['source_painted'])*1000","if 'painted' in item and 'source_painted' in item:item['total_ms']=(item['painted']-item['source_painted'])*1000-(2000 if settings.get()['ui']['mode']=='streamer' else 0)")
(QA/(label+'-method.json')).write_text(json.dumps(dict(module_root=str(Path(dragonlens.__file__).parent),mock_http_ms=200,real_ocr=True,real_wgc=True,real_backend_parser=True,external_http_calls=0,source_occurrences=36),indent=2),encoding='utf-8')
sys.argv=[str(script),label]
exec(compile(source,str(script),'exec'),{'__file__':str(script),'__name__':'__main__'})
