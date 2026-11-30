"""Owned, offline matrix for the changed warning/branding pages. No live capture."""
from pathlib import Path
import sys,json
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
QA=ROOT/'.tools/native-verification/2.4.9-rev3'
from PySide6.QtWidgets import QApplication,QLabel
from PySide6.QtGui import QFontDatabase
from PySide6.QtCore import Qt,QPoint
from dragonlens.paths import ASSETS
from dragonlens.settings import Settings
from dragonlens.windows import Window
from dragonlens import desktop_ui as ui
from test_compact_ui import make_window
from test_streamer_246 import dispose
app=QApplication([])
if '--probe' in sys.argv:print(app.primaryScreen().devicePixelRatio());raise SystemExit()
for font in ASSETS.glob('*.ttf'):QFontDatabase.addApplicationFont(str(font))
scale=app.primaryScreen().devicePixelRatio();folder=QA/f'layout-{scale}';folder.mkdir(exist_ok=True)
manager=Settings(folder/'isolated');manager.update({'ui_language':'hu','translate_backend':'google','translate_provider_explicit':True})
manager.select_window(Window(9,'Owned synthetic source','fixture.exe',1,(0,0,1280,720)))
for _ in range(3):manager.add_source_region()
manager.update({'monitors':{'owned':dict(name='Owned synthetic monitor',device='fixture-interface',rect=[-1366,0,1366,768],regions=[dict(id='1',active=True,x=.1,y=.8,w=.8,h=.2)])},'selected_monitor':'owned'})
ui.probe=lambda record:'' if record else 'no_source'
w=make_window(manager);w.show();w.timer.stop();w.output_timer.stop();app.processEvents()
state=w.runtime.snapshot();state.update(window_rect=(0,0,1280,720),windows=[Window(9,'Owned synthetic source','fixture.exe',1,(0,0,1280,720))],monitors=[SimpleNamespace(id='owned',name='Owned synthetic monitor',device='fixture-interface',rect=(-1366,0,1366,768))])
cases=[]
try:
    for physical in ((1920,1080),(1366,768)):
        width=min(1100,round(physical[0]/scale)-24);height=min(650,round((physical[1]-48)/scale)-38)
        for mode in (0,1):
            w.mode_tabs.setCurrentIndex(mode)
            for capture in ('window','monitor'):
                manager.update({'capture_mode':capture});w.monitor_signature=None;w.tick();w.resize(width,height);app.processEvents()
                assert w.width()<=width and w.height()<=height
                for page_index in (0,1,5):
                    w.workspace.navigate(page_index);app.processEvents();page=w.workspace.pages[page_index]
                    warning=w.workspace.home_warning if page_index==0 else w.workspace.foreground_warning if page_index==1 else None
                    if warning and (page_index==0 or capture=='window'):
                        page.ensureWidgetVisible(warning,0,2);app.processEvents()
                        top=warning.mapTo(page.viewport(),QPoint(0,0)).y()
                        assert top>=0 and top+warning.height()<=page.viewport().height(),(top,warning.height(),page.viewport().height())
                        assert all(label.wordWrap() for label in warning.findChildren(QLabel) if label.text())
                    elif warning:assert not warning.isVisible()
                    assert not page.horizontalScrollBar().isVisible() and page.widget().width()<=page.viewport().width()
                    assert w.workspace.rect().contains(w.status.mapTo(w.workspace,w.status.rect().bottomRight()))
                    filename=f'{physical[0]}-{physical[1]}-{mode}-{capture}-page{page_index}.png';w.grab().save(str(folder/filename))
                    cases.append(dict(physical=physical,mode=mode,capture=capture,page=page_index,screenshot=filename,footer_visible=True))
    w.tr.set_language('ar');w.rebuild();w.resize(round(1366/scale)-24,round(720/scale)-38);app.processEvents()
    assert w.layoutDirection()==Qt.LayoutDirection.RightToLeft
    for index in (0,1,5):w.workspace.navigate(index);app.processEvents();w.grab().save(str(folder/f'ar-page{index}.png'))
    (folder/'result.json').write_text(json.dumps(dict(passed=True,scale=scale,cases=cases),indent=2),encoding='utf-8')
    print(json.dumps(dict(passed=True,scale=scale,cases=len(cases))))
finally:dispose(w)
