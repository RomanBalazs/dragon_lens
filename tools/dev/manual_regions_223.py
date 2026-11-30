"""Manual CUA harness: normal product UI, isolated data, an owned native source."""
from pathlib import Path
import sys,subprocess,json,time
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
prepare_paths(root)
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QFontDatabase
from dragonlens.settings import Settings
from dragonlens.monitor_runtime import DesktopRuntime,LogTail
from dragonlens.desktop_ui import MainWindow
from dragonlens.monitors import enumerate_monitors
from source_fixture import Source
app=QApplication([])
for font in ASSETS.glob('*.ttf'):QFontDatabase.addApplicationFont(str(font))
if '--source' in sys.argv:
    source=Source(enumerate_monitors()[0]);source.setWindowFlags(Qt.WindowType.Window)
    source.setWindowTitle('DragonLens 2.2.3 Manual Source');source.show()
    def normal_source():
        import ctypes
        from dragonlens.windows import _user32
        _user32().SetWindowPos(int(source.winId()),ctypes.c_void_p(-2),0,0,0,0,0x0013)
    QTimer.singleShot(200,normal_source);QTimer.singleShot(300000,app.quit);sys.exit(app.exec())
child=subprocess.Popen([sys.executable,__file__,'--source'],cwd=root)
settings=Settings(root/'.runtime/manual223');settings.update({'google_notice_seen':True,'capture_mode':'window','selected_window':'','window_sources':{}})
runtime=DesktopRuntime(settings);window=MainWindow(settings,runtime,LogTail());window.show()
output=root/'.tools/native-verification/2.2.3/manual-regions.json';result={'native':{},'browser':{},'translation_network_used':False};started=time.monotonic()
def kind(record):return 'browser' if record.get('process','').lower() in ('brave.exe','chrome.exe','msedge.exe','firefox.exe') else 'native'
def snapshot(value):
    record,image,stamp,error=value
    result[kind(record)].update(preview_received=image is not None,error_code=error)
window.source_snapshot.finished.connect(snapshot)
def observe():
    for record in settings.get()['window_sources'].values():
        result[kind(record)]['saved_regions']=len(record['regions'])
    result['passed']=all(result[k].get('preview_received') and result[k].get('saved_regions',0)>0 for k in ('native','browser'))
    output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    if time.monotonic()-started>300:window.quit()
timer=QTimer();timer.timeout.connect(observe);timer.start(300)
try:sys.exit(app.exec())
finally:
    observe();runtime.shutdown();child.terminate();child.wait(timeout=5)
