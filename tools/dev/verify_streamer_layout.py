"""Actual native Qt geometry at 100/125/150%, in both 2.3 views."""
from pathlib import Path
import sys,os,json,subprocess
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
from dragonlens.version import VERSION
prepare_paths(root)
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
if '--probe' in sys.argv:
    app=QApplication([]); print(app.primaryScreen().devicePixelRatio()); raise SystemExit()
if '--case' not in sys.argv:
    results=[]
    env=dict(os.environ); env['QT_SCALE_FACTOR']='1'
    native=float(subprocess.check_output([sys.executable,__file__,'--probe'],env=env,text=True))
    for scale in (1.,1.25,1.5):
        env=dict(os.environ); env['QT_SCALE_FACTOR']=str(scale/native)
        run=subprocess.run([sys.executable,__file__,'--case',str(scale)],env=env,text=True,capture_output=True)
        if run.returncode: print(run.stdout,run.stderr); raise SystemExit(run.returncode)
        results.extend(json.loads(run.stdout))
    output=root/f'.tools/native-verification/{VERSION}'; output.mkdir(parents=True,exist_ok=True)
    (output/'layout.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps(results)); raise SystemExit(0 if all(r['passed'] for r in results) else 1)
app=QApplication([])
for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
sys.path.insert(0,str(root/'tests'))
from test_compact_ui import make_window
from dragonlens.settings import Settings
from dragonlens.streamer_output import ObsHelpDialog
scale=float(sys.argv[-1]); settings=Settings(root/'.runtime/stream-layout'/str(scale)); settings.update({'ui_language':'hu','ui':{'mode':'user'}})
window=make_window(settings); window.show(); app.processEvents(); window.tick(); app.processEvents()
output=root/f'.tools/native-verification/{VERSION}'; output.mkdir(parents=True,exist_ok=True); results=[]
for mode in (0,1):
    window.mode_tabs.setCurrentIndex(mode); app.processEvents(); window.fit_compact(); app.processEvents()
    window.resize(window.minimumSize()); app.processEvents()
    bounds=window.centralWidget().rect(); available=window.screen().availableGeometry()
    passed=all(bounds.contains(w.geometry()) for w in (window.start,window.status,window.mode_tabs)) and available.contains(window.frameGeometry())
    passed=passed and window.start.geometry().bottom()<window.status.geometry().top()
    window.grab().save(str(output/f'layout-{scale}-{mode}.png'))
    results.append(dict(scale=scale,dpr=window.devicePixelRatioF(),mode=('user','streamer')[mode],size=[window.width(),window.height()],regions_height=window.regions.height(),frame=window.frameGeometry().getRect(),available=available.getRect(),widgets_fit=all(bounds.contains(w.geometry()) for w in (window.start,window.status,window.mode_tabs)),passed=passed))
if scale==1.:
    help=ObsHelpDialog(window.tr,2000,'regions',window); help.show(); app.processEvents(); help.grab().save(str(output/'obs-guide.png')); help.hide()
window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide(); window.output.hide()
print(json.dumps(results)); sys.exit(0 if all(r['passed'] for r in results) else 1)
