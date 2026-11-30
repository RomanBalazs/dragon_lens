"""Physical-pixel RGBA output; OBS must use WGC (method=2), verified on OBS 33."""
import ctypes
from ctypes import wintypes as W

from PySide6.QtCore import Qt, QRectF, QPoint, QPointF, Signal
from PySide6.QtGui import QPainter, QColor, QImage, QGuiApplication
from PySide6.QtWidgets import QWidget

from .overlay import draw_subtitle
from .region_analysis import subtitle_model
from .settings import DEFAULTS
from .windows import _user32
from .native_alpha import LayeredSurface
from .streamer import raster_mapping

OUTPUT_TITLE='DragonLens Output'

class _WindowPosition(ctypes.Structure):
    _fields_=[('hwnd',W.HWND),('after',W.HWND),('x',ctypes.c_int),('y',ctypes.c_int),
        ('cx',ctypes.c_int),('cy',ctypes.c_int),('flags',W.UINT)]


def union_rect(rects):
    rects=[r for r in rects if r and r[2]>0 and r[3]>0]
    if not rects: return None
    x=min(r[0] for r in rects); y=min(r[1] for r in rects)
    return x,y,max(r[0]+r[2] for r in rects)-x,max(r[1]+r[3] for r in rects)-y


class OutputWindow(QWidget):
    painted=Signal(object)
    def __init__(self):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(OUTPUT_TITLE)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_PaintOnScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.surface=LayeredSurface()
        # Retire the DIB/DC on the QObject's owning GUI thread, even when a
        # Python wrapper remains reachable after deleteLater. Capture only the
        # surface: capturing this widget would create another ownership cycle.
        self.destroyed.connect(lambda *_args,surface=self.surface:surface.close())
        self.items={}; self.bounds=None; self.canvas_size=(640,180); self.drag=None
        self.last_painted=None; self.hidden_for_capture=False
        self.tiles={}; self.presentation=None; self._capture_was_visible=False
        self.background=DEFAULTS['overlay']['background_color']
        self._size_stamp=None; self.native_stream=False; self.native_open=False; self.resize(*self.canvas_size)

    def paintEngine(self):return None # No Qt backing-store resize after native presentation.

    def nativeEvent(self,event_type,message):
        # Rewrite external/taskbar moves BEFORE Windows can expose a frame.
        if getattr(self,'native_stream',False):
            msg=W.MSG.from_address(int(message))
            if msg.message==0x0046 and msg.lParam: # WM_WINDOWPOSCHANGING
                position=_WindowPosition.from_address(msg.lParam)
                position.x,position.y,position.cx,position.cy=self.offscreen_rect()
                position.flags&=~3 # Force the physical size/origin even on external resize.
            elif msg.message==0x007E and self.native_open:self.ensure_nonintrusive() # WM_DISPLAYCHANGE
        return super().nativeEvent(event_type,message)

    def sync_size(self):
        ratio=self.devicePixelRatioF(); stamp=(self.canvas_size,ratio)
        if stamp==self._size_stamp: return
        w,h=self.canvas_size
        # Qt's integral logical QSize can round an odd physical canvas up by a
        # pixel. Keep the native frameless client at the exact capture size.
        self.setFixedSize(max(1,round(w/ratio)),max(1,round(h/ratio)))
        if not _user32().SetWindowPos(int(self.winId()),None,0,0,w,h,0x0016):
            raise ctypes.WinError(ctypes.get_last_error())
        self._size_stamp=stamp

    def present(self,items,regions,source_bounds,size_mode):
        self.items=dict(items)
        bounds=source_bounds if size_mode=='1080p' else union_rect(regions)
        if bounds is not None and min(bounds[2:])<=0:
            bounds=None;items={};self.items={}
        # A stopped pipeline must not replace the explicitly opened preview
        # geometry with a tiny, empty, invisible window on the next UI tick.
        if bounds: self.bounds=bounds
        self.canvas_size=(1920,1080) if size_mode=='1080p' else (self.bounds[2:] if self.bounds else (640,180))
        self.canvas_size=tuple(max(1,int(n)) for n in self.canvas_size)
        first=next((v for v in items.values() if v.get('options')),None)
        if first:self.background=first['options']['background_color']
        self.sync_size(); self.prepare(items.values())
        signature=(repr(items),self.bounds,self.canvas_size)
        if signature!=self.presentation: self.presentation=signature; self.update()

    def tile_key(self,item):
        return (item.get('translation'),item.get('source_text',''),tuple(item.get('rect') or ()),repr(item.get('lines')),repr(item.get('options')),item.get('language'),self.bounds,self.canvas_size)

    def model(self,item):
        options=dict(item['options'],_source_text=item.get('source_text',''))
        return subtitle_model(item['rect'],item.get('lines',()),options) if item.get('lines') else (item['rect'],options)

    def prepare(self,items):
        """Rasterize ready text ahead of its deadline; the due paint only blits it."""
        if not self.bounds: return
        _,_,bw,bh=self.bounds; cw,ch=self.canvas_size
        scale,_,_=raster_mapping((bw,bh),(cw,ch))
        for item in items:
            if not item.get('translation') or not item.get('rect'):continue
            rect,options=self.model(item)
            if not rect or not item.get('translation'): continue
            key=self.tile_key(item)
            if key in self.tiles: continue
            _,_,w,h=rect; sx=sy=scale
            image=QImage(max(1,round(w*sx)),max(1,round(h*sy)),QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            p=QPainter(image); p.scale(sx,sy)
            draw_subtitle(p,QRectF(0,0,w,h),item['translation'],options,item['language']); p.end()
            self.tiles[key]=image
        while len(self.tiles)>24: self.tiles.pop(next(iter(self.tiles)))

    def render_image(self):
        image=QImage(*self.canvas_size,QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        if self.bounds:
            bx,by,bw,bh=self.bounds; cw,ch=self.canvas_size
            scale,padx,pady=raster_mapping((bw,bh),(cw,ch))
            painter=QPainter(image)
            for item in self.items.values():
                if not item.get('translation') or not item.get('rect'):continue
                rect,_=self.model(item)
                if not rect or not item.get('translation'): continue
                tile=self.tiles.get(self.tile_key(item))
                if tile is not None:
                    x,y,w,h=rect
                    painter.drawImage(QRectF(padx+(x-bx)*scale,pady+(y-by)*scale,w*scale,h*scale),tile)
            painter.end()
        return image

    def paintEvent(self,event):
        if self.hidden_for_capture: return
        self.surface.present(int(self.winId()),self.render_image())
        token=tuple((k,v.get('token')) for k,v in self.items.items())
        if token!=self.last_painted:
            self.last_painted=token; self.painted.emit(token)

    def clear(self):
        if not self.items and not self.tiles and self.presentation is None and self.last_painted is None:return
        self.items={}; self.tiles.clear(); self.presentation=None; self.last_painted=None
        if self.native_open:self.surface.present(int(self.winId()),self.render_image())
        else:super().update()

    def hide(self):
        self.clear()
        if self.native_open:_user32().ShowWindow(int(self.winId()),0)
        self.native_open=False
        super().hide()

    def isVisible(self):
        return self.native_open or super().isVisible()

    def update(self,*args):
        if self.native_open:
            self.ensure_nonintrusive(); self.paintEvent(None)
        else:super().update(*args)

    def offscreen_rect(self):
        api=_user32(); x,y,w,h=(api.GetSystemMetrics(i) for i in (76,77,78,79))
        if w<=0 or h<=0:raise RuntimeError('No virtual desktop bounds')
        cw,ch=self.canvas_size
        left=x+w+64
        if left+cw>32767:left=x-cw-64
        if left<-32768 or y+ch>32767:raise RuntimeError('No safe offscreen output placement')
        return left,y,cw,ch

    def ensure_nonintrusive(self):
        target=self.offscreen_rect(); current=W.RECT();api=_user32()
        api.GetWindowRect(int(self.winId()),ctypes.byref(current))
        actual=(current.left,current.top,current.right-current.left,current.bottom-current.top)
        if actual!=target:
            if not api.SetWindowPos(int(self.winId()),None,*target,0x0014):
                self.hide();raise ctypes.WinError(ctypes.get_last_error())
        return target

    def open_on_source(self,source_rect=None,config=None):
        # Keep HWND visibility for WGC, but never show/clamp/raise on a monitor.
        # SetWindowPos moves AND shows atomically; Qt.showNormal would clamp it.
        if source_rect and config:
            record=config['window_sources'].get(config['selected_window'],{}) if config['capture_mode']=='window' else config['monitors'].get(config['selected_monitor'],{})
            from .monitors import pixel_rect
            regions=[pixel_rect(r,source_rect) for r in record.get('regions',[]) if r['active']]
            self.present(self.items,regions,source_rect,config['streamer']['output_size'])
        api=_user32();hwnd=int(self.winId())
        if self.isMinimized() or api.IsIconic(hwnd):
            # Restore state while hidden, then move+show in one native operation.
            # showNormal/ShowWindow(RESTORE) may clamp onto a real monitor first.
            super().hide();self.setWindowState(Qt.WindowState.WindowNoState)
            # Recreate a hidden native handle instead of Windows' visible restore
            # animation. OBS selects this output by its stable title, not HWND.
            self.destroy();hwnd=int(self.winId());self._size_stamp=None;self.native_open=False
        self.native_stream=True;self.sync_size();target=self.offscreen_rect()
        if not _user32().SetWindowPos(int(self.winId()),None,*target,0x0054):
            raise ctypes.WinError(ctypes.get_last_error())
        self.native_open=True;self.paintEvent(None)
        if not api.IsWindowVisible(hwnd) or api.IsIconic(hwnd):
            self.hide();raise RuntimeError('Windows did not expose the offscreen output HWND')

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            if not self.windowHandle().startSystemMove(): self.drag=event.globalPosition().toPoint()-self.pos()
        elif event.button()==Qt.MouseButton.RightButton: self.hide()
    def mouseMoveEvent(self,event):
        if self.drag is not None: self.move(event.globalPosition().toPoint()-self.drag)
    def mouseReleaseEvent(self,event): self.drag=None
    def closeEvent(self,event): self.hide(); event.ignore()
    def capture_hidden(self,hide):
        if self.native_stream:return # Offscreen output never participates in DXGI hide/restore.
        # Native visibility guard for explicitly shown standalone test windows.
        api=_user32(); api.ShowWindow.argtypes=[W.HWND,ctypes.c_int]
        if hide:
            self._capture_was_visible=self.isVisible() and not self.isMinimized()
            self.hidden_for_capture=True
            if self._capture_was_visible: api.ShowWindow(int(self.winId()),0)
        else:
            self.hidden_for_capture=False
            if self._capture_was_visible: api.ShowWindow(int(self.winId()),4); self.repaint()
            self._capture_was_visible=False
