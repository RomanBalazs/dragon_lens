"""Read-only icon metadata of our isolated frozen process; no UI input or GDI allocation."""
from pathlib import Path
import sys,json,ctypes
from ctypes import wintypes as W
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.9-rev3'
pid=int(sys.argv[1]);api=ctypes.WinDLL('user32',use_last_error=True)
api.GetWindowThreadProcessId.argtypes=[W.HWND,ctypes.POINTER(W.DWORD)]
api.GetWindowTextLengthW.argtypes=[W.HWND];api.GetWindowTextW.argtypes=[W.HWND,W.LPWSTR,ctypes.c_int]
api.SendMessageTimeoutW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM,W.UINT,W.UINT,ctypes.POINTER(ctypes.c_size_t)]
api.SendMessageTimeoutW.restype=ctypes.c_ssize_t
api.GetClassLongPtrW.argtypes=[W.HWND,ctypes.c_int];api.GetClassLongPtrW.restype=ctypes.c_void_p
found=[];callback_type=ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
def visit(hwnd,_):
    owner=W.DWORD();api.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
    if owner.value!=pid:return True
    title=ctypes.create_unicode_buffer(api.GetWindowTextLengthW(hwnd)+1);api.GetWindowTextW(hwnd,title,len(title))
    if title.value=='DragonLens 2.4.9':found.append(hwnd)
    return True
callback=callback_type(visit);api.EnumWindows.argtypes=[callback_type,W.LPARAM];api.EnumWindows(callback,0)
assert len(found)==1,'Expected one owned frozen main window'
result={}
for name,size in (('window_small',0),('window_large',1)):
    handle=ctypes.c_size_t();ok=api.SendMessageTimeoutW(found[0],0x7F,size,0,2,500,ctypes.byref(handle))
    result[name]=bool(ok and handle.value)
assert result['window_small'] and result['window_large'],'Native window/taskbar-fallback icons missing'
result.update(passed=True,read_only=True,taskbar_per_window_icon_metadata=True,pinned_taskbar_cache_visually_verified=False)
(QA/'native-icon.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
