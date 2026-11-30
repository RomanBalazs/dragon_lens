"""Bounded offline resource retirement; no OBS/provider/window-user data."""
import ctypes
import threading
import time
import pytest
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication
from dragonlens.output_window import OutputWindow
from dragonlens.windows import _user32
from dragonlens.settings import Settings

_app=None
@pytest.fixture
def qt():
    global _app
    _app=QApplication.instance() or QApplication([])
    return _app

def deferred(qt):
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    qt.processEvents()

def test_output_native_surface_retires_with_qobject_even_if_python_wrapper_is_retained(manager,qt):
    retained=[];owner=threading.get_ident();closed=[]
    for cycle in range(50):
        output=OutputWindow();surface=output.surface;close=surface.close
        def record(close=close):
            closed.append(threading.get_ident());close()
        surface.close=record
        item=dict(rect=(0,0,320,80),translation='Saját próba',options=manager.get()['overlay'],language='hu')
        output.present({'one':item},[item['rect']],(0,0,640,480),'regions')
        output.open_on_source();hwnd=int(output.winId())
        assert surface.dc and surface.bitmap
        output.hide();output.deleteLater();deferred(qt)
        assert not _user32().IsWindow(hwnd)
        assert surface.dc is None and surface.bitmap is None
        retained.append(output)  # Force native cleanup independent of Python GC.
    assert closed and all(thread==owner for thread in closed)

def test_fifty_active_worker_stop_route_source_loss_and_shutdown_cycles(tmp_path,monkeypatch):
    from PIL import Image
    from dragonlens import monitor_runtime as module
    from dragonlens.monitor_runtime import DesktopRuntime
    from dragonlens.ocr import OCRResult
    monkeypatch.setattr(DesktopRuntime,'capture_loop',lambda runtime:runtime.stopping.wait())
    for cycle in range(50):
        ocr_entered=threading.Event();http_entered=threading.Event();release=threading.Event();created=[];closed=[]
        class OCR:
            name='owned synchronized fixture'
            def __init__(self):self.owner=threading.get_ident();created.append(self)
            def read_result(self,image):
                ocr_entered.set();assert release.wait(2);return OCRResult('Original synthetic text')
            def close(self):closed.append((self.owner,threading.get_ident()))
        monkeypatch.setattr(module,'create_backend',lambda _:OCR())
        settings=Settings(tmp_path/str(cycle));settings.update({'capture_mode':'monitor','google_notice_seen':True})
        runtime=DesktopRuntime(settings)
        def translate(*args,**kwargs):
            http_entered.set();assert release.wait(2);return 'Saját késői próba',False
        runtime.router.translate=translate
        try:
            runtime.start();stamp=time.perf_counter();key='owned'
            with runtime.lock:
                region=runtime.region_state(key,'fixture','1',True)
                region.update(rect=(0,0,320,80),generation=1)
                region['events'].append(dict(event_id=1,epoch=runtime.epoch,routing_generation=runtime.routing_generation,
                    capture_ts=stamp,end_ts=None,translation=''))
                runtime.state['regions'][key]=region
                config=dict(settings.get(),_routing_generation=runtime.routing_generation)
                runtime.enqueue_job(key,('Original synthetic text',stamp,config,runtime.epoch,1))
            runtime.publish(runtime.frames,'fixture',([(key,Image.new('RGB',(320,80)))],stamp,config,runtime.epoch))
            assert ocr_entered.wait(2) and http_entered.wait(2)
            runtime.switch_route('streamer',2000);runtime.switch_route('user',2000)
            runtime.stop();release.set();runtime.shutdown()
            assert not runtime.state['regions'] and not runtime.jobs and not runtime.stream_jobs
            assert all(not t.is_alive() for t in runtime.threads)
            assert created and len(closed)==len(created) and all(a==b for a,b in closed)
        finally:release.set();runtime.shutdown()
