"""Opt-in native alpha capability probe. No output/record/stream operations.

Only creates a dedicated collection and restores the previous selection finally.
"""
from pathlib import Path
import sys,time,threading,json,base64,io,uuid
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
if '--live-obs' not in sys.argv:raise SystemExit('Live OBS probe disabled. Explicit --live-obs is required.')
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPainter,QColor,QFont
from PySide6.QtWidgets import QApplication,QWidget
from PIL import Image
from dragonlens.obs_ready import ObsClient,PASSWORD_TARGET,resolve_target,capture_settings
from dragonlens.credentials import read_key
from dragonlens.windows import enumerate_windows

OUT=ROOT/'.tools/native-verification/2.4.4/obs-alpha';OUT.mkdir(parents=True,exist_ok=True)
app=QApplication([])
class Probe(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle('DragonLens owned alpha probe 244');self.resize(640,360)
    def paintEvent(self,event):
        p=QPainter(self);p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(),Qt.GlobalColor.transparent)
        p.fillRect(QRectF(100,100,100,100),QColor(240,0,0,128))
        p.fillRect(QRectF(250,100,100,100),QColor(0,240,0,255));p.end()
probe=Probe();probe.show()
result={'stream_or_record_started':False,'methods':[]};done=threading.Event()
def work():
    client=None;previous=None
    try:
        record=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(probe.winId()))
        target=resolve_target(dict(hwnd=record.hwnd,pid=record.pid,process=record.process,title=record.title))
        client=ObsClient(read_key(PASSWORD_TARGET))
        previous=(client.request('GetSceneCollectionList')['currentSceneCollectionName'],client.request('GetCurrentProgramScene')['currentProgramSceneName'])
        (OUT/'selection-before.json').write_text(json.dumps(previous),encoding='utf-8')
        assert not client.request('GetStreamStatus')['outputActive']
        assert not client.request('GetRecordStatus')['outputActive']
        collection='DragonLens 244 Alpha '+uuid.uuid4().hex[:6]
        result['collection']=collection
        client.request('CreateSceneCollection',sceneCollectionName=collection)
        client.request('SetCurrentSceneCollection',sceneCollectionName=collection)
        video=client.request('GetVideoSettings');width,height=video['baseWidth'],video['baseHeight']
        for method in (0,1,2):
            scene='Alpha '+str(method)
            client.request('CreateScene',sceneName=scene)
            client.request('CreateInput',sceneName=scene,inputName='Background '+str(method),inputKind='color_source_v3',
                inputSettings={'width':width,'height':height,'color':0xFF604020},sceneItemEnabled=True)
            name='Probe '+str(method)
            client.request('CreateInput',sceneName=scene,inputName=name,inputKind='window_capture',
                inputSettings=dict(capture_settings(target),method=method),sceneItemEnabled=True)
            client.request('SetCurrentProgramScene',sceneName=scene);time.sleep(2)
            images={}
            for source in (name,scene):
                data=client.request('GetSourceScreenshot',sourceName=source,imageFormat='png')['imageData']
                image=Image.open(io.BytesIO(base64.b64decode(data.split(',',1)[1]))).convert('RGBA')
                image.save(OUT/(source.replace(' ','-')+'.png'));images[source]=image
            samples={name:{str(point):images[name].getpixel(point) for point in ((10,10),(150,150),(300,150))} for name in images}
            result['methods'].append(dict(method=method,samples=samples))
    except Exception as error:result['error']=type(error).__name__+': '+str(error)
    finally:
        if client and previous:
            try:
                client.request('SetCurrentSceneCollection',sceneCollectionName=previous[0])
                client.request('SetCurrentProgramScene',sceneName=previous[1])
                result['restored']=(client.request('GetSceneCollectionList')['currentSceneCollectionName'],client.request('GetCurrentProgramScene')['currentProgramSceneName'])==previous
            except Exception as error:result['restore_error']=str(error)
        if client:client.close()
        (OUT/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result),flush=True);done.set()
def launch():
    # Native HWND is created on GUI thread, workers only enumerate/read it.
    probe.winId();threading.Thread(target=work,daemon=True).start()
QTimer.singleShot(400,launch)
timer=QTimer();timer.timeout.connect(lambda:app.quit() if done.is_set() else None);timer.start(50)
sys.exit(app.exec())
