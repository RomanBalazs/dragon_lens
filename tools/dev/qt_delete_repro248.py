"""Owned synchronized Qt parent/child wrapper-GC probe; no OCR/HTTP/OBS."""
from pathlib import Path
import sys,threading,gc,json
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QVBoxLayout,QMenu,QPushButton,QTextBrowser,QDialog
from PySide6.QtCore import QCoreApplication,QEvent
from dragonlens.dialogs import HelpDialog
from dragonlens.i18n import I18n
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
label=sys.argv[1];clean='--cleanup' in sys.argv
sink=(ROOT/'.tools/native-verification/2.4.8'/(label+'-cycles.jsonl')).open('w',encoding='utf-8',buffering=1)
def emit(**kw):sink.write(json.dumps(dict(thread=threading.current_thread().name,**kw))+'\n')
def make(kind):
    if kind=='help':root=HelpDialog(I18n('hu'));child=root.browser
    else:
        root=QWidget()
        if kind=='label':child=QLabel('owned',root)
        elif kind=='menu':child=QMenu(root);child.addAction('owned')
        elif kind=='browser':child=QTextBrowser(root);child.setHtml('<table><tr><td>owned</td></tr></table>')
        else:child=QPushButton('owned',root);layout=QVBoxLayout(root);layout.addWidget(child)
    root.peer=child;child.peer=root
    if clean:
        root.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
for kind in ('label','layout','menu','browser','help'):
    for cycle in range(50):
        emit(kind=kind,cycle=cycle,phase='create');make(kind)
        worker=threading.Thread(target=lambda:emit(phase='gc',collected=gc.collect()),daemon=True)
        worker.start();worker.join(3);assert not worker.is_alive()
        app.processEvents();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        emit(kind=kind,cycle=cycle,phase='retired')
print('250 owned Qt parent-child/worker-GC cycles completed,cleanup='+str(clean))
