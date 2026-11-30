"""Native owned Qt source + real WGC preview + Qt mouse/key editor regression."""
from pathlib import Path
import json,sys,time,hashlib
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
prepare_paths(root)
from PySide6.QtCore import QTimer,QPoint,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from dragonlens import desktop_ui,monitor_runtime
from dragonlens.settings import Settings
from dragonlens.monitor_runtime import DesktopRuntime,LogTail
from dragonlens.monitors import enumerate_monitors
from dragonlens.windows import enumerate_windows,client_rect
from source_fixture import Source

app=QApplication([])
for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
source=Source(enumerate_monitors()[0]);source.setWindowTitle('DragonLens 2.2.3 owned source A');source.show()
settings=Settings(root/'.runtime/regions223');settings.update({'capture_mode':'window','selected_window':'','window_sources':{},'google_notice_seen':True})
monitor_runtime.enumerate_windows=lambda:enumerate_windows(exclude_own=False)
runtime=DesktopRuntime(settings);window=desktop_ui.MainWindow(settings,runtime,LogTail());window.show()
original_editor=desktop_ui.RegionEditor;result={'passed':False,'real_wgc':True,'automated_native_qt_test':True};began=time.monotonic();phase=0;sid=None
class TestEditor(original_editor):
    def showEvent(self,event):
        super().showEvent(event);QTimer.singleShot(150,self.draw)
    def draw(self):
        result['preview_visible']=self.background is not None and not self.background.isNull()
        QTest.mousePress(self,Qt.MouseButton.LeftButton,pos=QPoint(60,60))
        QTest.mouseMove(self,QPoint(self.width()//2,self.height()//2));QTest.mouseRelease(self,Qt.MouseButton.LeftButton,pos=QPoint(self.width()//2,self.height()//2))
        result['relative_region']=dict(self.region)
        self.grab().save(str(root/'.tools/native-verification/2.2.3/region-preview.png'))
        QTest.keyClick(self,Qt.Key.Key_Return)
desktop_ui.RegionEditor=TestEditor
def setup():
    global sid,phase
    item=next(w for w in enumerate_windows(exclude_own=False) if w.hwnd==int(source.winId()))
    sid=settings.select_window(item);runtime.refresh_event.set();phase=1
def finish():
    result['elapsed_ms']=round((time.monotonic()-began)*1000)
    original=json.loads((root/'.tools/native-verification/2.2.3/diagnosis.json').read_text(encoding='utf-8'))['capture_layers_before_sha256']
    result['protected_layers_unchanged']=all(hashlib.sha256((root/'dragonlens'/n).read_bytes()).hexdigest()==sha for n,sha in original.items())
    result['passed']=all(result.get(k) for k in ('add_enabled_while_stopped','title_change_kept_source','preview_visible','saved_region','minimized_disabled','restored_enabled','closed_disabled','regions_preserved','protected_layers_unchanged'))
    (root/'.tools/native-verification/2.2.3/regions.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result),flush=True)
    window.source_snapshot.cancel();runtime.shutdown();window.quit();source.close();app.exit(0 if result['passed'] else 1)
def tick():
    global phase
    if time.monotonic()-began>18:result['timeout_phase']=phase;finish();return
    if phase==1 and window.add.isEnabled():
        result['add_enabled_while_stopped']=not runtime.snapshot()['running'];source.setWindowTitle('DragonLens 2.2.3 owned source B');phase=2
    elif phase==2 and any(w.title.endswith('source B') for w in runtime.snapshot()['windows']):
        result['title_change_kept_source']=settings.get()['selected_window']==sid and window.add.isEnabled()
        phase=3;window.add_region()
    elif phase==3 and settings.get()['window_sources'][sid]['regions']:
        result['saved_region']=len(settings.get()['window_sources'][sid]['regions'])==1
        source.showMinimized();phase=4
    elif phase==4 and not window.add.isEnabled():
        result['minimized_disabled']='minimal' in window.add.toolTip();source.showNormal();phase=5
    elif phase==5 and window.add.isEnabled():
        result['restored_enabled']=True;source.close();phase=6
    elif phase==6 and not window.add.isEnabled():
        result['closed_disabled']=True;result['regions_preserved']=len(settings.get()['window_sources'][sid]['regions'])==1;finish()
timer=QTimer();timer.timeout.connect(tick);timer.start(100);QTimer.singleShot(400,setup)
sys.exit(app.exec())
