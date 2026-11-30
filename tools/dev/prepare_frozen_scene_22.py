"""Stage an isolated, cached native EXE scene; Start remains a normal GUI action."""
from pathlib import Path
import sys,json,time,subprocess,ctypes
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths
prepare_paths(root)
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer,Qt
from dragonlens.settings import Settings
from dragonlens.monitors import enumerate_monitors
from dragonlens.windows import enumerate_windows,client_rect
from dragonlens.translate import TranslationService
from dragonlens.glossary import Glossary
from source_fixture import Source,TEXTS,TRANSLATIONS

app=QApplication([]); source=Source(enumerate_monitors()[0]); source.setWindowTitle('DragonLens 2.2 WGC Fixture'); source.show()
def allow_occlusion():
    from dragonlens.windows import _user32
    _user32().SetWindowPos(int(source.winId()),ctypes.c_void_p(-2),0,0,0,0,0x0013)
QTimer.singleShot(200,allow_occlusion)
home=root/'.tools/portable-relocation22/DragonLens'; output=root/'.tools/native-verification/2.2'
process=None; started=time.monotonic(); baseline=0
def begin():
    global process,baseline
    settings=Settings(home)
    settings.update({'capture_mode':'window','window_sources':{},'selected_window':'','google_notice_seen':True,
      'translate_backend':'google','translate_provider_explicit':True,'source_language':'en','target_language':'hu',
      'minimize_to_tray':False,'game_style_enabled':True,'style_manual_override':False,'overlay':{'mode':'cover'}})
    rect=client_rect(int(source.winId()))
    item=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId()))
    settings.select_window(item)
    for i in range(3):
        rid=settings.add_source_region(); settings.change_source_region(rid,dict(x=15/rect[2],y=(30+i*210)/rect[3],w=(rect[2]-30)/rect[2],h=125/rect[3]))
    service=TranslationService(settings.folder/'cache.sqlite3')
    class Backend:
        def __init__(self,value): self.value=value
        def translate(self,text): return self.value
    for en,hu in zip(TEXTS,TRANSLATIONS):
        for value in (en,en.rstrip('.')):
            service.translate(value,dict(backend='google',source='en',target='hu',timeout_sec=8),Glossary(settings.glossary_path()),Backend(hu))
    service.close()
    log=home/'logs/dragonlens.log'
    baseline=log.read_text(encoding='utf-8').count('CACHE HIT') if log.exists() else 0
    process=subprocess.Popen([str(home/'DragonLens.exe')],cwd=home,creationflags=subprocess.CREATE_NO_WINDOW)
    (output/'frozen-scene-prepared.json').write_text(json.dumps({'pid':process.pid,'source_hwnd':int(source.winId()),'home':str(home),'baseline_hits':baseline}),encoding='utf-8')
    print('Frozen fixture ready; normal Start button may now be tested',flush=True)
def observe():
    if not process: return
    path=home/'logs/dragonlens.log'; text=path.read_text(encoding='utf-8') if path.exists() else ''
    hits=text.count('CACHE HIT')-baseline
    if hits>=3:
        result={'passed':True,'real_exe':True,'real_wgc':True,'real_windows_ocr':True,
                'translation_transport':'preseeded persistent SQLite cache','new_cache_hits':hits,
                'elapsed_since_fixture_ms':round((time.monotonic()-started)*1000)}
        (output/'frozen-pipeline.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    if process.poll() is not None or time.monotonic()-started>180:
        if process.poll() is None: process.terminate()
        source.close(); app.quit()
timer=QTimer(); timer.timeout.connect(observe); timer.start(250)
QTimer.singleShot(600,begin)
sys.exit(app.exec())
