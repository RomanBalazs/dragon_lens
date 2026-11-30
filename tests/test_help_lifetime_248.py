"""Synchronized owner retirement under worker GC, native HWND recreation50x."""
import threading,gc,ctypes,time,json
from ctypes import wintypes as W
import pytest,shiboken6
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import QCoreApplication,QEvent,Qt
from PySide6.QtTest import QTest
from dragonlens.output_window import OutputWindow
from dragonlens.windows import _user32,window_rect
from dragonlens.monitors import enumerate_monitors
from dragonlens.monitor_runtime import overlaps
from test_obs_help import test_obs_not_running_opens_help_automatically as exercise_help,retire_help_owner

_app=None
def test_fifty_help_owner_gc_and_native_recreation_cycles(manager,monkeypatch):
    global _app
    _app=QApplication.instance() or QApplication([]);app=_app
    creator=threading.get_ident();destroyed=[];counts=[]
    kernel=ctypes.WinDLL('kernel32');kernel.GetCurrentProcess.restype=W.HANDLE
    user=_user32();user.GetGuiResources.argtypes=[W.HANDLE,W.DWORD];process=kernel.GetCurrentProcess()
    for cycle in range(50):
        owner=QWidget();owner.destroyed.connect(lambda *_:destroyed.append(threading.get_ident()),Qt.ConnectionType.DirectConnection)
        with pytest.MonkeyPatch.context() as patch:
            try:exercise_help(manager,app,patch,'hu' if cycle%2==0 else 'en',owner)
            finally:retire_help_owner(owner,app)
        assert not shiboken6.isValid(owner)
        output=OutputWindow();output.open_on_source();original=int(output.winId())
        user.ShowWindow(original,6);output.open_on_source()
        assert not output.isMinimized() and not any(overlaps(window_rect(int(output.winId())),m.rect) for m in enumerate_monitors())
        recreated=int(output.winId())
        if recreated!=original:assert not user.IsWindow(original)
        surface=output.surface;output.hide();output.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
        assert surface.dc is None and surface.bitmap is None
        assert not user.IsWindow(recreated)
        del owner,output
        complete=threading.Event()
        def collect():gc.collect();complete.set()
        worker=threading.Thread(target=collect,name='owned-regression-GC')
        worker.start();assert complete.wait(3);worker.join(3);assert not worker.is_alive()
        # Count only after posted deletions AND their resulting native messages
        # are delivered. Windows/Qt retirement is asynchronous; a single
        # sendPostedEvents can itself enqueue another round of notifications.
        for _ in range(2):
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
        QTest.qWait(20)
        counts.append((user.GetGuiResources(process,0),user.GetGuiResources(process,1)))
    assert destroyed==[creator]*50
    print('RESOURCE248 '+json.dumps(counts))
    assert all(counts[-1][i]<=counts[4][i]+12 for i in (0,1)),counts
