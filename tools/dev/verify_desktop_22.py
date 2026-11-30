"""Real WGC/Windows OCR, framed client area, covering and clean-source regression."""
from pathlib import Path
import sys,json,time,threading,hashlib
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
from dragonlens.version import VERSION
prepare_paths(root)
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QFontDatabase
from dragonlens.settings import Settings
from dragonlens.monitors import enumerate_monitors
from dragonlens.windows import Window,client_rect,enumerate_windows
from dragonlens import monitor_runtime as module
from dragonlens.monitor_runtime import DesktopRuntime,LogTail
from dragonlens.desktop_ui import MainWindow
from dragonlens.translate import GoogleBackend
from dragonlens.dxgi import DesktopCapture
from source_fixture import Source,TEXTS,TRANSLATIONS
import numpy as np

app=QApplication([])
for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
monitor=enumerate_monitors()[0]; source=Source(monitor)
source.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.WindowStaysOnTopHint)
source.show()
output=root/'.tools/native-verification/2.2'; output.mkdir(parents=True,exist_ok=True)
settings=Settings(root/'.runtime/verification22')
settings.update({'translate_backend':'google','translate_provider_explicit':True,'capture_mode':'window','google_notice_seen':True,'window_sources':{},'selected_window':'',
                 'overlay':{'mode':'cover','background_opacity':1.},'style_manual_override':False,'game_style_enabled':True})
calls=[]
def translated(self,text):
    calls.append(text)
    for en,hu in zip(TEXTS,TRANSLATIONS):
        if en.rstrip('.') in text: return hu
    raise ValueError('Unexpected fixture OCR')
GoogleBackend.translate=translated
module.enumerate_windows=lambda:enumerate_windows(exclude_own=False)
runtime=DesktopRuntime(settings); window=MainWindow(settings,runtime,LogTail()); window.show()
result={'version':VERSION,'passed':False,'translation_transport':'deterministic test backend','guard_calls':0}
original_guard=window.guard.capture
def forbidden_guard(*a): result['guard_calls']+=1; raise AssertionError('DXGI guard called in WGC mode')
window.guard.capture=forbidden_guard
phase=0; began=time.monotonic(); rendered=None; read_done=threading.Event();finishing=False
def setup():
    rect=client_rect(int(source.winId())); item=Window(int(source.winId()),source.windowTitle(),'fixture.exe',0,rect)
    # Enumeration returns python.exe; use its real identity rather than any title/profile inference.
    item=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId()))
    sid=settings.select_window(item)
    for i in range(3):
        rid=settings.add_source_region(); settings.change_source_region(rid,dict(x=15/rect[2],y=(30+i*210)/rect[3],w=(rect[2]-30)/rect[2],h=125/rect[3]))
    runtime.clear_cache_event.set(); runtime.start(); result['client_rect']=rect
    result['began']=time.monotonic()
def capture_composite(states):
    camera=None
    try:
        import ctypes
        ctypes.windll.ole32.CoInitializeEx(None,0)
        camera=DesktopCapture(monitor); image=camera.grab()
        source_image=runtime.window_capture.latest()[0]
        scores=[]
        for s in states.values():
            rx,ry,rw,rh=s['rect']; cx,cy,_,_=result['client_rect']
            original=np.asarray(source_image.crop((rx-cx,ry-cy,rx-cx+rw,ry-cy+rh))).min(axis=2)>210
            displayed=np.asarray(image.crop((rx-monitor.rect[0],ry-monitor.rect[1],rx-monitor.rect[0]+rw,ry-monitor.rect[1]+rh))).min(axis=2)>210
            a=original.astype(float).reshape(-1); b=displayed.astype(float).reshape(-1)
            scores.append(float(np.corrcoef(a,b)[0,1]) if b.std()>0 else 0.)
        result['english_pixel_correlations']=scores; result['correlation_threshold']=.65
        result['english_covered']=all(score<.65 for score in scores)
        x,y,w,h=result['client_rect']; image.crop((x-monitor.rect[0],y-monitor.rect[1],x-monitor.rect[0]+w,y-monitor.rect[1]+h)).save(output/'covered-client.png')
    except Exception as e: result['capture_error']=type(e).__name__
    finally:
        if camera: camera.close()
        read_done.set()
def finish(code):
    global finishing
    if finishing:return
    finishing=True;timer.stop()
    result['elapsed_ms']=round((time.monotonic()-began)*1000); result.pop('began',None)
    result['code_sha256']={name:hashlib.sha256((root/'dragonlens'/name).read_bytes()).hexdigest() for name in ('window_capture.py','monitor_runtime.py','ocr.py','overlay.py','region_analysis.py')}
    (output/'desktop-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True),flush=True)
    runtime.shutdown()
    # These are disposable fixture settings; never open the real save prompt
    # from QApplication's implicit close-all-windows path during cleanup.
    window.resolve_unsaved=lambda:True
    window.quit_now(); source.close(); app.exit(code)
def tick():
    global phase,rendered
    if time.monotonic()-began>45:
        result['detail']=runtime.snapshot()['detail']; result['ocr']=[s['ocr_text'] for s in runtime.snapshot()['regions'].values()]; finish(1); return
    state=runtime.snapshot(); regions=state['regions']
    if phase==0 and len(regions)==3 and all(s['translation'] in TRANSLATIONS for s in regions.values()):
        result.setdefault('first_three_subtitles_ms',round((time.monotonic()-result['began'])*1000))
        if not all(s['inferred_style'] for s in regions.values()): return
        if sum(o.isVisible() for o in window.overlays.values())!=3: return
        result['three_regions']=True; result['timings']=[s['timings'] for s in regions.values()]
        result['inferred_styles']=[s['inferred_style'] for s in regions.values()]
        result['raw_english_under_cover']=all(any(en.rstrip('.') in s['ocr_text'] for en in TEXTS) for s in regions.values())
        result['visible_overlays']=sum(o.isVisible() for o in window.overlays.values())
        window.grab().save(str(output/'main-window.png'))
        threading.Thread(target=capture_composite,args=(regions,),daemon=True).start(); phase=1
    elif phase==1 and read_done.is_set():
        result['passed']=bool(result.get('english_covered') and result.get('raw_english_under_cover') and result['guard_calls']==0 and result['visible_overlays']==3)
        finish(0 if result['passed'] else 1)
timer=QTimer(); timer.timeout.connect(tick); timer.start(100)
QTimer.singleShot(600,setup); QTimer.singleShot(55000,lambda:finish(2))
sys.exit(app.exec())
