"""Native integration, real DXGI + Windows OCR + overlays; deterministic translation transport."""
from pathlib import Path
import json,sys,time,logging
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
prepare_paths(root)
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication
from dragonlens.settings import Settings
from dragonlens.monitors import enumerate_monitors,relative_rect
from dragonlens.monitor_runtime import DesktopRuntime,LogTail
from dragonlens.desktop_ui import MainWindow
from dragonlens.translate import GoogleBackend
from source_fixture import Source,TEXTS,TRANSLATIONS

app=QApplication([])
for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
monitor=enumerate_monitors()[0]; source=Source(monitor); source.show()
home=root/'.runtime/verification21'; settings=Settings(home)
settings.update({'google_notice_seen':True,'minimize_to_tray':False,'monitors':{},'overlay':{'mode':'beside'}})
settings.remember_monitors([monitor]); settings.update({'selected_monitor':monitor.id})
for roi in source.rois:
    identifier=settings.add_region(monitor.id); settings.change_region(monitor.id,identifier,relative_rect(roi,monitor.rect))
calls=[]
def deterministic(self,text):
    calls.append(text)
    for en,hu in zip(TEXTS,TRANSLATIONS):
        if en.rstrip('.') in text: return hu
    raise ValueError('Unexpected test OCR')
GoogleBackend.translate=deterministic
tail=LogTail(); logging.basicConfig(level=logging.INFO,handlers=[tail])
runtime=DesktopRuntime(settings); runtime.clear_cache_event.set()
window=MainWindow(settings,runtime,tail); window.show(); runtime.start()
began=time.monotonic(); phase=0; result={'translation_transport':'deterministic test backend','passed':False}
output=root/'.tools/native-verification/2.1'; output.mkdir(parents=True,exist_ok=True)
def source_check():
    source.grab().save(str(output/'synthetic-source.png'))
    result['source_geometry']=[source.x(),source.y(),source.width(),source.height()]
QTimer.singleShot(500,source_check)
def finish(code):
    result['elapsed_ms']=round((time.monotonic()-began)*1000)
    (output/'desktop-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True),flush=True)
    runtime.shutdown(); window.quit(); source.close(); app.exit(code)
def tick():
    global phase
    if time.monotonic()-began>45:
        state=runtime.snapshot(); result['error']=state['detail']; result['regions']=[{'ocr':s['ocr_text'],'translation':s['translation'],'rect':s['rect'],'frames':s['frame_count']} for s in state['regions'].values()]; finish(1); return
    state=runtime.snapshot(); regions=state['regions']
    if len(regions)==3 and all(s['translation'] in TRANSLATIONS for s in regions.values()):
        if phase==0:
            result['three_regions']=True; result['english_under_overlay']=all(any(en.rstrip('.') in s['ocr_text'] for en in TEXTS) for s in regions.values())
            result['visible_overlays']=sum(o.isVisible() for o in window.overlays.values())
            import ctypes
            from dragonlens.windows import _user32
            result['overlay_click_through']=all(_user32().GetWindowLongPtrW(int(o.winId()),-20)&0x20 for o in window.overlays.values())
            window.grab().save(str(output/'main-window.png'))
            result['network_calls_first_pass']=len(calls); runtime.stop(); phase=1; QTimer.singleShot(350,runtime.start)
        elif phase==1:
            result['cache_after_restart']=all(s['cache_hit'] for s in regions.values()) and len(calls)==result['network_calls_first_pass']
            result['details_collapsed']=all(not card[3].isVisible() for card in window.cards.values())
            result['one_main_page']=not bool(window.findChildren(__import__('PySide6.QtWidgets',fromlist=['QTabWidget']).QTabWidget))
            from dragonlens.languages import LANGUAGES
            from PySide6.QtCore import Qt
            result['ui_languages']=[]
            for code in LANGUAGES:
                window.tr.set_language(code); window.rebuild(); result['ui_languages'].append(code)
                if code=='ar': result['arabic_rtl']=window.layoutDirection()==Qt.LayoutDirection.RightToLeft
            window.tr.set_language('hu'); window.rebuild()
            result['passed']=all(result.get(k) for k in ('three_regions','english_under_overlay','cache_after_restart','details_collapsed','one_main_page','arabic_rtl'))
            phase=2; finish(0 if result['passed'] else 1)
timer=QTimer(); timer.timeout.connect(tick); timer.start(200)
QTimer.singleShot(60000,lambda:finish(2))
sys.exit(app.exec())
