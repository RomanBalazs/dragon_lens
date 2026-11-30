"""Offline, owned Qt layout matrix: synthetic source metadata only."""
import sys,json,threading,os
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
QA=ROOT/'.tools/native-verification/2.4.9'
from PySide6.QtWidgets import QApplication,QPushButton,QLabel
from PySide6.QtGui import QFontDatabase
from PySide6.QtCore import Qt,QPoint
from dragonlens.settings import Settings
from dragonlens.paths import ASSETS
from test_compact_ui import make_window
from test_streamer_246 import dispose
from dragonlens import dialogs,credentials
from dragonlens.i18n import I18n
from dragonlens.support import SupportDialog
app=QApplication([])
for font in ASSETS.glob('*.ttf'):QFontDatabase.addApplicationFont(str(font))
if '--probe' in sys.argv:print(app.primaryScreen().devicePixelRatio());raise SystemExit()
scale=app.primaryScreen().devicePixelRatio();folder=QA/(('ui-mixed-' if os.environ.get('QT_SCREEN_SCALE_FACTORS') else 'ui-scale-')+str(scale));folder.mkdir(exist_ok=True)
dialogs.read_key=lambda _:'';credentials.read_key=lambda _:''
result=dict(scale=scale,screens=[dict(available=list(s.availableGeometry().getRect()),dpr=s.devicePixelRatio()) for s in app.screens()],cases=[])
settings=Settings(folder/'isolated');settings.update({'ui_language':'hu','capture_mode':'monitor','selected_monitor':'owned','google_notice_seen':True,'translate_backend':'google','translate_provider_explicit':True,
    'monitors':{'owned':dict(name='Synthetic source',device='owned-interface',rect=[0,0,1920,1080],regions=[dict(id=str(i),active=True,x=.1,y=.7+(i-1)*.08,w=.8,h=.07) for i in range(1,4)])}})
w=make_window(settings);w.runtime.clear_cache_event=threading.Event();w.show();w.timer.stop();w.output_timer.stop();app.processEvents()
if '--authorized-monitor-move' in sys.argv:
    origin=w.geometry();original_screen=w.screen();route=w.routing_generation;runtime=w.runtime
    signature=w.geometry_signature((1920,1080),settings.get());moves=[]
    for screen in [*app.screens(),original_screen]:
        w.windowHandle().setScreen(screen);w.move(screen.availableGeometry().center()-w.rect().center());app.processEvents();w.fit_compact();app.processEvents()
        assert screen.availableGeometry().contains(w.frameGeometry()),(w.frameGeometry().getRect(),screen.availableGeometry().getRect())
        assert w.runtime is runtime and w.routing_generation==route and w.geometry_signature((1920,1080),settings.get())==signature
        moves.append(dict(available=list(screen.availableGeometry().getRect()),frame=list(w.frameGeometry().getRect()),dpr=w.devicePixelRatioF()))
    w.setGeometry(origin);app.processEvents();result['authorized_monitor_moves']=moves
w.runtime.snapshot()['monitors']=[SimpleNamespace(id='owned',name='Synthetic source',device='owned-interface',rect=(0,0,1920,1080))]
w.tick()
for physical in ((1920,1080),(1366,768)):
    width=min(1100,round(physical[0]/scale)-24);height=min(650,round((physical[1]-48)/scale)-38)
    for mode in (0,1):
        w.mode_tabs.setCurrentIndex(mode);app.processEvents();w.resize(width,height);app.processEvents()
        assert w.width()<=width and w.height()<=height,(w.size().toTuple(),(width,height))
        route=w.routing_generation
        for i in range(6):
            w.workspace.nav_buttons[i].click();app.processEvents();page=w.workspace.pages[i]
            filename=f'{physical[0]}-{physical[1]}-mode{mode}-page{i}.png';w.grab().save(str(folder/filename))
            assert w.routing_generation==route and w.start.isVisible() and w.save_button.isVisible()
            assert w.workspace.rect().contains(w.status.mapTo(w.workspace,w.status.rect().bottomRight()))
            assert page.widget().width()<=page.viewport().width(),(i,page.widget().width(),page.viewport().width())
            # No visible control in the page extends horizontally beyond its scroll content.
            for child in page.widget().findChildren(QPushButton):
                if child.isVisible():
                    left=child.mapTo(page.widget(),QPoint(0,0)).x();assert left>=0 and left+child.width()<=page.widget().width(),(i,child.text(),left,child.width(),page.widget().width(),w.regions.geometry().getRect(),w.regions.viewport().geometry().getRect(),child.parentWidget().geometry().getRect(),child.parentWidget().minimumSizeHint().toTuple())
            result['cases'].append(dict(physical=physical,mode=mode,page=i,size=[w.width(),w.height()],horizontal_clipping=False,screenshot=filename))
        # Check actual existing Settings and Style with the same small logical work budget.
        for cls in (dialogs.SettingsDialog,dialogs.StyleDialog):
            d=cls(settings,w.tr,w.runtime,w) if cls==dialogs.SettingsDialog else cls(settings,w.tr,w)
            d.show();d.resize(max(520,width),max(350,height));app.processEvents()
            if hasattr(d,'scroll'):assert not d.scroll.horizontalScrollBar().isVisible()
            d.grab().save(str(folder/f'{physical[0]}-{physical[1]}-{cls.__name__}.png'));d.hide();d.deleteLater();app.processEvents()
w.tr.set_language('ar');w.rebuild();w.timer.stop();w.output_timer.stop();w.resize(round(1366/scale)-24,round(720/scale)-38);app.processEvents()
assert w.layoutDirection()==Qt.LayoutDirection.RightToLeft
for i in range(6):
    w.workspace.navigate(i);app.processEvents();w.grab().save(str(folder/f'ar-page{i}.png'))
d=SupportDialog(I18n('hu'),w);d.show();app.processEvents();d.grab().save(str(folder/'support.png'));d.hide();d.deleteLater()
dispose(w);(folder/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(dict(passed=True,scale=scale,cases=len(result['cases']))))
