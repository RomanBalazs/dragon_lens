"""Paired production-worker fixture: offline OCR stub/cache/350ms translator.

Source is synthetic live RGB frames, not OBS/delayed video. Translation workers
are held for1.25s to reproduce queued interval replacement. No UI paint claimed.
"""
from pathlib import Path
import sys,time,threading,json,hashlib
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));OUT=ROOT/'.tools/native-verification/2.4.6'
label=sys.argv[1]
if label.startswith('baseline'):sys.path.insert(0,str(OUT/'baseline-src'))
from dragonlens import monitor_runtime as module
from dragonlens.monitor_runtime import DesktopRuntime
from dragonlens.settings import Settings
from dragonlens.translate import GoogleBackend
from dragonlens.ocr import OCRResult
from dragonlens.streamer import SubtitleQueue
from PIL import Image
from unittest.mock import patch

def digest(text):return hashlib.sha256(text.encode()).hexdigest()[:12]
gate=threading.Event();calls=[];service=[];lock=threading.Lock()
original=DesktopRuntime.translate_loop
def held(runtime):
    while not runtime.stopping.is_set() and not gate.wait(.02):pass
    if not runtime.stopping.is_set():original(runtime)
class OCR:
    name='owned scripted OCR'
    def read_result(self,image):
        frame,row=image.getpixel((0,0))[:2]
        if 30<=frame<35:text=''
        else:
            number=100 if frame<5 or frame>=35 else 200 if frame<10 else 300
            text=f'Speaker{row}: Keep gate {number} closed.'
            if frame==14:text=f'Speaker{row}: Keep gate'
            if frame==18:raise OSError('Owned transient OCR failure')
        return OCRResult(text)
    def close(self):pass
def translated(backend,text):
    with lock:calls.append(dict(at=time.perf_counter(),text_id=digest(text)))
    time.sleep(.35);return 'Árvíztűrő '+digest(text)
settings=Settings(ROOT/'.runtime'/('streamer246-'+label));settings.update({'ui':{'mode':'streamer'},'streamer':{'target_latency_ms':2000},'capture_mode':'monitor','google_notice_seen':True,'poll_interval_sec':.1})
with patch.object(DesktopRuntime,'capture_loop',lambda runtime:runtime.stopping.wait()),patch.object(DesktopRuntime,'translate_loop',held),patch.object(module,'create_backend',lambda _:OCR()),patch.object(GoogleBackend,'translate',translated):
    runtime=DesktopRuntime(settings);runtime.translator.clear();base=runtime.translator.translate
    def dispatch(text,*args,**kw):
        entry=dict(at=time.perf_counter(),text_id=digest(text));service.append(entry)
        result=base(text,*args,**kw);entry['cache_hit']=result[1];return result
    runtime.translator.translate=dispatch
    for row in range(3):runtime.state['regions'][str(row)]=dict(runtime.region_state(str(row),'fixture',str(row),True),rect=(0,row*100,640,80))
    runtime.start();q=SubtitleQueue();began=time.perf_counter();cpu=time.process_time();index=0;transitions=[];seen={};accepted={}
    try:
        while time.perf_counter()-began<6.4:
            now=time.perf_counter();elapsed=now-began
            if elapsed>=1.25:gate.set()
            if index<40 and elapsed>=index*.1:
                crops=[(str(row),Image.new('RGB',(640,80),(index,row,0))) for row in range(3)]
                runtime.publish(runtime.frames,'fixture',(crops,now,settings.get(),runtime.epoch));index+=1
            state=runtime.snapshot()
            for key,r in state['regions'].items():
                for event in r['events']:
                    if event.get('stable_ts'):accepted[(key,event['event_id'])]=dict(start=event['capture_ts']-began,end=event['end_ts']-began if event['end_ts'] else None,ready=bool(event['translation']))
                    q.submit_event(key,event,2000)
            q.drain(2000)
            for key,item in q.visible.items():
                token=(item.get('event_id'),bool(item['translation']))
                if token!=seen.get(key):transitions.append(dict(at=elapsed,region=key,event_id=item.get('event_id'),translated=bool(item['translation'])));seen[key]=token
            time.sleep(.005)
        result=dict(label=label,mock_provider_ms=350,initial_worker_hold_ms=1250,latency_ms=2000,regions=3,
            source='owned live frames,100ms cadence;4 source occurrences/ROI',real_network_calls=0,obs_calls=0,
            dispatches=service,backend_calls=calls,cache_hits=sum(e.get('cache_hit',False) for e in service),
            accepted=[dict(region=k[0],event_id=k[1],**v) for k,v in accepted.items()],scheduler_transitions=transitions,
            translated_occurrences=len({(e['region'],e['event_id']) for e in transitions if e['translated']}),expected_occurrences=12,
            scheduler_expired=q.expired,scheduler_drops=q.timeline_drops,runtime_diagnostics=runtime.snapshot()['diagnostics'],
            cpu_sec=time.process_time()-cpu,wall_sec=time.perf_counter()-began,actual_paint_verified=False)
    finally:gate.set();runtime.shutdown()
(OUT/(label+'-worker-replay.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in ('dispatches','backend_calls','accepted','scheduler_transitions')}),flush=True)
