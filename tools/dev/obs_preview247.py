"""Explicitly authorized bounded loopback PREVIEW checks, never timing proof.

One connection, serial requests <=2/s, <=60 requests/5min, no recording/stream,
providers, original-scene edits or deletion. Owned EN/HU test data only.
"""
from pathlib import Path
import sys,time,json,threading,uuid,base64,io
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if '--authorized-preview' not in sys.argv:raise SystemExit('Explicit preview authorization required')
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPainter,QColor,QFont,QFontMetricsF
from PySide6.QtWidgets import QApplication,QWidget
from PIL import Image
import numpy as np
from dragonlens.obs_ready import ObsClient,SetupSession,PASSWORD_TARGET,resolve_target,capture_settings,obs_running,GAME_INPUT,GAME_SCENE,OVERLAY_SCENE,OUTPUT_INPUT
from dragonlens.credentials import read_key
from dragonlens.output_window import OutputWindow
from dragonlens.settings import DEFAULTS
from dragonlens.windows import position_overlay,enumerate_windows,window_rect
from dragonlens.monitors import enumerate_monitors
from dragonlens.monitor_runtime import overlaps
QA=ROOT/'.tools/native-verification/2.4.7';app=QApplication([]);app.setQuitOnLastWindowClosed(False)
done=threading.Event();cancelled=threading.Event();command=threading.Event();painted=threading.Event();shared={'count':3,'available':True};rois=[(45,70+r*140,780,110) for r in range(3)]
english=lambda r:f'TEST {r+1}: Keep gate {101+r} closed. Do not open!'
class Source(QWidget):
    def closeEvent(self,event):
        if not done.is_set():cancelled.set();event.ignore()
        else:event.accept()
    def paintEvent(self,event):
        p=QPainter(self);p.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF());p.fillRect(QRectF(0,0,900,525),QColor('#233342'))
        font=QFont('Arial');font.setPixelSize(28);p.setFont(font);p.setPen(QColor('white'))
        for r in range(shared['count']):p.drawText(rois[r][0],rois[r][1]+48,english(r))
        p.end()
source=Source();source.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
source.setWindowTitle('DragonLens owned OBS247 preview fixture');source.show();position_overlay(int(source.winId()),(30,30,900,525))
output=OutputWindow();font=QFont('Arial');font.setPixelSize(28);metrics=QFontMetricsF(font)
style=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=28,text_color='#FF40E0',outline_color='#000000',background_opacity=.5)
def show_items():
    items={}
    for r in range(shared['count'] if shared['available'] else 0):
        ink=metrics.tightBoundingRect(english(r));line=(ink.x(),48+ink.y(),ink.width(),ink.height())
        items[str(r)]=dict(rect=rois[r],lines=[line],translation=f'PRÓBA {r+1}: A(z) {101+r}. kapu zárva marad. Ne nyisd ki!',options=style,language='hu',token=r+1)
    output.present(items,rois,(0,0,900,525),'regions');source.repaint();painted.set()
show_items();output.open_on_source();source_hwnd=int(source.winId());output_hwnd=int(output.winId())
result=dict(authorized=True,real_provider_calls=0,stream_started=False,recording_started=False,connections=0,
            timing_verified=False,gameplay_verified=False,audio_verified=False,observations=[],request_trace=[])
def target(hwnd):
    w=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==hwnd)
    return resolve_target(dict(hwnd=w.hwnd,pid=w.pid,process=w.process))
class Bounded:
    def __init__(self,client):self.client=client;self.began=time.monotonic();self.last=0.;self.count=0;self.restoring=False;self.lost=False
    def request(self,kind,**data):
        if self.lost:raise RuntimeError('Stopped after connection failure; no reconnect')
        if cancelled.is_set() and not self.restoring:raise RuntimeError('User cancelled preview; restoring original selection')
        if self.count>=(60 if self.restoring else 56) or time.monotonic()-self.began>=(300 if self.restoring else 270):raise RuntimeError('Diagnostic request/time cap')
        wait=.55-(time.monotonic()-self.last)
        if wait>0:time.sleep(wait)
        self.last=time.monotonic();self.count+=1
        result['request_trace'].append(dict(number=self.count,kind=kind,at=self.last-self.began))
        try:return self.client.request(kind,**data)
        except Exception:self.lost=True;raise
def shot(client,name,label):
    data=client.request('GetSourceScreenshot',sourceName=name,imageFormat='png',imageWidth=900,imageHeight=525)
    image=Image.open(io.BytesIO(base64.b64decode(data['imageData'].split(',',1)[1]))).convert('RGBA')
    image.save(QA/(label+'.png'));a=np.asarray(image)
    pink=(a[:,:,0]>170)&(a[:,:,1]<145)&(a[:,:,2]>160)&(a[:,:,3]>100)
    white=(a[:,:,:3].min(axis=2)>225)&(a[:,:,3]>100)
    return dict(size=image.size,pink_pixels=int(pink.sum()),white_pixels=int(white.sum()),
                transparent_pixels=int((a[:,:,3]==0).sum()),alpha_min=int(a[:,:,3].min()),alpha_max=int(a[:,:,3].max()))
def phase(count,available=True):
    painted.clear();shared.update(count=count,available=available);command.set();assert painted.wait(3)
def work():
    wire=None;client=None;session=None;original=None
    try:
        if not obs_running():raise RuntimeError('OBS Studio is not running; not started automatically')
        wire=ObsClient(read_key(PASSWORD_TARGET));result['connections']=1;client=Bounded(wire);session=SetupSession(client)
        initial=session.check();original=(initial['collection'],initial['scene'])
        plan=dict(collection='DragonLens 247 Preview '+uuid.uuid4().hex[:6],latency=2000,width=initial['width'],height=initial['height'],
                  output_rect=(45,70,780,390),subtitle_rect=(45,70,780,390),output_size='regions')
        game=target(source_hwnd);out=target(output_hwnd);result['new_collection']=plan['collection']
        result['native_offscreen']=not any(overlaps(window_rect(output_hwnd),m.rect) for m in enumerate_monitors())
        assert result['native_offscreen'],'Output overlaps a monitor'
        session.execute(plan,game,out)
        filters=client.request('GetSourceFilterList',sourceName=GAME_INPUT)['filters']
        result['game_delay_parts']=[f['filterSettings']['delay_ms'] for f in filters if f.get('filterKind')=='gpu_delay']
        result['output_filters']=len(client.request('GetSourceFilterList',sourceName=OUTPUT_INPUT)['filters'])
        settings=client.request('GetInputSettings',inputName=OUTPUT_INPUT)['inputSettings'];result['output_method']=settings.get('method')
        time.sleep(2.7)
        for count in (3,0):
            phase(count);time.sleep(2.5)
            observations=dict(latency_ms=2000,regions=count,
                game=shot(client,GAME_INPUT,f'obs-L2000-n{count}-game'),
                output=shot(client,OUTPUT_INPUT,f'obs-L2000-n{count}-output'),
                composite=shot(client,GAME_SCENE,f'obs-L2000-n{count}-composite'))
            result['observations'].append(observations)
        # Same dedicated collection, separate zero-delay game input. Existing
        # user scenes and the 2000ms input/filters remain untouched.
        zero='DragonLens 247 Zero';zero_input='DragonLens 247 Zero Game'
        client.request('CreateScene',sceneName=zero)
        item=client.request('CreateInput',sceneName=zero,inputName=zero_input,inputKind='window_capture',inputSettings=capture_settings(game),sceneItemEnabled=True)['sceneItemId']
        factor=min(initial['width']/game.rect[2],initial['height']/game.rect[3])
        transform=dict(positionX=(initial['width']-game.rect[2]*factor)/2,positionY=(initial['height']-game.rect[3]*factor)/2,alignment=5,
                       boundsType='OBS_BOUNDS_STRETCH',boundsAlignment=5,boundsWidth=game.rect[2]*factor,boundsHeight=game.rect[3]*factor)
        client.request('SetSceneItemTransform',sceneName=zero,sceneItemId=item,sceneItemTransform=transform)
        nested=client.request('CreateSceneItem',sceneName=zero,sourceName=OVERLAY_SCENE,sceneItemEnabled=True)['sceneItemId']
        client.request('SetSceneItemTransform',sceneName=zero,sceneItemId=nested,sceneItemTransform=dict(positionX=0.,positionY=0.,alignment=5,
            boundsType='OBS_BOUNDS_STRETCH',boundsWidth=initial['width'],boundsHeight=initial['height']))
        client.request('SetSceneItemIndex',sceneName=zero,sceneItemId=nested,sceneItemIndex=1)
        client.request('SetCurrentProgramScene',sceneName=zero)
        result['zero_game_filters']=len(client.request('GetSourceFilterList',sourceName=zero_input)['filters'])
        phase(1);time.sleep(1.)
        result['observations'].append(dict(latency_ms=0,regions=1,game=shot(client,zero_input,'obs-L0-game'),
            output=shot(client,OUTPUT_INPUT,'obs-L0-output'),composite=shot(client,zero,'obs-L0-composite')))
        phase(1,available=False);time.sleep(.7)
        result['observations'].append(dict(latency_ms=0,regions=1,translation_available=False,output=shot(client,OUTPUT_INPUT,'obs-L0-empty-output'),
            composite=shot(client,zero,'obs-L0-empty-composite')))
    except Exception as error:
        from dragonlens.obs_ready import safe_error
        result['error']=safe_error(error) if not isinstance(error,RuntimeError) else str(error)
    finally:
        if client:
            client.restoring=True
            if session and session.changed:
                try:session.undo()
                except Exception:result['restore_failed']=True
            if original and not client.lost:
                try:result['restored']=(client.request('GetSceneCollectionList')['currentSceneCollectionName'],client.request('GetCurrentProgramScene')['currentProgramSceneName'])==original
                except Exception:result['restore_failed']=True
            result['requests']=client.count;result['wall_sec']=time.monotonic()-client.began
        if wire:wire.close()
        result['connection_closed']=True
        (QA/'obs-preview.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in result.items() if k!='request_trace'},indent=2),flush=True);done.set()
def tick():
    if command.is_set():command.clear();show_items()
    if done.is_set():output.hide();output.deleteLater();source.close();app.quit()
timer=QTimer();timer.timeout.connect(tick);timer.start(10)
worker=threading.Thread(target=work,name='authorized-OBS-preview',daemon=True);QTimer.singleShot(500,worker.start)
try:app.exec()
finally:
    worker.join(6)
    from shiboken6 import isValid
    if isValid(output):output.hide();output.deleteLater()
