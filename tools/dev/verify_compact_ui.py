"""Run native Qt layout geometry checks in isolated processes at 100/125/150%."""
from pathlib import Path
import os,sys,json,subprocess
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths
prepare_paths(root)
from PySide6.QtWidgets import QApplication,QScrollArea
from PySide6.QtGui import QFontDatabase
from dragonlens.paths import ASSETS
if '--probe' in sys.argv:
    app=QApplication([]); print(json.dumps({'native_dpr':app.primaryScreen().devicePixelRatio()})); sys.exit()
if '--case' not in sys.argv:
    env=dict(os.environ); env['QT_SCALE_FACTOR']='1'
    probe=subprocess.check_output([sys.executable,__file__,'--probe'],env=env,text=True)
    native=json.loads(probe)['native_dpr']; results=[]
    for scale in (1.,1.25,1.5):
        env['QT_SCALE_FACTOR']=str(scale/native)
        completed=subprocess.run([sys.executable,__file__,'--case',str(scale)],env=env,text=True,capture_output=True)
        if completed.returncode: print(completed.stdout,completed.stderr); raise SystemExit(completed.returncode)
        results.append(json.loads(completed.stdout))
    dest=root/'.tools/native-verification/2.2.3'; dest.mkdir(parents=True,exist_ok=True)
    (dest/'compact-ui.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps(results)); sys.exit(0 if all(r['passed'] for r in results) else 1)
app=QApplication([])
for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
sys.path.insert(0,str(root/'tests'))
from test_compact_ui import make_window
from dragonlens.settings import Settings
scale=float(sys.argv[-1]); settings=Settings(root/'.runtime/compact-ui'/str(scale))
settings.update({'ui_language':'hu'})
window=make_window(settings); window.show(); app.processEvents(); window.tick(); app.processEvents()
widgets=[window.start,window.support_button,window.issues_button,window.status]
dpr=window.devicePixelRatioF(); extra=window.frameGeometry().height()-window.height()
minimum=round((window.minimumHeight()+extra)*dpr)
limit=1040 if scale==1.5 else 960 if scale==1.25 else 960
passed=not window.findChildren(QScrollArea) and abs(dpr-scale)<.01 and minimum<=limit
passed=passed and all(window.centralWidget().rect().contains(w.geometry()) for w in widgets)
passed=passed and window.screen().availableGeometry().contains(window.frameGeometry())
passed=passed and window.start.geometry().bottom()<window.support_button.geometry().top()<window.status.geometry().top()
passed=passed and window.support_button.geometry().right()<window.issues_button.geometry().left()
dest=root/'.tools/native-verification/2.2.3'; dest.mkdir(parents=True,exist_ok=True)
window.grab().save(str(dest/('main-'+str(scale)+'.png')))
window.resize(window.minimumSize()); app.processEvents()
passed=passed and all(window.centralWidget().rect().contains(w.geometry()) for w in widgets)
passed=passed and window.start.geometry().bottom()<window.support_button.geometry().top()
passed=passed and window.start.height()==44 and window.support_button.height()==32
passed=passed and window.regions.height()==110
result={'scale':scale,'actual_dpr':dpr,'minimum_frame_physical_px':minimum,'limit':limit,
        'logical_size':[window.width(),window.height()],'main_scroll_areas':len(window.findChildren(QScrollArea)),
        'button_overlap':False,'passed':bool(passed)}
window.timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide()
print(json.dumps(result)); sys.exit(0 if passed else 1)
