"""Owned WGC/Windows-OCR/QPC benchmark; deterministic 200 ms HTTP, no live API.

This is a development fixture, never imported by the portable application.
The same script is run before and after production changes. JSON contains event
IDs/spans and counters, not user dialogue, credentials or window selectors.
"""
from pathlib import Path
import copy,functools,inspect,json,os,re,sys,threading,time
from contextlib import contextmanager
from collections import OrderedDict

ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPainter,QColor,QFontDatabase
from PySide6.QtWidgets import QApplication
from dragonlens import monitor_runtime as module,http_sessions
from dragonlens.monitor_runtime import DesktopRuntime,LogTail
from dragonlens.desktop_ui import MainWindow
from dragonlens.settings import Settings
from dragonlens.paths import ASSETS
from dragonlens.windows import enumerate_windows,client_rect
from dragonlens.monitors import enumerate_monitors
from dragonlens.glossary import Glossary
from dragonlens.ocr import OCRResult
from dragonlens.overlay import OverlayWindow
from dragonlens.provider_http import OfficialBackend
from source_fixture import Source,TEXTS

clock=time.perf_counter; label=sys.argv[1] if len(sys.argv)>1 else 'baseline'
OUT=ROOT/'.tools/native-verification/2.4.4'; OUT.mkdir(parents=True,exist_ok=True)
app=QApplication([])
for font in ASSETS.glob('*.ttf'):QFontDatabase.addApplicationFont(str(font))
events={}; numbers={}; lock=threading.RLock(); tls=threading.local(); current=[0,0,0]
counts={'ocr':0,'http':0,'inflight':0,'peak_http':0}; backend_names=set()
def event(eid=None):return events.get(eid if eid is not None else getattr(tls,'eid',None))
def mark(name,eid=None):
    with lock:
        item=event(eid)
        if item is not None:item.setdefault(name,clock())
def marker(image):
    pixel=image.convert('RGB').getpixel((1,1))
    return pixel[0] if pixel[1:]==(1,1) else 0

class Scene(Source):
    def paintEvent(self,e):
        super().paintEvent(e)
        painter=QPainter(self); painter.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF())
        for row,eid in enumerate(current):
            # Low-contrast moving background and an owned dark event marker.
            for x in range(15,self.rectangle[2]-15,24):
                painter.fillRect(QRectF(x,30+row*210,12,18),QColor('#17283F' if int(clock()*20+x)%2 else '#132030'))
            painter.fillRect(QRectF(15,30+row*210,4,4),QColor(eid,1,1))
        painter.end()
        for eid in current:
            if eid:mark('source_painted',eid)

import windows_capture
native_event=windows_capture.WindowsCapture.event
def native_wrapper(capture,callback):
    if callback.__name__=='on_frame_arrived':
        owner=inspect.getclosurevars(callback).nonlocals.get('self')
        @functools.wraps(callback)
        def wrapped(*args):
            received=clock(); previous=owner.sequence; result=callback(*args)
            if owner.sequence!=previous and owner.image is not None:
                available=clock()
                with lock:
                    for row in range(3):
                        rgb=owner.image.getpixel((16,31+row*210)); eid=rgb[0] if rgb[1:]==(1,1) else 0
                        if eid in events:
                            events[eid].setdefault('capture_received',received)
                            events[eid].setdefault('capture_available',available)
                            native=getattr(args[0],'timespan',0)/10_000_000
                            if -.05<=received-native<=2:events[eid].setdefault('native_frame_time',native)
            return result
        return native_event(capture,wrapped)
    return native_event(capture,callback)
windows_capture.WindowsCapture.event=native_wrapper

factory=module.create_backend
class OCR:
    def __init__(self,backend):self.backend=backend;self.name=backend.name
    def read_result(self,image):
        eid=marker(image); tls.ocr_eid=eid; mark('ocr_start',eid)
        try:
            result=self.backend.read_result(image); backend_names.add(self.backend.name)
            with lock:
                counts['ocr']+=1
                if eid in events:
                    events[eid]['ocr_exact']=re.sub(r'\s+',' ',result.text).strip()==events[eid]['expected']
            return result
        finally:mark('ocr_end',eid)
    def close(self):
        if hasattr(self.backend,'close'):self.backend.close()
module.create_backend=lambda config:OCR(factory(config))
module.enumerate_windows=lambda:enumerate_windows(exclude_own=False)

class Response:
    status_code=200
    def __init__(self,text):self.text=text
    def json(self):return {'translation':'Őrizd a kaput '+re.search(r'\d+',self.text).group()+'. Ne nyisd ki!'}
class Session:
    def post(self,url,**kw):
        mark('http_start')
        with lock:counts['http']+=1; counts['inflight']+=1;counts['peak_http']=max(counts['peak_http'],counts['inflight'])
        try:time.sleep(.2);return Response(kw['json']['text'])
        finally:
            mark('http_end')
            with lock:counts['inflight']-=1
http_sessions.requests.Session=Session;http_sessions._pools={}
lease=http_sessions.lease
@contextmanager
def measured_lease(provider):
    mark('lease_queued')
    with lease(provider) as session:
        mark('lease_acquired');yield session
http_sessions.lease=measured_lease
OfficialBackend.translate=lambda self,text:http_sessions.post('microsoft','https://fixture.invalid',json={'text':text}).json()['translation']
import dragonlens.translation_router as router_module
router_module.available=lambda name,providers:name=='microsoft'

settings=Settings(ROOT/'.runtime'/('pipeline244-'+label))
settings.update({'ui_language':'hu','google_notice_seen':True,'translate_backend':'microsoft','translate_provider_explicit':True,
 'capture_mode':'window','window_sources':{},'selected_window':'','minimize_to_tray':False,'poll_interval_sec':.2,'stability_frames':2,
 'game_style_enabled':False,'style_manual_override':True,'ui':{'mode':'user'},
 'overlay':{'font_family':'Arial','font_size_px':34,'font_weight':400,'mode':'cover','background_opacity':1.}})
settings.glossary_path().write_text('# Controlled fixture\n',encoding='utf-8')
TEXTS[:]=['','',''];source=Scene(enumerate_monitors()[0]);source.setWindowTitle('DragonLens owned QPC 244 fixture');source.show()
runtime=DesktopRuntime(settings)
class Memory(OrderedDict):
    def get(self,*args):
        mark('memory_lookup_start');value=super().get(*args);mark('memory_lookup_end')
        if value is not None:mark('cache_lookup_end')
        return value
class Database:
    def __init__(self,connection):self.connection=connection
    def __getattr__(self,name):return getattr(self.connection,name)
    def execute(self,sql,*args):
        read=sql.startswith('SELECT value')
        mark('sqlite_lookup_start' if read else 'cache_write_start')
        cursor=self.connection.execute(sql,*args)
        if read:mark('sqlite_lookup_end');mark('cache_lookup_end')
        return cursor
    def commit(self):
        result=self.connection.commit();mark('cache_write_end');return result
class Gate:
    def __init__(self):self.semaphore=threading.BoundedSemaphore(3)
    def __enter__(self):mark('provider_queued');self.semaphore.acquire();mark('provider_acquired')
    def __exit__(self,*args):self.semaphore.release()
runtime.translator.memory=Memory(runtime.translator.memory)
runtime.translator.db=Database(runtime.translator.db)
runtime.translator.gates['microsoft']=Gate()
job_ids={}
class Jobs(dict):
    def __setitem__(self,key,value):
        number=re.search(r'\d+',value[0]);eid=numbers.get(int(number.group()),0) if number else 0
        job_ids[key]=eid;mark('stable_accepted',eid);mark('translation_queued',eid)
        return super().__setitem__(key,value)
    def pop(self,key,*args):
        tls.eid=job_ids.pop(key,0);mark('translation_dequeued');return super().pop(key,*args)
runtime.jobs=Jobs()
publish=runtime.publish
def published(box,key,item):
    if box is runtime.frames:
        for region,image in item[0]:mark('mailbox_published',marker(image))
    return publish(box,key,item)
runtime.publish=published
pop=runtime.pop
def popped(box,*args):
    result=pop(box,*args)
    if result and box is runtime.frames:
        for region,image in result[1][0]:mark('ocr_dequeued',marker(image))
    return result
runtime.pop=popped
translate=runtime.translator.translate
def translated(text,config,glossary,backend=None):
    mark('cache_lookup_start')
    try:
        result=translate(text,config,glossary,backend)
        item=event()
        if item is not None:item['cache_hit']=result[1]
        mark('translation_ready');return result
    finally:mark('service_end')
runtime.translator.translate=translated
present=OverlayWindow.present_region
def presented(self,state,*args):
    if state.get('translation'):
        eid=state.get('_bench_eid')
        if eid:mark('render_submitted',eid)
    return present(self,state,*args)
OverlayWindow.present_region=presented
region_factory=runtime.region_state
class Region(dict):
    def update(self,*args,**kwargs):
        data=dict(*args,**kwargs)
        if data.get('translation'):
            self['_bench_eid']=getattr(tls,'eid',None);mark('completion_dispatched')
        return super().update(data)
runtime.region_state=lambda *args:Region(region_factory(*args))
rendered=runtime.rendered
def painted(key,generation,started):
    rendered(key,generation,started)
    state=runtime.snapshot()['regions'].get(key)
    if state and state['generation']==generation:mark('painted',state.get('_bench_eid'))
runtime.rendered=painted
window=MainWindow(settings,runtime,LogTail());window.show()
schedule=[]
for warm in (False,True):
    for cadence in (1500,1000,500,250):
        for repeat in range(4):schedule.append((warm,cadence,repeat))

def phrase(number,two=False):return 'We should use gate '+str(number)+' now.'+(' Do not open door 2.' if two else '')
class Instant:
    def translate(self,text):return Response(text).json()['translation']
def setup():
    actual=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId()))
    rect=client_rect(actual.hwnd);sid=settings.select_window(actual)
    for row in range(3):
        rid=settings.add_source_region();settings.change_source_region(rid,dict(x=15/rect[2],y=(30+row*210)/rect[3],w=(rect[2]-30)/rect[2],h=125/rect[3]))
    runtime.translator.clear();c=settings.get()
    cfg=dict(backend='microsoft',source='en',target='hu',timeout_sec=8,providers=c['providers'])
    for tick in range(16):
        for row in range(3):translate(phrase(2001+tick*3+row,(tick+row)%3==0),cfg,Glossary(settings.glossary_path()),Instant())
    settings.save();runtime.start();QTimer.singleShot(2000,next_event)

index=0;last_cpu=time.process_time();began=clock()
def next_event():
    global index
    if index>=len(schedule):
        TEXTS[:]=['','',''];current[:]=[0,0,0];source.update();QTimer.singleShot(2500,finish);return
    warm,cadence,repeat=schedule[index]
    for row in range(3):
        eid=index*3+row+1;number=(2001 if warm else 1001)+(index%16)*3+row
        text=phrase(number,(index+row)%3==0)
        events[eid]={'event_id':eid,'region':row,'cadence_ms':cadence,'wanted_cache':warm,'expected':text,'source_requested':clock()}
        numbers[number]=eid
        TEXTS[row]=text.replace(' Do not','\nDo not');current[row]=eid
    source.update();index+=1;QTimer.singleShot(cadence,next_event)

motion=QTimer();motion.timeout.connect(source.update);motion.start(50)
def finish():
    runtime.stop();snapshot=list(events.values())
    result=dict(label=label,clock=vars(time.get_clock_info('perf_counter')),mode='user',deliberate_delay_ms=0,
      mocked_http_ms=200,real_network_calls=0,settings_poll_ms=200,required_frames=2,backend=sorted(backend_names),
      counts=counts,wall_sec=clock()-began,cpu_sec=time.process_time()-last_cpu,events=[])
    for item in snapshot:
        item=dict(item);item.pop('expected',None)
        item['status']='painted' if 'painted' in item else 'accepted_not_painted' if 'stable_accepted' in item else 'skipped_before_acceptance'
        if 'painted' in item and 'source_painted' in item:item['total_ms']=(item['painted']-item['source_painted'])*1000
        result['events'].append(item)
    for kind in (True,False):
        values=sorted(x['total_ms'] for x in result['events'] if 'total_ms' in x and x.get('cache_hit')==kind)
        result['cache' if kind else 'cold']={'n':len(values),'p50_ms':values[len(values)//2] if values else None,'p95_ms':values[max(0,__import__('math').ceil(len(values)*.95)-1)] if values else None}
    path=OUT/(label+'-pipeline.json');path.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='events'}),flush=True)
    runtime.shutdown();window.quit_now();source.close();app.quit()
QTimer.singleShot(400,setup);QTimer.singleShot(100000,finish)
sys.exit(app.exec())
