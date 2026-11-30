"""Synchronous worker-to-UI hide handshake; never OCR a known stale visible overlay."""
import threading
import time
from PySide6.QtCore import QObject,Signal,Slot
from .dxgi import compositor_flush


class CaptureGuard(QObject):
    request = Signal(object)
    unsafe = Signal(str)

    def __init__(self, overlays, parent=None):
        super().__init__(parent); self.overlays=overlays
        self.request.connect(self.apply)
        self.last_hidden_ms=0.; self.closed=False

    @Slot(object)
    def apply(self, task):
        ids, hide, done, result, cancelled=task
        try:
            if cancelled.is_set(): return
            changed=[]
            for key in ids:
                overlay=self.overlays.get(key)
                if overlay and (overlay.isVisible() or not hide):
                    overlay.capture_hidden(hide); changed.append(key)
            result['changed']=changed
        except Exception as exc:
            result['error']=type(exc).__name__
        finally: done.set()

    def handshake(self, ids, hide):
        done=threading.Event(); cancelled=threading.Event(); result={}
        self.request.emit((ids,hide,done,result,cancelled))
        if not done.wait(.15):
            if hide: cancelled.set()
            raise TimeoutError('Overlay UI handshake timeout')
        if result.get('error'): raise RuntimeError('Overlay alpha update failed: '+result['error'])
        return result.get('changed',[])

    def capture(self, camera, ids):
        if not ids: return camera.grab(fresh=False)
        # A fresh post-composition frame is mandatory; a cached pre-hide frame is forbidden.
        camera.discard()
        started=time.perf_counter(); changed=[]; raw=None; image=None
        try:
            changed=self.handshake(ids,True)
            compositor_flush()
            if hasattr(camera,'grab_raw'): raw=camera.grab_raw(fresh=True)
            else: image=camera.grab(fresh=True)
            if raw is None and image is None: raise TimeoutError('No fresh overlay-free DXGI frame')
        except Exception:
            self.unsafe.emit('capture_guard_failed')
            raise
        finally:
            try: self.handshake(ids,False)
            finally:
                self.last_hidden_ms=(time.perf_counter()-started)*1000
                budget=2000/getattr(camera,'refresh_hz',60)
                if self.last_hidden_ms>budget: self.unsafe.emit('capture_guard_slow')
        # RGB conversion is deliberately outside the hidden interval.
        return camera.to_image(raw) if raw is not None else image
