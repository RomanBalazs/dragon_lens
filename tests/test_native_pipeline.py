import threading
import time
from PIL import Image
from dragonlens import monitor_runtime as module
from dragonlens.monitor_runtime import DesktopRuntime
from dragonlens.monitors import Monitor


def wait_for(predicate,timeout=6):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if predicate(): return
        time.sleep(.02)
    raise AssertionError('Pipeline timeout')


def setup_capture(monkeypatch,text):
    item=Monitor('test','Test monitor','TEST',(10,10,1280,720))
    monkeypatch.setattr(module,'enumerate_monitors',lambda:[item])
    class Capture:
        def __init__(self,*args): pass
        def close(self): pass
        def grab(self):
            import hashlib
            return Image.new('RGB',(1280,720),'#'+hashlib.sha256(text[0].encode()).hexdigest()[:6])
    class OCR:
        name='test OCR'
        def read(self,image): return text[0]
    monkeypatch.setattr(module,'DesktopCapture',Capture)
    monkeypatch.setattr(module,'create_backend',lambda c:OCR())


def test_capture_is_independent_and_stale_translation_is_dropped(manager,monkeypatch):
    text=['First sentence.']; setup_capture(monkeypatch,text)
    manager.update({'poll_interval_sec':.1,'capture_mode':'monitor'})
    manager.remember_monitors(module.enumerate_monitors()); manager.add_region('test')
    entered=threading.Event(); release=threading.Event(); calls=[]
    def translate(self,sentence,*args):
        calls.append(sentence)
        if len(calls)==1: entered.set(); release.wait(4)
        return 'HU '+sentence,False
    monkeypatch.setattr(module.TranslationService,'translate',translate)
    app=DesktopRuntime(manager); app.start()
    try:
        assert entered.wait(4)
        count=app.snapshot()['regions']['test:1']['frame_count']; text[0]='Second sentence.'
        wait_for(lambda:app.snapshot()['regions']['test:1']['frame_count']>=count+3)
        release.set(); wait_for(lambda:app.snapshot()['regions']['test:1']['translation']=='HU Second sentence.')
        assert calls==['First sentence.','Second sentence.']
        app.stop(); assert not app.snapshot()['regions']
        app.start(); wait_for(lambda:bool(app.snapshot()['regions'].get('test:1',{}).get('translation')))
    finally: release.set(); app.shutdown()


def test_monitor_removal_and_reconnection_recovers(manager,monkeypatch):
    text=['']; setup_capture(monkeypatch,text)
    manager.update({'poll_interval_sec':.1,'capture_mode':'monitor'})
    manager.remember_monitors(module.enumerate_monitors()); manager.add_region('test')
    original=module.enumerate_monitors
    app=DesktopRuntime(manager); app.start()
    try:
        wait_for(lambda:app.snapshot()['regions'].get('test:1',{}).get('online'))
        monkeypatch.setattr(module,'enumerate_monitors',lambda:[])
        wait_for(lambda:not app.snapshot()['regions']['test:1']['online'])
        assert not app.snapshot()['regions']['test:1']['translation']
        assert manager.get()['monitors']['test']['regions']
        monkeypatch.setattr(module,'enumerate_monitors',original)
        wait_for(lambda:app.snapshot()['regions']['test:1']['online'])
    finally: app.shutdown()
