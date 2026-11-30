"""HWND enumeration and physical window bounds, with no screen capture."""
from dataclasses import dataclass
import ctypes
from ctypes import wintypes
from pathlib import PureWindowsPath
import os
import re


@dataclass(frozen=True)
class Window:
    hwnd:int
    title:str
    process:str
    pid:int
    rect:tuple[int,int,int,int]


def _user32():
    api=ctypes.WinDLL('user32',use_last_error=True)
    api.IsWindow.argtypes=[wintypes.HWND]; api.IsWindow.restype=wintypes.BOOL
    api.IsWindowVisible.argtypes=[wintypes.HWND]; api.IsWindowVisible.restype=wintypes.BOOL
    api.IsIconic.argtypes=[wintypes.HWND]; api.IsIconic.restype=wintypes.BOOL
    api.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    api.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    api.GetWindowTextLengthW.argtypes=[wintypes.HWND]
    api.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    api.GetWindowLongPtrW.argtypes=[wintypes.HWND,ctypes.c_int]; api.GetWindowLongPtrW.restype=ctypes.c_ssize_t
    api.SetWindowLongPtrW.argtypes=[wintypes.HWND,ctypes.c_int,ctypes.c_ssize_t]; api.SetWindowLongPtrW.restype=ctypes.c_ssize_t
    api.SetWindowPos.argtypes=[wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT]
    return api


def window_rect(hwnd):
    api=_user32()
    if not api.IsWindow(hwnd) or not api.IsWindowVisible(hwnd) or api.IsIconic(hwnd): return None
    rect=wintypes.RECT()
    try:
        dwm=ctypes.WinDLL('dwmapi')
        dwm.DwmGetWindowAttribute.argtypes=[wintypes.HWND,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD]
        if dwm.DwmGetWindowAttribute(hwnd,9,ctypes.byref(rect),ctypes.sizeof(rect))!=0:
            api.GetWindowRect(hwnd,ctypes.byref(rect))
    except OSError:
        api.GetWindowRect(hwnd,ctypes.byref(rect))
    return (rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top) if rect.right>rect.left and rect.bottom>rect.top else None


def client_rect(hwnd):
    """Client bounds in physical desktop pixels, including negative monitor positions."""
    api=_user32()
    if not api.IsWindow(hwnd) or not api.IsWindowVisible(hwnd) or api.IsIconic(hwnd): return None
    api.GetClientRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    api.ClientToScreen.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.POINT)]
    rect=wintypes.RECT(); origin=wintypes.POINT()
    if not api.GetClientRect(hwnd,ctypes.byref(rect)) or not api.ClientToScreen(hwnd,ctypes.byref(origin)): return None
    return (origin.x,origin.y,rect.right,rect.bottom) if rect.right>0 and rect.bottom>0 else None


def selected_window(record,windows):
    if not record or not record.get('hwnd'): return None
    return next((w for w in windows if w.hwnd==record['hwnd'] and w.pid==record.get('pid')
                 and w.process.casefold()==record['process'].casefold()),None)


def process_name(pid):
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]; kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.OpenProcess(0x1000,False,pid)
    if not handle: return ''
    try:
        buffer=ctypes.create_unicode_buffer(32768); length=wintypes.DWORD(len(buffer))
        return PureWindowsPath(buffer.value).name if kernel.QueryFullProcessImageNameW(handle,0,buffer,ctypes.byref(length)) else ''
    finally:
        kernel.CloseHandle(handle)


def enumerate_windows(exclude_own=True,include_tools=False):
    if os.name!='nt': return []
    api=_user32(); result=[]
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    def visit(hwnd,_):
        if not api.IsWindowVisible(hwnd): return True
        length=api.GetWindowTextLengthW(hwnd)
        if not length: return True
        pid=wintypes.DWORD(); api.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
        if exclude_own and pid.value==os.getpid(): return True
        # Exclude utility/overlay windows and our other instances.
        if not include_tools and api.GetWindowLongPtrW(hwnd,-20)&0x80: return True
        title=ctypes.create_unicode_buffer(length+1); api.GetWindowTextW(hwnd,title,len(title))
        process=process_name(pid.value)
        if process.lower()=='dragonlens.exe' and title.value!='DragonLens Demo Source': return True
        rect=window_rect(hwnd)
        if title.value.strip() and rect and rect[2]>0 and rect[3]>0:
            result.append(Window(int(hwnd),title.value,process,pid.value,rect))
        return True
    callback=callback_type(visit)
    api.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]
    api.EnumWindows(callback,0)
    return sorted(result,key=lambda w:(w.process.casefold(),w.title.casefold()))


def match_window(profile, windows):
    selected_title=profile['window_title']; selected_process=profile['window_process']
    if selected_title or selected_process:
        exact=[w for w in windows if (not selected_title or w.title==selected_title) and (not selected_process or w.process.casefold()==selected_process.casefold())]
        if exact: return exact[0]
        # Title may change across a game restart; prefer the chosen process.
        if selected_process:
            candidates=[w for w in windows if w.process.casefold()==selected_process.casefold()]
            if len(candidates)==1: return candidates[0]
        return None
    pp,tp=profile['process_pattern'],profile['title_pattern']
    if not pp and not tp: return None
    # Runtime identification uses either process or title, rather than guessed IDs alone.
    candidates=[w for w in windows if (pp and re.search(pp,w.process)) or (tp and re.search(tp,w.title))]
    candidates.sort(key=lambda w:(bool(tp and re.search(tp,w.title)),bool(pp and re.search(pp,w.process))),reverse=True)
    return candidates[0] if candidates else None


def set_click_through(hwnd):
    api=_user32()
    value=api.GetWindowLongPtrW(hwnd,-20)|0x20|0x80000|0x80|0x08000000
    api.SetWindowLongPtrW(hwnd,-20,value)


def position_overlay(hwnd,rect):
    x,y,w,h=rect
    _user32().SetWindowPos(hwnd,ctypes.c_void_p(-1),x,y,max(1,w),max(1,h),0x0010|0x0040)


def startup_enabled(enabled,executable):
    import winreg
    command=f'"{executable}" --tray'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
        if enabled: winreg.SetValueEx(key,'DragonLens',0,winreg.REG_SZ,command)
        else:
            try: winreg.DeleteValue(key,'DragonLens')
            except FileNotFoundError: pass
