"""Explicit HWND WGC, owned latest frame, client-area coordinates. No overlay hiding."""
from .clock import now as timestamp
import threading,time
from PIL import Image
from .windows import client_rect,window_rect


def client_crop(image,client,frame_rect):
    if image.size==client[2:]: return image
    if not frame_rect or frame_rect[2:]!=image.size: raise RuntimeError('WGC geometry changing')
    x=client[0]-frame_rect[0]; y=client[1]-frame_rect[1]; w,h=client[2:]
    if x<0 or y<0 or x+w>image.width or y+h>image.height: raise RuntimeError('Invalid WGC client bounds')
    return image.crop((x,y,x+w,y+h))


class WindowCapture:
    def __init__(self,hwnd,interval=.2):
        self.hwnd=hwnd; self.interval=interval; self.lock=threading.Lock()
        self.image=None; self.updated=0.; self.sequence=0; self.closed=False; self.control=None; self.error=''
        self.capture_ms=0.;self.frame_ts=0.;self.received_ts=0.
    def start(self):
        from windows_capture import WindowsCapture
        self.capture=WindowsCapture(cursor_capture=False,draw_border=False,monitor_index=None,
            window_hwnd=int(self.hwnd),minimum_update_interval=max(1,int(self.interval*1000)))
        @self.capture.event
        def on_frame_arrived(frame,control):
            if self.closed: control.stop(); return
            now=timestamp()
            if now-self.updated<self.interval*.8: return
            try:
                client=client_rect(self.hwnd); bounds=window_rect(self.hwnd)
                if not client: return
                image=Image.frombytes('RGB',(frame.width,frame.height),frame.frame_buffer.tobytes(),'raw','BGRX')
                image=client_crop(image,client,bounds)
                with self.lock:
                    self.image=image; self.sequence+=1; self.updated=now; self.error=''
                    native=getattr(frame,'timespan',0)/10_000_000
                    self.frame_ts=native if 0<=now-native<=2 else now
                    self.received_ts=now
                    self.capture_ms=round((timestamp()-now)*1000,2)
            except Exception as exc: self.error=type(exc).__name__
        @self.capture.event
        def on_closed(): self.closed=True
        self.control=self.capture.start_free_threaded()
    def latest(self):
        with self.lock: return self.image,self.sequence,self.frame_ts or self.updated
    def close(self):
        self.closed=True
        if self.control:
            try: self.control.stop()
            except Exception: pass
        self.control=None
