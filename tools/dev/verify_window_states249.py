"""Owned fixture: maximize/restore/resize without route or source mutation."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint
from dragonlens.settings import Settings
from test_compact_ui import make_window
from test_streamer_246 import dispose
QA=ROOT/'.tools/native-verification/2.4.9';app=QApplication([])
w=make_window(Settings(QA/'window-states-isolated'));w.show();w.timer.stop();w.output_timer.stop();app.processEvents()
route=w.routing_generation;runtime=w.runtime;cases=[]
try:
    for state in ('maximized','normal','small','normal'):
        if state=='maximized':w.showMaximized()
        else:
            w.showNormal()
            if state=='small':w.resize(640,400)
            else:w.resize(1100,650)
        app.processEvents()
        if state!='maximized':w.fit_compact();app.processEvents()
        assert w.screen().availableGeometry().contains(w.geometry())
        assert w.workspace.rect().contains(w.status.mapTo(w.workspace,w.status.rect().bottomRight()))
        assert w.start.isVisible() and w.save_button.isVisible()
        assert w.runtime is runtime and w.routing_generation==route
        cases.append(dict(state=state,client=list(w.geometry().getRect()),available=list(w.screen().availableGeometry().getRect()),footer_visible=True))
    (QA/'window-state-results.json').write_text(json.dumps(dict(passed=True,cases=cases),indent=2),encoding='utf-8');print('Maximize/restore/resize passed, route unchanged')
finally:dispose(w)
