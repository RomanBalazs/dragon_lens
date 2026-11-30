"""UI-only HWND diagnostics and one-shot preview, independent of pipeline Start."""
from .clock import now as timestamp
import ctypes,threading,time
from dataclasses import dataclass
from PySide6.QtCore import QObject,Signal,QTimer
from .windows import _user32,client_rect
from .window_capture import WindowCapture

def probe(record):
    if not record or not record.get('hwnd'): return 'no_source'
    api=_user32(); hwnd=record['hwnd']
    if not api.IsWindow(hwnd): return 'hwnd_missing'
    from ctypes import wintypes
    pid=wintypes.DWORD(); api.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
    if pid.value!=record.get('pid'): return 'hwnd_missing'
    if api.IsIconic(hwnd): return 'window_minimized'
    if not api.IsWindowVisible(hwnd): return 'window_hidden'
    if not client_rect(hwnd): return 'window_hidden'
    return ''

def evaluate(record,condition,region_count,has_region,preview_error='',frame_age=None):
    base=[condition] if condition else []
    if not record: base=['no_source']
    if not base and preview_error: base=['capture_error' if preview_error!='TIMEOUT' else 'no_frame_yet']
    return {'add':base+(['region_limit_reached'] if region_count>=3 else []),
            'edit':base+([] if has_region else ['select_region']),
            'diagnostic':base or (['no_frame_yet'] if frame_age is None or frame_age>3 else [])}

def safe_code(exc):
    value=getattr(exc,'hresult',None) or getattr(exc,'winerror',None)
    return f'0x{value&0xffffffff:08X}' if isinstance(value,int) else type(exc).__name__

class Snapshot(QObject):
    finished=Signal(object)
    def __init__(self,parent=None,factory=WindowCapture):
        super().__init__(parent); self.factory=factory; self.token=0; self.loading=False
    def cancel(self): self.token+=1; self.loading=False
    def request(self,record,timeout=3):
        self.token+=1; token=self.token; self.loading=True; record=dict(record)
        def expire():
            if token==self.token and self.loading:
                self.cancel(); self.finished.emit((record,None,0,'TIMEOUT'))
        QTimer.singleShot(round(timeout*1000),expire)
        def work():
            capture=None; image=None; code='TIMEOUT'; stamp=0
            try:
                capture=self.factory(record['hwnd'],.1); capture.start(); end=timestamp()+timeout
                while timestamp()<end and token==self.token:
                    condition=probe(record)
                    if condition: code=condition; break
                    image,_,stamp=capture.latest()
                    if image is not None and timestamp()-stamp<=3: code=''; break
                    if capture.error: code=capture.error
                    time.sleep(.02)
            except Exception as exc: code=safe_code(exc)
            finally:
                if capture: capture.close()
            if token==self.token:
                self.loading=False; self.finished.emit((record,image,stamp,code))
        threading.Thread(target=work,name='Region preview',daemon=True).start()
