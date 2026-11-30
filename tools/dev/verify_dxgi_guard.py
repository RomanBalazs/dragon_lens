"""Real DXGI regression: known English desktop pixels under a Hungarian overlay."""
from pathlib import Path
import sys, threading, time, json,hashlib
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths
prepare_paths(root)
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtGui import QPainter,QColor,QFont
from PySide6.QtCore import Qt,QTimer
from dragonlens.monitors import enumerate_monitors
from dragonlens.dxgi import DesktopCapture
from dragonlens.capture_guard import CaptureGuard
from dragonlens.overlay import OverlayWindow
from dragonlens.settings import DEFAULTS

app=QApplication([])
monitor=enumerate_monitors()[0]
x,y,w,h=monitor.rect; box=(x+100,y+100,min(1100,w-150),180)
english='We need to find a way out of here.'
class Source(QWidget):
    def paintEvent(self,e):
        p=QPainter(self); p.fillRect(self.rect(),QColor('#132030'))
        f=QFont('Arial'); f.setPixelSize(42); p.setFont(f); p.setPen(QColor('white'))
        p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,english)
source=Source(None,Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
source.setGeometry(*box); source.show()
from dragonlens.windows import position_overlay
QTimer.singleShot(0,lambda:position_overlay(int(source.winId()),box))
if '--output' in sys.argv:
    from dragonlens.streamer_output import OutputWindow
    overlay=OutputWindow()
else: overlay=OverlayWindow()
options=dict(DEFAULTS['overlay']); options['background_opacity']=1.
# This explicit guard fixture covers its known text area. Production geometry
# and alpha are independently tested with real OCR boxes in test_repair_244.
options.update(_tight_cover=True,_cover_boxes=[(0,0,box[2],box[3])])
overlays={'test':overlay}; guard=CaptureGuard(overlays); warnings=[]; guard.unsafe.connect(warnings.append)
result={}; ready=threading.Event()
def run():
    camera=None
    try:
        import ctypes
        ctypes.windll.ole32.CoInitializeEx(None,0)
        camera=DesktopCapture(monitor)
        from dragonlens.ocr import WindowsOCR
        ocr=WindowsOCR({'source':'en','preprocess':{'grayscale':False,'contrast':1.,'scale':1}})
        def cropped(image):
            bx,by,bw,bh=box; return image.crop((bx-x,by-y,bx-x+bw,by-y+bh))
        visible=cropped(camera.grab()); before=ocr.read(visible)
        texts=[]; times=[]
        for _ in range(4):
            image=guard.capture(camera,['test']); texts.append(ocr.read(cropped(image)))
            times.append(guard.last_hidden_ms); time.sleep(.15)
        after=ocr.read(cropped(camera.grab()))
        result.update(before=before,guarded=texts,after=after,hidden_ms=times,
                      passed=all('way out' in t.lower() for t in texts) and 'way out' not in before.lower(),
                      overlay_restored='way out' not in after.lower(),warnings=warnings)
    except Exception as e:
        import traceback; traceback.print_exc(); result.update(passed=False,error=type(e).__name__)
    finally:
        if camera: camera.close()
        ready.set()
def begin():
    if '--output' in sys.argv:
        overlay.present({'test':dict(translation='Meg kell találnunk a kiutat innen.',rect=box,options=options,language='hu',token=1)},[box],None,'regions')
        overlay.show(); position_overlay(int(overlay.winId()),box)
    else: overlay.present_region({'translation':'Meg kell találnunk a kiutat innen.'},box,options,'hu')
    QTimer.singleShot(800,lambda:threading.Thread(target=run,daemon=True).start())
def poll():
    if ready.is_set():
        path=root/('.tools/native-verification/2.3.0/output-guard.json' if '--output' in sys.argv else '.tools/native-verification/dxgi-guard.json'); path.parent.mkdir(parents=True,exist_ok=True)
        result['code_sha256']={name:hashlib.sha256((root/'dragonlens'/name).read_bytes()).hexdigest() for name in ('capture_guard.py','dxgi.py','overlay.py')}
        if '--output' in sys.argv: result['code_sha256']['streamer_output.py']=hashlib.sha256((root/'dragonlens/streamer_output.py').read_bytes()).hexdigest()
        path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=True)); app.exit(0 if result.get('passed') and result.get('overlay_restored') else 1)
timer=QTimer(); timer.timeout.connect(poll); timer.start(100)
QTimer.singleShot(800,begin); QTimer.singleShot(30000,lambda:app.exit(2))
sys.exit(app.exec())
