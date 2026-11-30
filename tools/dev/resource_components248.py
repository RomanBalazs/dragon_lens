"""Offline isolation of help/native recreation/worker-GC resource ownership."""
from pathlib import Path
import sys,json,subprocess,threading,gc,ctypes,time,os,collections
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
QA=ROOT/'.tools/native-verification/2.4.8'
if len(sys.argv)==1:
    results=[]
    for case in ('help','output','collect'):
        run=subprocess.run([sys.executable,__file__,case],capture_output=True,text=True,timeout=100)
        (QA/('resource-component-'+case+'.txt')).write_text(run.stdout+'\n'+run.stderr,encoding='utf-8')
        results.append(dict(case=case,exit=run.returncode))
    print(results);raise SystemExit()
from ctypes import wintypes as W
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtTest import QTest
from dragonlens.windows import _user32
from dragonlens.settings import Settings
from dragonlens.output_window import OutputWindow
from dragonlens.monitors import enumerate_monitors
from dragonlens.windows import window_rect
from dragonlens.monitor_runtime import overlaps
from test_obs_help import test_obs_not_running_opens_help_automatically as help_body,retire_help_owner
import pytest
case=sys.argv[1];app=QApplication([]);settings=Settings(QA/('resource-'+case+'-settings'));counts=[]
k=ctypes.WinDLL('kernel32');k.GetCurrentProcess.restype=W.HANDLE;process=k.GetCurrentProcess()
u=_user32();u.GetGuiResources.argtypes=[W.HANDLE,W.DWORD]
u.FindWindowExW.argtypes=[W.HWND,W.HWND,W.LPCWSTR,W.LPCWSTR];u.FindWindowExW.restype=W.HWND
u.GetClassNameW.argtypes=[W.HWND,W.LPWSTR,ctypes.c_int];u.GetWindowThreadProcessId.argtypes=[W.HWND,ctypes.POINTER(W.DWORD)]
def owned_message_windows():
    classes=collections.Counter();after=None
    for _ in range(10000):
        after=u.FindWindowExW(W.HWND(-3),after,None,None)
        if not after:break
        pid=W.DWORD();u.GetWindowThreadProcessId(after,ctypes.byref(pid))
        if pid.value==os.getpid():
            name=ctypes.create_unicode_buffer(512);u.GetClassNameW(after,name,512);classes[name.value]+=1
    return dict(classes)
destroyed=[]
for cycle in range(50 if case=='both' else 20):
    if case in ('help','both'):
        owner=QWidget()
        owner.destroyed.connect(lambda *_:destroyed.append(threading.get_ident()),__import__('PySide6.QtCore',fromlist=['Qt']).Qt.ConnectionType.DirectConnection)
        with pytest.MonkeyPatch.context() as patch:
            try:help_body(settings,app,patch,'hu' if cycle%2==0 else 'en',owner)
            finally:retire_help_owner(owner,app)
        del owner
    if case in ('output','both'):
        output=OutputWindow();output.open_on_source();u.ShowWindow(int(output.winId()),6);output.open_on_source()
        assert not any(overlaps(window_rect(int(output.winId())),m.rect) for m in enumerate_monitors())
        output.hide();output.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents();del output
    worker=threading.Thread(target=gc.collect);worker.start();worker.join(3);assert not worker.is_alive()
    for _ in range(2):QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
    QTest.qWait(20)
    counts.append((u.GetGuiResources(process,0),u.GetGuiResources(process,1)))
    if case=='both' and cycle in (4,9,19,49):print('MESSAGE WINDOWS',cycle,owned_message_windows(),flush=True)
print(json.dumps(dict(case=case,counts=counts)),flush=True)
