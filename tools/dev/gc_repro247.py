"""Synchronized standalone GUI-wrapper retirement probe, no providers/OBS."""
from pathlib import Path
import sys,gc,json,threading,time
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication,QEvent
from dragonlens.settings import Settings
from test_compact_ui import make_window
label=sys.argv[1];cleanup='--cleanup' in sys.argv
qa=ROOT/'.tools/native-verification/2.4.7';sink=(qa/(label+'-gc.jsonl')).open('w',encoding='utf-8',buffering=1)
def emit(**kw):sink.write(json.dumps(dict(thread=threading.current_thread().name,**kw))+'\n')
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
for cycle in range(50):
    settings=Settings(ROOT/'.runtime'/label/str(cycle));window=make_window(settings)
    window.timer.stop();window.output_timer.stop();window.hotkey.close();window.tray.hide();window.hide();window.output.hide()
    if cleanup:
        app.removeNativeEventFilter(window.hotkey)
        window.output.deleteLater();window.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
    del window,settings
    emit(cycle=cycle,phase='before_worker_gc')
    worker=threading.Thread(target=lambda:emit(collected=gc.collect(),phase='worker_gc'),name='owned-worker-gc',daemon=True)
    worker.start();worker.join(3);assert not worker.is_alive()
    emit(cycle=cycle,phase='before_gui_dispatch');app.processEvents()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
    emit(cycle=cycle,phase='after_gui_dispatch')
print('50 GUI/worker-GC cycles completed; explicit_cleanup='+str(cleanup),flush=True)
