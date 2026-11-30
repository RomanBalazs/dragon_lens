"""Physical monitors with persistent display-interface identities, not list indices."""
from dataclasses import dataclass, asdict
import ctypes
from ctypes import wintypes as W
import hashlib


@dataclass(frozen=True)
class Monitor:
    id: str
    name: str
    device: str
    rect: tuple[int, int, int, int]
    primary: bool = False
    refresh_hz: int = 60

    def json(self): return asdict(self)


def enumerate_monitors():
    user = ctypes.WinDLL('user32', use_last_error=True)
    class INFO(ctypes.Structure):
        _fields_ = [('size', W.DWORD), ('monitor', W.RECT), ('work', W.RECT),
                    ('flags', W.DWORD), ('device', W.WCHAR * 32)]
    class DEVICE(ctypes.Structure):
        _fields_ = [('size', W.DWORD), ('name', W.WCHAR * 32), ('description', W.WCHAR * 128),
                    ('flags', W.DWORD), ('id', W.WCHAR * 128), ('key', W.WCHAR * 128)]
    callback_type = ctypes.WINFUNCTYPE(W.BOOL, W.HMONITOR, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)
    user.GetMonitorInfoW.argtypes = [W.HMONITOR, ctypes.POINTER(INFO)]
    user.EnumDisplayDevicesW.argtypes = [W.LPCWSTR, W.DWORD, ctypes.POINTER(DEVICE), W.DWORD]
    class MODE(ctypes.Structure):
        _fields_=[('name',W.WCHAR*32),('spec',W.WORD),('driver',W.WORD),('size',W.WORD),
                  ('extra',W.WORD),('fields',W.DWORD),('position_union',ctypes.c_byte*16),
                  ('color',ctypes.c_short),('duplex',ctypes.c_short),('resolution',ctypes.c_short),
                  ('tt',ctypes.c_short),('collate',ctypes.c_short),('form',W.WCHAR*32),('dpi',W.WORD),
                  ('bits',W.DWORD),('width',W.DWORD),('height',W.DWORD),('flags',W.DWORD),
                  ('frequency',W.DWORD),('rest',ctypes.c_byte*32)]
    user.EnumDisplaySettingsW.argtypes=[W.LPCWSTR,W.DWORD,ctypes.POINTER(MODE)]
    result = []
    def visit(handle, dc, rect, data):
        info = INFO(size=ctypes.sizeof(INFO))
        if not user.GetMonitorInfoW(handle, ctypes.byref(info)): return True
        display = DEVICE(size=ctypes.sizeof(DEVICE))
        found = user.EnumDisplayDevicesW(info.device, 0, ctypes.byref(display), 1)
        identity = display.id if found and display.id else info.device
        identifier = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:24]
        r = info.monitor
        mode=MODE(size=ctypes.sizeof(MODE)); frequency=60
        if user.EnumDisplaySettingsW(info.device,0xFFFFFFFF,ctypes.byref(mode)) and mode.frequency>1: frequency=mode.frequency
        result.append(Monitor(identifier, display.description or info.device, info.device,
                              (r.left, r.top, r.right-r.left, r.bottom-r.top), bool(info.flags & 1),frequency))
        return True
    user.EnumDisplayMonitors(None, None, callback_type(visit), 0)
    return sorted(result, key=lambda m: (not m.primary, m.id))


def pixel_rect(region, monitor_rect):
    x,y,w,h = monitor_rect
    left = round(region['x']*w); top = round(region['y']*h)
    right = min(w, round((region['x']+region['w'])*w))
    bottom = min(h, round((region['y']+region['h'])*h))
    return x+left, y+top, max(1,right-left), max(1,bottom-top)


def relative_rect(rect, monitor_rect):
    x,y,w,h = monitor_rect; rx,ry,rw,rh = rect
    left=max(0.,min(.99,(rx-x)/w)); top=max(0.,min(.99,(ry-y)/h))
    return dict(x=left,y=top,w=max(.001,min(1-left,rw/w)),h=max(.001,min(1-top,rh/h)))
