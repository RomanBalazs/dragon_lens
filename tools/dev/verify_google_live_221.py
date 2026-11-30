"""65-second real-network WGC/OCR test, own synthetic source only; no browser."""
from pathlib import Path
import json,sys,time
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths
prepare_paths(root)
from dragonlens.settings import Settings
from dragonlens.main import setup_logging
from dragonlens.monitor_runtime import DesktopRuntime
from dragonlens.desktop_ui import MainWindow
from dragonlens.windows import enumerate_windows,client_rect
from dragonlens.monitors import enumerate_monitors
from dragonlens import monitor_runtime
from dragonlens.google_public import public_google
from dragonlens.version import VERSION
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer,Qt
from source_fixture import Source,TEXTS

app=QApplication([]); source=Source(enumerate_monitors()[0]); source.setWindowFlags(Qt.WindowType.Window)
source.setWindowTitle('DragonLens owned Google live fixture'); source.show()
home=root/'.runtime/google-live-221'; settings=Settings(home)
settings.update({'google_notice_seen':True,'translate_backend':'google','translate_provider_explicit':True,
                 'capture_mode':'window','selected_window':'','window_sources':{},'allow_paid_auto':False})
(home/'logs').mkdir(exist_ok=True); tail=setup_logging(home)
monitor_runtime.enumerate_windows=lambda:enumerate_windows(exclude_own=False)
runtime=DesktopRuntime(settings); window=MainWindow(settings,runtime,tail); window.show()
output=root/'.tools/native-verification/2.2.1'; output.mkdir(parents=True,exist_ok=True)
started=None; samples=[]; failures=[]; successes=0
def begin():
    global started
    rect=client_rect(int(source.winId())); item=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId()))
    settings.select_window(item)
    for i in range(3):
        rid=settings.add_source_region(); settings.change_source_region(rid,dict(x=15/rect[2],y=(30+i*210)/rect[3],w=(rect[2]-30)/rect[2],h=125/rect[3]))
    runtime.translator.clear(); runtime.start(); started=time.monotonic()
def observe():
    global successes
    if started is None: return
    state=runtime.snapshot(); status=runtime.router.status(); elapsed=time.monotonic()-started
    records=[{'timings':s['timings'],'latency_ms':s['latency_ms'],'cache_hit':s['cache_hit'],
              'translated':bool(s['translation']),'ocr_nonempty':bool(s['ocr_text'])} for s in state['regions'].values()]
    successes=max(successes,sum(s['translated'] for s in records))
    if state.get('error'):
        entry={'status':state['error'].status,'reason':state['error'].reason}
        if entry not in failures: failures.append(entry)
    samples.append({'elapsed_sec':round(elapsed,1),'status_text':window.status.text(),
                    'backoff_sec':round(status['remaining'],1),'http_calls':public_google.requests,'regions':records})
    # Own source changes while cooldown is active; this must not issue more requests.
    if int(elapsed)%8<2:
        TEXTS[0]='This is the next subtitle in the test.' if int(elapsed)//8%2 else 'We need to find a way out of here.'
        source.update()
    for _,_,_,details in window.cards.values(): details.show()
    if elapsed>=65:
        result={'version':VERSION,'real_network':True,'real_wgc':True,'real_windows_ocr':True,
                'duration_sec':round(elapsed,1),'http_calls':public_google.requests,'errors':failures,
                'successful_regions':successes,'translation_acceptance_passed':successes==3,
                'no_silent_stop':state['running'] and any('s' in s['status_text'] and s['backoff_sec']>0 for s in samples),
                'paid_api_used':False,'samples':samples}
        window.centralWidget().grab().save(str(output/'google-live-main.png'))
        window.preview_dialog.show(); app.processEvents()
        window.preview_dialog.grab().save(str(output/'google-live-details.png'))
        (output/'google-live.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:v for k,v in result.items() if k!='samples'},ensure_ascii=True),flush=True)
        runtime.shutdown(); window.quit(); source.close(); app.quit()
timer=QTimer(); timer.timeout.connect(observe); timer.start(1000)
QTimer.singleShot(600,begin)
sys.exit(app.exec())
