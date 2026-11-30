"""Real OBS WGC composition/sync fixture. Never starts recording or streaming.

Owned moving pixels and supplied EN/HU: this tests presentation, not OCR/network
or real gameplay. Dedicated collection is retained; original selection restored.
"""
from pathlib import Path
import sys,time,threading,uuid,json,io,base64,ctypes
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if '--live-obs' not in sys.argv:raise SystemExit('Live OBS probe disabled. Explicit --live-obs is required.')
import numpy as np,cv2
from PIL import Image
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPainter,QColor,QFont,QFontMetricsF,QImage
from PySide6.QtWidgets import QApplication,QWidget
from dragonlens.clock import now
from dragonlens.output_window import OutputWindow
from dragonlens.streamer import SubtitleQueue
from dragonlens.settings import DEFAULTS
from dragonlens.obs_ready import ObsClient,SetupSession,PASSWORD_TARGET,resolve_target,GAME_SCENE,GAME_INPUT,OUTPUT_INPUT,applied_delay,overlay_transform
from dragonlens.credentials import read_key
from dragonlens.windows import enumerate_windows,position_overlay

OUT=ROOT/'.tools/native-verification/2.4.4/obs-live';OUT.mkdir(parents=True,exist_ok=True)
app=QApplication([]);lock=threading.RLock();finished=threading.Event();ready=threading.Event()
shared={'command':None,'latency':None,'id':0,'templates':{},'events':[],'error':None}
result={'stream_started':False,'recording_started':False,'capture':'real OBS 33.0.3 / WGC=2','ocr_http':'supplied fixture text, no OCR or HTTP','runs':[]}
ROIS=[(45,70,780,110),(45,225,780,110),(45,380,780,110)]
TEXT=['Őrizd a kaput','Tartsd a helyed','Indulnunk kell']
def rgba(image):
    image=image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.bytesPerLine())[:,:image.width()*4].reshape(image.height(),image.width(),4).copy()
def pink(rgb):return (rgb[:,:,0]>160)&(rgb[:,:,1]<150)&(rgb[:,:,2]>150)
class Game(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle('DragonLens owned OBS 244 moving fixture');self.event=0;self.last=-1
    def paintEvent(self,event):
        p=QPainter(self);p.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF())
        phase=int(now()*5)%2
        for y in range(0,525,35):
            for x in range(0,900,35):p.fillRect(QRectF(x,y,35,35),QColor('#233342' if (x//35+y//35+phase)%2 else '#586878'))
        p.fillRect(QRectF(0,0,200,35),QColor('black'))
        for bit in range(4):p.fillRect(QRectF(10+bit*35,8,25,18),QColor('white' if self.event&(1<<bit) else 'black'))
        if self.event not in (0,9):
            font=QFont('Arial');font.setPixelSize(28);p.setFont(font);p.setPen(QColor('white'))
            count=1 if self.event==1 else 2 if self.event==2 else 3
            for row in range(count):
                x,y,w,h=ROIS[row];p.drawText(x,y+48,'English line '+str(self.event)+' region '+str(row+1))
        p.end()
        if self.last!=self.event:
            self.last=self.event
            with lock:shared['events'].append({'latency':shared['latency'],'id':self.event,'source_paint':now()})
game=Game();game.show();position_overlay(int(game.winId()),(40,40,900,525))
output=OutputWindow();output.show();output.move(20,510)
queue=SubtitleQueue();payloads={};templates={};local_paint=[]
output.painted.connect(lambda token:local_paint.append({'at':now(),'token':repr(token)}))
def make_items(identifier):
    items={};count=0 if identifier in (0,9) else 1 if identifier==1 else 2 if identifier==2 else 3
    style=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=28,font_weight=800 if identifier==4 else 400,
        text_color='#FF40E0',outline_enabled=False,background_color='#101820',background_opacity={5:0.,6:.25,7:.5}.get(identifier,1.))
    metrics=QFontMetricsF(QFont('Arial',28))
    # Geometry is obtained from the same font/physical source baseline, not ROI fill.
    font=QFont('Arial');font.setPixelSize(28);metrics=QFontMetricsF(font)
    for row,rect in enumerate(ROIS):
        english='English line '+str(identifier)+' region '+str(row+1);ink=metrics.tightBoundingRect(english)
        line=(ink.x(),48+ink.y(),ink.width(),ink.height())
        items[str(row)]=dict(rect=rect,lines=[line],translation=TEXT[row]+' '+str(identifier) if row<count else '',
            options=style,language='hu',token=identifier,event_id=identifier)
    return items
def tick():
    with lock:command=shared['command'];shared['command']=None
    if command:
        kind,value=command
        if kind=='reset':
            queue.reset();payloads.clear();templates.clear();game.event=0;game.last=-1
            with lock:shared['latency']=value;shared['id']=0;shared['templates']={}
            output.present({},ROIS,(0,0,900,525),'regions');ready.set()
        elif kind=='event':
            game.event=value
            # Source completion is recorded by its native paintEvent below.
            game.repaint();stamp=shared['events'][-1]['source_paint'];items=make_items(value)
            for key,item in items.items():
                previous=payloads.get(key)
                if previous:previous['end_ts']=stamp;queue.submit_event(key,previous,shared['latency'])
                item.update(capture_ts=stamp,end_ts=None,processing_ms=0.);payloads[key]=item
                queue.submit_event(key,item,shared['latency'])
            # Owned reference rasters for identifying each translated event in
            # the OBS composition, independently of its arrival time.
            old=output.items;output.present(items,ROIS,(0,0,900,525),'regions')
            reference=pink(rgba(output.render_image())[:,:,:3]);output.items=old
            with lock:shared['templates'][value]=reference;shared['id']=value
    game.update()
    queue.drain(shared['latency'] or 0)
    output.present(dict(queue.visible),ROIS,(0,0,900,525),'regions')
    if finished.is_set():output.hide();game.hide();app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(10)
def target(widget):
    record=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(widget.winId()))
    return resolve_target(dict(hwnd=record.hwnd,pid=record.pid,process=record.process,title=record.title))
game_target=target(game)
def command(kind,value):
    ready.clear()
    with lock:shared['command']=(kind,value)
def screenshot(client,name):
    start=now();data=client.request('GetSourceScreenshot',sourceName=name,imageFormat='png')['imageData']
    image=Image.open(io.BytesIO(base64.b64decode(data.split(',',1)[1]))).convert('RGB')
    return np.asarray(image),start,now()
def work():
    client=None;session=None
    try:
        client=ObsClient(read_key(PASSWORD_TARGET));session=SetupSession(client)
        original=session.check();result['original_selection']=[original['collection'],original['scene']]
        (OUT/'selection-before.json').write_text(json.dumps(result['original_selection']),encoding='utf-8')
        for latency in (0,2000):
            command('reset',latency);assert ready.wait(3)
            plan=dict(collection='DragonLens 244 Pixels '+str(latency)+' '+uuid.uuid4().hex[:5],
                latency=latency,width=original['width'],height=original['height'],output_rect=(45,70,780,420),
                subtitle_rect=(45,70,780,420),output_size='regions')
            output_target=target(output);session.execute(plan,game_target,output_target)
            actual=applied_delay(client);assert actual==latency
            time.sleep(1.5+latency/1000)
            factor=min(plan['width']/900,plan['height']/525);gx=(plan['width']-900*factor)/2;gy=(plan['height']-525*factor)/2
            rectangle,_=overlay_transform(plan,game_target,output_target);ox,oy,ow,oh=map(round,rectangle)
            observations=[];seen={};started=now();next_id=1;last_image=None
            while now()-started<13+latency/1000:
                elapsed=now()-started
                if next_id<=9 and elapsed>=(next_id-1)*1.25:
                    command('event',next_id);next_id+=1
                rgb,before,after=screenshot(client,GAME_SCENE);last_image=rgb
                sid=0
                for bit in range(4):
                    px=round(gx+(22+bit*35)*factor);py=round(gy+17*factor)
                    if rgb[py,px].mean()>180:sid|=1<<bit
                observed=pink(rgb[oy:oy+oh,ox:ox+ow]);best=None;score=0.
                with lock:references=dict(shared['templates'])
                for eid,mask in references.items():
                    if not mask.any():continue
                    expected=cv2.resize(mask.astype('uint8'),(ow,oh),interpolation=cv2.INTER_NEAREST)>0
                    union=np.logical_or(observed,expected).sum();similarity=np.logical_and(observed,expected).sum()/max(1,union)
                    if similarity>score:best,score=eid,similarity
                if not observed.any():best=9 if sid==9 else 0
                if best is not None and (best in (0,9) or score>.65) and best not in seen:
                    seen[best]=after
                    Image.fromarray(rgb).save(OUT/(str(latency)+'-event-'+str(best)+'.png'))
                observations.append(dict(before=before,after=after,source_id=sid,subtitle_id=best,similarity=score,subtitle_pixels=int(observed.sum())))
                time.sleep(.5) # Bounded diagnostic polling, never a production loop.
            with lock:source=[dict(e) for e in shared['events'] if e['latency']==latency]
            times=[]
            for eid in range(1,10):
                source_on=next((o for o in observations if o['source_id']==eid),None)
                subtitle_on=next((o for o in observations if o['subtitle_id']==eid and (o['similarity']>.65 or eid==9)),None)
                times.append(dict(event=eid,observed_source_ts=source_on['after'] if source_on else None,
                    observed_subtitle_ts=subtitle_on['after'] if subtitle_on else None,
                    offset_ms=(subtitle_on['after']-source_on['after'])*1000 if source_on and subtitle_on else None))
            result['runs'].append(dict(latency=latency,actual_filter_delay=actual,collection=plan['collection'],
                events=source,timing=times,observations=observations,queue_drops=queue.timeline_drops))
            session.undo();session=None;session=SetupSession(client)
        result['local_paints']=local_paint
    except Exception as error:result['error']=type(error).__name__+': '+str(error)
    finally:
        if session and session.changed:
            try:session.undo()
            except Exception as error:result['undo_error']=str(error)
        if client:
            try:result['restored_selection']=[client.request('GetSceneCollectionList')['currentSceneCollectionName'],client.request('GetCurrentProgramScene')['currentProgramSceneName']]
            except Exception:pass
            client.close()
        (OUT/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in result.items() if k not in ('runs','local_paints')}),flush=True)
        for run in result['runs']:print(json.dumps({k:v for k,v in run.items() if k in ('latency','timing','actual_filter_delay')}),flush=True)
        finished.set()
QTimer.singleShot(500,lambda:threading.Thread(target=work,daemon=True).start())
sys.exit(app.exec())
