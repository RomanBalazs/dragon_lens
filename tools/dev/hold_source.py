"""Hold a synthetic DXGI/OCR/overlay scene for a separate OBS recorder."""
from pathlib import Path
import sys,json,time
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
prepare_paths(root)
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFontDatabase
from dragonlens.monitors import enumerate_monitors,relative_rect
from dragonlens.settings import Settings
from dragonlens.monitor_runtime import DesktopRuntime,LogTail
from dragonlens.desktop_ui import MainWindow
from dragonlens import monitor_runtime as module
from dragonlens.windows import client_rect,enumerate_windows
from dragonlens.translate import GoogleBackend
from source_fixture import Source,TEXTS,TRANSLATIONS

app=QApplication([])
for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
m=enumerate_monitors()[0]; source=Source(m); source.show(); home=root/'.runtime/obs21'
s=Settings(home); s.update({'capture_mode':'window','window_sources':{},'selected_window':'','monitors':{},'google_notice_seen':True,'overlay':{'mode':'cover','background_opacity':1.},'selected_monitor':''})
module.enumerate_windows=lambda:enumerate_windows(exclude_own=False)
GoogleBackend.translate=lambda self,text:TRANSLATIONS[2]
r=DesktopRuntime(s); window=MainWindow(s,r,LogTail())
output=root/'.tools/native-verification/2.2'; output.mkdir(parents=True,exist_ok=True)
def setup():
    rect=client_rect(int(source.winId()))
    item=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId()))
    s.select_window(item); i=s.add_source_region(); s.change_source_region(i,dict(x=15/rect[2],y=450/rect[3],w=(rect[2]-30)/rect[2],h=125/rect[3]))
    r.start()
QTimer.singleShot(500,setup)
ready=output/'hold-ready.json'; inferred_ready_at=None
if ready.exists(): ready.rename(output/f'hold-ready-{time.time_ns()}.json')
def tick():
    global inferred_ready_at
    state=r.snapshot()
    if state['regions'] and all(v['translation'] for v in state['regions'].values()):
        if not all(v['inferred_style'] for v in state['regions'].values()): return
        if inferred_ready_at is None: inferred_ready_at=time.monotonic()+.3; return
        if time.monotonic()<inferred_ready_at: return
        overlay=next(iter(window.overlays.values()),None)
        if overlay and overlay.isVisible() and not ready.exists():
            overlay.grab().save(str(output/'obs-overlay-reference.png'))
            from dragonlens.windows import window_rect
            state_region=next(iter(state['regions'].values())); roi=state_region['rect']
            client=client_rect(int(source.winId())); source_image=r.window_capture.latest()[0]
            source_image.crop((roi[0]-client[0],roi[1]-client[1],roi[0]-client[0]+roi[2],roi[1]-client[1]+roi[3])).save(output/'obs-original-reference.png')
            ready.write_text(json.dumps({'source_hwnd':int(source.winId()),'rect':window_rect(int(source.winId())),
               'ocr':[v['ocr_text'] for v in state['regions'].values()],'region':roi,'translation':TRANSLATIONS[2]}),encoding='utf-8')
timer=QTimer(); timer.timeout.connect(tick); timer.start(200)
app.aboutToQuit.connect(r.shutdown); QTimer.singleShot(90000,app.quit)
sys.exit(app.exec())
