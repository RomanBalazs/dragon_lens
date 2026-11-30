"""Authorized,one-connection bounded OBS geometry spot checks,not sync proof."""
from pathlib import Path
import sys,time,threading,json,uuid,base64,io
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if '--authorized-preview' not in sys.argv:raise SystemExit('Current user authorization required')
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPainter,QColor,QFont,QFontMetricsF,QImage
from dragonlens import obs_ready as obs
from dragonlens.credentials import read_key
from dragonlens.output_window import OutputWindow,union_rect
from dragonlens.overlay import draw_subtitle
from dragonlens.region_analysis import subtitle_model
from dragonlens.settings import DEFAULTS
from dragonlens.windows import position_overlay,client_rect,window_rect,enumerate_windows
from dragonlens.monitors import enumerate_monitors
from dragonlens.monitor_runtime import overlaps
QA=ROOT/'.tools/native-verification/2.4.8';QA.mkdir(parents=True,exist_ok=True)
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
done=threading.Event();cancel=threading.Event();changed=threading.Event();painted=threading.Event();shared=dict(mode='1080p',colour='#FF00FF',empty=False,move=False,recreate=False,resize=False)
rois=[(150,700,980,120),(40,360,500,120),(700,80,500,100)];source_size=(1280,960)
font=QFont('Arial');font.setPixelSize(24);metrics=QFontMetricsF(font)
english=lambda i:'TEST '+str(i+1)+': Keep gate '+str(101+i)+' closed.'
def source_image():
    image=QImage(*source_size,QImage.Format.Format_RGBA8888);image.fill(QColor('#183446'));p=QPainter(image);p.setFont(font);p.setPen(QColor('white'))
    for i,(x,y,w,h) in enumerate(rois):p.drawText(x+20,y+48,english(i))
    p.end();return image
original=source_image()
class Source(QWidget):
    def closeEvent(self,event):
        if not done.is_set():cancel.set();event.ignore()
        else:event.accept()
    def paintEvent(self,event):
        p=QPainter(self);p.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF());size=client_rect(int(self.winId()))[2:]
        p.drawImage(QRectF(0,0,*size),original);p.end()
source=Source(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);source.setWindowTitle('DragonLens owned248 physical1280x960')
source.show();position_overlay(int(source.winId()),(25,25,*source_size));output=OutputWindow();reference=[None]
output.setWindowTitle('DragonLens Output248 '+uuid.uuid4().hex[:6])
def present():
    bounds=client_rect(int(source.winId()));sx,sy=bounds[2]/1280,bounds[3]/960
    options=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=24,text_color=shared['colour'],outline_enabled=False,background_color='#05080D',background_opacity=.5)
    items={};physical=[];direct=original.copy();p=QPainter(direct)
    for i,(x,y,w,h) in enumerate(rois):
        rect=(bounds[0]+x*sx,bounds[1]+y*sy,w*sx,h*sy);physical.append(rect)
        ink=metrics.tightBoundingRect(english(i));line=(20+ink.x(),48+ink.y(),ink.width(),ink.height())
        if shared['empty']:continue
        text='PRÓBA '+str(i+1)+': A kapu zárva marad.'
        items[str(i)]=dict(rect=rect,lines=[line],translation=text,options=options,language='hu')
        # Independent source-space reference: shared renderer drawn directly
        # into source-client pixels; never via OutputWindow or OBS helper math.
        model,style=subtitle_model((x,y,w,h),[line],options);p.save();p.translate(model[0],model[1]);draw_subtitle(p,QRectF(0,0,*model[2:]),text,style,'hu');p.restore()
    p.end();reference[0]=direct
    output.present(items,physical,bounds,shared['mode']);output.open_on_source();painted.set()
present();source_hwnd=int(source.winId());output_hwnd=[int(output.winId())]
result=dict(authorized=True,connections=0,provider_calls=0,stream_started=False,recording_started=False,timing_verified=False,observations=[],requests=[])
def target(hwnd):
    w=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==hwnd)
    return obs.resolve_target(dict(hwnd=w.hwnd,pid=w.pid,process=w.process))
class Bounded:
    def __init__(self,wire):self.wire=wire;self.start=time.monotonic();self.last=0.;self.n=0;self.restoring=False;self.lost=False;self.created={}
    def request(self,kind,**data):
        if self.lost:raise RuntimeError('Connection lost; no retry')
        if cancel.is_set() and not self.restoring:raise RuntimeError('User cancelled; restoring selection')
        if self.n>=(36 if self.restoring else 32) or time.monotonic()-self.start>=(300 if self.restoring else 270):raise RuntimeError('Diagnostic budget reached')
        wait=.56-(time.monotonic()-self.last)
        if wait>0:time.sleep(wait)
        self.last=time.monotonic();self.n+=1;result['requests'].append(dict(number=self.n,kind=kind,at=self.last-self.start))
        try:value=self.wire.request(kind,**data)
        except Exception:self.lost=True;raise
        if kind=='CreateInput':self.created[data['inputName']]=value['sceneItemId']
        return value
def command(**values):
    painted.clear();shared.update(values);changed.set();assert painted.wait(3)
def screenshot(client,name,label,width,height):
    data=client.request('GetSourceScreenshot',sourceName=name,imageFormat='png',imageWidth=width,imageHeight=height)
    image=Image.open(io.BytesIO(base64.b64decode(data['imageData'].split(',',1)[1]))).convert('RGBA');image.save(QA/(label+'.png'));return np.asarray(image)
def inspect_pixels(client,plan,label,colour):
    width=min(1920,plan['width']);height=round(width*plan['height']/plan['width'])
    actual=screenshot(client,obs.GAME_SCENE,label,width,height)
    # Independently fit1280x960 into the base canvas and then screenshot size.
    sw,sh=source_size;cw,ch=plan['width'],plan['height'];s=ch/sh if cw*sh>=ch*sw else cw/sw;ox=(cw-sw*s)/2;oy=(ch-sh*s)/2
    expected=QImage(width,height,QImage.Format.Format_RGBA8888);expected.fill(0);p=QPainter(expected);p.scale(width/cw,height/ch)
    p.drawImage(QRectF(ox,oy,sw*s,sh*s),reference[0]);p.end();array=np.frombuffer(expected.bits(),np.uint8).reshape(height,width,4)
    def mask(a):
        return (a[:,:,0]>170)&(a[:,:,1]<90)&(a[:,:,2]>170) if colour=='pink' else (a[:,:,1]>160)&(a[:,:,0]<120)&(a[:,:,2]<180)
    observed=mask(actual);wanted=mask(array);boxes=[]
    for x,y,w,h in rois:
        l=max(0,int((ox+x*s)*width/cw));t=max(0,int((oy+y*s)*height/ch));r=min(width,int((ox+(x+w)*s)*width/cw)+1);b=min(height,int((oy+(y+h)*s)*height/ch)+1)
        yy,xx=np.where(observed[t:b,l:r]);ey,ex=np.where(wanted[t:b,l:r]);assert len(xx) and len(ex),'Missing translated pixels'
        got=np.array([xx.min()+l,yy.min()+t,xx.max()+l,yy.max()+t],float);truth=np.array([ex.min()+l,ey.min()+t,ex.max()+l,ey.max()+t],float)
        error=float(np.max(np.abs((got-truth)*[cw/width,ch/height,cw/width,ch/height])))
        boxes.append(dict(max_base_pixel_error=error,actual=got.tolist(),expected=truth.tolist()))
        assert error<=2.01,boxes[-1]
    white=(actual[:,:,:3].min(axis=2)>225)&(actual[:,:,3]>200)
    result['observations'].append(dict(phase=label,boxes=boxes,white_english_pixels=int(white.sum()),native_offscreen=not any(overlaps(window_rect(output_hwnd[0]),m.rect)for m in enumerate_monitors())))
    assert not white.any(),'Original English remains exposed'
def work():
    wire=None;client=None;session=None;previous=None
    try:
        if not obs.obs_running():raise RuntimeError('OBS is not running; not started automatically')
        wire=obs.ObsClient(read_key(obs.PASSWORD_TARGET));result['connections']=1;client=Bounded(wire);session=obs.SetupSession(client)
        state=client.request('GetVideoSettings');game=target(source_hwnd);out=target(output_hwnd[0]);union=union_rect(rois)
        plan=dict(collection='DragonLens248 Geometry '+uuid.uuid4().hex[:5],latency=0,width=state['baseWidth'],height=state['baseHeight'],output_rect=(0,0,*source_size),subtitle_rect=union,output_size='1080p')
        geometry=session.execute(plan,game,out);result['readback_geometry']=geometry
        result['output_delay_filters_readback']=None # RPC budget reserved for restore; fresh input has no generated filters.
        time.sleep(2.5);inspect_pixels(client,plan,'obs-full-4x3','pink')
        source_pixels=screenshot(client,obs.GAME_INPUT,'obs-clean-game',640,480)
        assert not ((source_pixels[:,:,0]>170)&(source_pixels[:,:,1]<90)&(source_pixels[:,:,2]>170)).any()
        command(mode='regions');time.sleep(.7);new_out=target(output_hwnd[0]);region_plan=dict(plan,output_rect=union,output_size='regions')
        item=client.created[obs.OUTPUT_INPUT];actual=session.capture_dimensions(obs.OVERLAY_SCENE,item,new_out.rect[2:])
        rectangle,crop=obs.overlay_transform(region_plan,game,new_out);scale=rectangle[2]/(new_out.rect[2]-crop['cropLeft']-crop['cropRight'])
        transform=dict(obs.neutral_transform(rectangle[0],rectangle[1],scale),**crop)
        client.request('SetSceneItemTransform',sceneName=obs.OVERLAY_SCENE,sceneItemId=item,sceneItemTransform=transform)
        actual=session.capture_dimensions(obs.OVERLAY_SCENE,item,new_out.rect[2:]);session.verify_transform(actual,transform)
        inspect_pixels(client,region_plan,'obs-regions-4x3','pink')
        command(move=True);time.sleep(.7);inspect_pixels(client,region_plan,'obs-source-moved','pink')
        command(recreate=True,colour='#3DFF40');time.sleep(1.5);session.capture_dimensions(obs.OVERLAY_SCENE,item,new_out.rect[2:])
        inspect_pixels(client,region_plan,'obs-output-recreated','green')
        command(empty=True);time.sleep(.5)
        empty=screenshot(client,obs.OUTPUT_INPUT,'obs-empty',640,round(640*new_out.rect[3]/new_out.rect[2]));assert empty[:,:,3].max()==0
        result['empty_alpha_max']=0;result['completed']=True
    except Exception as error:
        result['error']=str(error) if isinstance(error,(obs.ObsError,RuntimeError,AssertionError)) else type(error).__name__
    finally:
        if client:
            client.restoring=True
            previous=session.previous if session else None
            if session and session.changed:
                try:session.undo()
                except Exception:result['restore_failed']=True
            if previous and not client.lost:
                try:result['restored']=(client.request('GetSceneCollectionList')['currentSceneCollectionName'],client.request('GetCurrentProgramScene')['currentProgramSceneName'])==previous
                except Exception:result['restore_failed']=True
            result.update(request_count=client.n,wall_sec=time.monotonic()-client.start)
        if wire:wire.close()
        result['closed']=True;(QA/'obs-geometry.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items()if k!='requests'},indent=2),flush=True);done.set()
def tick():
    if changed.is_set():
        changed.clear()
        if shared['move']:shared['move']=False;position_overlay(source_hwnd,(120,60,*source_size))
        if shared['recreate']:
            shared['recreate']=False;output.hide();output.destroy();output_hwnd[0]=int(output.winId());output._size_stamp=None;output.native_open=False
        present()
    if done.is_set():output.hide();output.deleteLater();source.close();app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(5);worker=threading.Thread(target=work,name='authorized-OBS248',daemon=True);QTimer.singleShot(500,worker.start)
try:app.exec()
finally:worker.join(6)
