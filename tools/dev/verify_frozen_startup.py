"""Relocate and launch the real user EXE without any developer/test command-line flags."""
from pathlib import Path
import ctypes,json,os,shutil,subprocess,sys,time,hashlib
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths
prepare_paths(root)
from dragonlens.settings import Settings
from dragonlens.version import VERSION
from PyInstaller.archive.readers import CArchiveReader
dev='--dev' in sys.argv
destination=root/('.tools/portable-relocation22-dev/DragonLens' if dev else '.tools/portable-relocation22/DragonLens')
source=root/('dist/portable-dev/DragonLens' if dev else 'dist/portable-user/DragonLens')
# The second view uses the exact relocated package just checked in the first run.
reuse='--streamer' in sys.argv and (destination/'DragonLens.exe').exists() and hashlib.sha256((destination/'DragonLens.exe').read_bytes()).digest()==hashlib.sha256((source/'DragonLens.exe').read_bytes()).digest()
def verified_copy(src,dst):
    src=Path(src); dst=Path(dst)
    if dst.is_file() and src.stat().st_size==dst.stat().st_size:
        with src.open('rb') as a,dst.open('rb') as b:
            if hashlib.file_digest(a,'sha256').digest()==hashlib.file_digest(b,'sha256').digest(): return str(dst)
    return shutil.copy2(src,dst)
if not reuse: shutil.copytree(source,destination,dirs_exist_ok=True,copy_function=verified_copy)
s=Settings(destination); s.update({'google_notice_seen':True,'minimize_to_tray':False,'ui':{'mode':'streamer' if '--streamer' in sys.argv else 'user'}})
exe=destination/'DragonLens.exe'; archive=CArchiveReader(str(exe)); pyz=archive.open_embedded_archive('PYZ.pyz')
scope={}; exec(pyz.extract('dragonlens.build_info'),scope)
report={'version':VERSION,'ui_mode':s.get()['ui']['mode'],'exe':str(exe),'sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'dev_build':scope['DEV_BUILD'],
        'updater_module_absent':'dragonlens.updates' not in pyz.toc,
        'dev_demo_absent':all(name not in pyz.toc for name in ('dragonlens.demo','dragonlens.verification','tools.dev'))}
env=dict(os.environ); env['DRAGONLENS_DEV']='1'; env['DRAGONLENS_HOME']=str(root/'must-not-write-here')
process=subprocess.Popen([str(exe)],cwd=root,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
user=ctypes.windll.user32; user.FindWindowW.argtypes=[ctypes.c_wchar_p,ctypes.c_wchar_p]; user.FindWindowW.restype=ctypes.c_void_p
user.IsHungAppWindow.argtypes=[ctypes.c_void_p]
user.PostMessageW.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_size_t,ctypes.c_ssize_t]
from ctypes import wintypes
user.GetWindowThreadProcessId.argtypes=[ctypes.c_void_p,ctypes.POINTER(wintypes.DWORD)]
user.GetWindowTextW.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_int]
def own_main_window():
    found=[]; callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    def visit(handle,unused):
        pid=wintypes.DWORD(); user.GetWindowThreadProcessId(handle,ctypes.byref(pid))
        if pid.value==process.pid:
            title=ctypes.create_unicode_buffer(256); user.GetWindowTextW(handle,title,256)
            if title.value=='DragonLens '+VERSION: found.append(handle)
        return True
    user.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]; user.EnumWindows(callback_type(visit),0)
    return found[0] if len(found)==1 else None
try:
    until=time.monotonic()+30; hwnd=None
    while time.monotonic()<until and process.poll() is None:
        hwnd=own_main_window()
        if hwnd: break
        time.sleep(.2)
    assert hwnd,'EXE did not open a native main window'
    time.sleep(2)
    report.update(native_window_visible=bool(user.IsWindowVisible(ctypes.c_void_p(hwnd))),
                  responsive=not user.IsHungAppWindow(hwnd),settings_beside_exe=s.path.exists(),
                  logs_beside_exe=(destination/'logs/dragonlens.log').exists(),
                  temp_beside_exe=(destination/'.runtime/temp').is_dir(),
                  override_ignored=not (root/'must-not-write-here').exists())
    report['updater_build_gate_correct']=report['updater_module_absent']==(not dev) and report['dev_build']==dev
    report['passed']=all(report[k] for k in ('updater_build_gate_correct','dev_demo_absent','native_window_visible','responsive','settings_beside_exe','logs_beside_exe','temp_beside_exe','override_ignored'))
finally:
    if hwnd: user.PostMessageW(hwnd,0x10,0,0)
    try: process.wait(timeout=8)
    except subprocess.TimeoutExpired: process.terminate(); process.wait(timeout=5)
name=('streamer-' if '--streamer' in sys.argv else '')+('frozen-dev-startup.json' if dev else 'frozen-startup.json')
output=root/('.tools/native-verification/'+VERSION+'/'+name); output.parent.mkdir(parents=True,exist_ok=True); output.write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report)); sys.exit(0 if report.get('passed') else 1)
