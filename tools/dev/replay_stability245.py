"""Production worker/lifecycle replay, one/three regions; owned text only.

Uses previously captured source frames/results, scripted OCR damage, real cache
and a fixed local 200 ms backend. No requests.Session or OBS client is used.
"""
from pathlib import Path
import sys,json,time,threading,hashlib,collections
import numpy as np
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));OUT=ROOT/'.tools/native-verification/2.4.5'
label=sys.argv[1];baseline=label.startswith('baseline')
raw_mode='raw' in label
if baseline:sys.path.insert(0,str(OUT/'baseline-src'))
from dragonlens import monitor_runtime as module
from dragonlens.monitor_runtime import DesktopRuntime
from dragonlens.settings import Settings
from dragonlens.ocr import OCRResult,OCRLine
from dragonlens.translate import GoogleBackend
from dragonlens.region_analysis import effective_style,subtitle_model
from dragonlens.overlay import draw_subtitle
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer,QRectF,Qt
from PySide6.QtGui import QImage,QPainter,QFontDatabase
from dragonlens.paths import ASSETS
from probe_background245 import frame_image,caption
clock=time.perf_counter
app=QApplication([])
for font in ASSETS.glob('*.ttf'):QFontDatabase.addApplicationFont(str(font))
raw=json.loads((OUT/'native-background-samples.json').read_text())['rows'];lookup={(r['back'],r['frame']):r for r in raw}
def digest(text):return hashlib.sha256(text.encode()).hexdigest()[:12]
active={'back':'none','frame':0};requests=[];service_calls=[];records=[];lock=threading.Lock()
def no_capture(runtime):runtime.stopping.wait()
class OCR:
    name='Owned scripted OCR (real recorded geometry)'
    def read_result(self,image):
        frame=image.getpixel((0,0))[0]-1;row=image.getpixel((1,0))[0]-1
        eid,expected=caption(frame)
        if raw_mode:
            record=lookup[(active['back'],frame)]
            return OCRResult(record['text'],tuple(OCRLine(line['text'],tuple(line['rect'])) for line in record['lines']))
        if frame==16:raise OSError('Owned transient OCR error')
        text=expected
        if frame in (12,13):text=''
        if frame==18:text=text.replace('should','shou1d')
        if frame==22:text='Maya: We should use gate'
        if frame==23:text='should use gate 101 now.'
        boxes=lookup[(active['back'],frame)]['expected_boxes'];lines=[]
        for index,box in enumerate(boxes if text else []):
            x,y,w,h=box;jitter=(frame%5)-2
            if frame in (22,23):w*=.55
            lines.append(OCRLine(text.splitlines()[min(index,len(text.splitlines())-1)],(x+jitter,y+jitter,w,h+(frame%3)-1)))
        return OCRResult(text,tuple(lines))
    def close(self):pass
def translate(backend,text):
    with lock:
        serial=len(requests)+1;requests.append(dict(at=clock(),text_id=digest(text),source_event=caption(active['frame'])[0],back=active['back']))
    time.sleep(.2)
    return 'Árvíztűrő próba '+str(serial)+'\nŐrizd a kaput!'
patches=[patch.object(DesktopRuntime,'capture_loop',no_capture),patch.object(module,'create_backend',lambda config:OCR()),patch.object(GoogleBackend,'translate',translate)]
for p in patches:p.start()
settings=Settings(ROOT/'.runtime'/('stability245-'+label));settings.update({'capture_mode':'monitor','poll_interval_sec':.1,
    'translate_backend':'google','google_notice_seen':True,'game_style_enabled':True,'style_manual_override':False})
runtime=DesktopRuntime(settings);runtime.translator.clear()
service=runtime.translator.translate
def translated(text,config,glossary,backend=None):
    record=dict(at=clock(),text_id=digest(text),source_event=caption(active['frame'])[0],back=active['back'])
    with lock:service_calls.append(record)
    try:
        result=service(text,config,glossary,backend);record.update(cache_hit=result[1],returned=clock());return result
    except Exception as error:record['error']=type(error).__name__;raise
runtime.translator.translate=translated
trials=[(n,b) for n in (1,3) for b in ('none','translucent','opaque')];trial=-1;index=0;next_frame=0;trial_start=0;trial_cpu=0.;trial_stats=[];running=False;last={};last_render={};began=clock();cpu=time.process_time()
def begin_trial():
    global trial,index,next_frame,trial_start,trial_cpu,running,last,last_render
    trial+=1
    if trial==len(trials):finish();return
    runtime.stop();runtime.translator.clear();regions,back=trials[trial];index=0;last={};last_render={};trial_start=clock();trial_cpu=time.process_time();next_frame=trial_start;running=True
    active.update(back=back,frame=0)
    with runtime.lock:
        runtime.state['regions']={str(row):runtime.region_state(str(row),'fixture',str(row),True) for row in range(regions)}
        for row in range(regions):runtime.state['regions'][str(row)].update(rect=(20,30+row*200,960,180))
    runtime.start()
def tick():
    global index,next_frame,running
    if not running:return
    regions,back=trials[trial];now=clock()
    if index<80 and now>=next_frame:
        frame=index;active.update(back=back,frame=frame);image,eid,text,boxes=frame_image(frame,back);crops=[]
        for row in range(regions):
            crop=image.copy();crop.putpixel((1,0),(row+1,1,1));crops.append((str(row),crop))
        runtime.publish(runtime.frames,'fixture',(crops,now,settings.get(),runtime.epoch))
        index+=1;next_frame=trial_start+index*.1
    state=runtime.snapshot()
    for key,value in state['regions'].items():
        visible=bool(value['translation']);geometry=[tuple(line.rect if hasattr(line,'rect') else line) for line in value['lines']]
        style=effective_style(settings.get(),value.get('inferred_style'))
        style_id=digest(repr({k:style[k] for k in ('font_size_px','font_weight','text_color','outline_color')}))
        render_token=(value['generation'],digest(value['translation']),tuple(geometry),style_id,visible)
        token=render_token+(digest(value.get('observed_ocr',value['ocr_text'])),value.get('observation_reason'))
        if token!=last.get(key):
            rect,options=subtitle_model(value['rect'],value['lines'],style);image=QImage(960,180,QImage.Format.Format_ARGB32_Premultiplied);image.fill(Qt.GlobalColor.transparent)
            if visible and rect:
                p=QPainter(image);p.translate(rect[0]-value['rect'][0],rect[1]-value['rect'][1]);draw_subtitle(p,QRectF(0,0,*rect[2:]),value['translation'],options,'hu');p.end()
            pixels=np.frombuffer(image.bits(),np.uint8).reshape(180,960,4)
            colour=np.asarray([int(style['text_color'][i:i+2],16) for i in (1,3,5)])
            ink=(np.max(np.abs(pixels[:,:,:3].astype(float)-colour),axis=2)<12)&(pixels[:,:,3]>180)
            yy,xx=np.where(ink);paint_box=[int(xx.min()),int(yy.min()),int(xx.max()-xx.min()+1),int(yy.max()-yy.min()+1)] if len(xx) else None
            records.append(dict(at=now-trial_start,trial=trial,regions=regions,back=back,region=key,source_event=caption(active['frame'])[0],frame=active['frame'],
                generation=value['generation'],ocr_id=digest(value.get('accepted_text',value['ocr_text'])),translation_id=digest(value['translation']),visible=visible,
                geometry=geometry,style_id=style_id,clear_reason=value.get('clear_reason','legacy_change' if not visible else None),
                mask_geometry=[tuple(getattr(line,'cover_rect',line.rect if hasattr(line,'rect') else line)) for line in value['lines']],
                paint_box=paint_box,geometry_revision=value.get('geometry_revision'),style_revision=value.get('style_revision'),
                candidate_id=digest(value.get('observed_ocr',value['ocr_text'])),observation_reason=value.get('observation_reason'),
                render_revision_changed=render_token!=last_render.get(key),
                events=[{k:e.get(k) for k in ('event_id','capture_ts','end_ts','stable_ts','painted_ts','clear_reason')} for e in value['events']]))
            if visible and value.get('render_started'):runtime.rendered(key,value['generation'],value['render_started'])
            last[key]=token
            last_render[key]=render_token
    if index>=80 and now>=trial_start+8.5:
        trial_stats.append(dict(trial=trial,regions=regions,back=back,cpu_sec=time.process_time()-trial_cpu,wall_sec=now-trial_start))
        running=False;QTimer.singleShot(100,begin_trial)
def finish():
    timer.stop();runtime.shutdown()
    result=dict(label=label,real_network_calls=0,obs_calls=0,mock_backend_ms=200,cpu_sec=time.process_time()-cpu,wall_sec=clock()-began,
        requests=requests,dispatches=service_calls,transitions=records,trials=trial_stats)
    (OUT/(label+'-lifecycle.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('requests','dispatches','transitions')}),flush=True)
    print('dispatches',len(service_calls),'backend calls',len(requests),'transitions',len(records),flush=True)
    for p in reversed(patches):p.stop()
    app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(20);QTimer.singleShot(100,begin_trial)
sys.exit(app.exec())
