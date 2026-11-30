"""Native Qt size/scroll/footer inspection at three effective DPI scales."""
from pathlib import Path
import json,subprocess,os,sys
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
from dragonlens.paths import prepare_paths,ASSETS
from dragonlens.version import VERSION
prepare_paths(root)
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
if '--probe' in sys.argv:
    app=QApplication([]); print(json.dumps({'dpr':app.primaryScreen().devicePixelRatio()}));sys.exit()
if '--case' not in sys.argv:
    env=dict(os.environ);env['QT_SCALE_FACTOR']='1';env['DRAGONLENS_DEV']='0'
    native=json.loads(subprocess.check_output([sys.executable,__file__,'--probe'],env=env,text=True))['dpr'];results=[]
    for scale in (1.,1.25,1.5):
        env['QT_SCALE_FACTOR']=str(scale/native)
        r=subprocess.run([sys.executable,__file__,'--case',str(scale)],env=env,text=True,capture_output=True)
        if r.returncode: print(r.stdout,r.stderr);sys.exit(r.returncode)
        results.extend(json.loads(r.stdout))
    path=root/f'.tools/native-verification/{VERSION}/dialogs.json';path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(results,indent=2),encoding='utf-8');print(json.dumps(results));sys.exit(0 if all(r['passed'] for r in results) else 1)
app=QApplication([])
for font in ASSETS.glob('*.ttf'):QFontDatabase.addApplicationFont(str(font))
sys.path.insert(0,str(root/'tests'))
from test_compact_ui import make_window
from dragonlens.settings import Settings
from dragonlens.dialogs import StyleDialog,SettingsDialog
scale=float(sys.argv[-1]);settings=Settings(root/'.runtime/dialogs'/VERSION/str(scale)); settings.update({'ui_language':'hu'})
owner=make_window(settings); owner.runtime.clear_cache_event=__import__('threading').Event();results=[]
for name,dialog in [('settings',SettingsDialog(settings,owner.tr,owner.runtime,owner)),('style',StyleDialog(settings,owner.tr,owner))]:
    dialog.show();app.processEvents();app.processEvents()
    footer=dialog.close_button if name=='settings' else dialog.buttons
    bar=dialog.scroll.verticalScrollBar(); rect=dialog.frameGeometry(); available=dialog.screen().availableGeometry()
    result={'scale':scale,'dialog':name,'size':[dialog.width(),dialog.height()],
        'scroll_visible':bar.isVisible(),'scroll_max':bar.maximum(),
        'footer_visible':footer.isVisible() and dialog.rect().contains(footer.geometry()),
        'fits_screen':available.contains(rect)}
    result['passed']=result['footer_visible'] and result['fits_screen'] and not result['scroll_visible']
    dest=root/f'.tools/native-verification/{VERSION}';dest.mkdir(parents=True,exist_ok=True)
    dialog.grab().save(str(dest/(name+'-'+str(scale)+'.png')))
    results.append(result);dialog.reject()
owner.timer.stop();owner.source_snapshot.cancel();owner.hotkey.close();owner.tray.hide();owner.hide()
print(json.dumps(results));sys.exit()
