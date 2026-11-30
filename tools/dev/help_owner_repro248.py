"""Same failing help test body, object-ID lifecycle trace, no production edits."""
from pathlib import Path
import sys,inspect,json,gc,threading,time,weakref
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
import pytest,shiboken6
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QObject,QCoreApplication,QEvent,Qt
from dragonlens.settings import Settings
from dragonlens import obs_ready
import test_obs_help as tests
label=sys.argv[1];clean='--cleanup' in sys.argv;app=QApplication([]);app.setQuitOnLastWindowClosed(False)
sink=(ROOT/'.tools/native-verification/2.4.8'/(label+'-objects.jsonl')).open('w',encoding='utf-8',buffering=1)
def emit(**kw):sink.write(json.dumps(dict(thread=threading.current_thread().name,**kw))+'\n')
def track(owner):
    for obj in [owner,*owner.findChildren(QObject)]:
        pointer=hex(shiboken6.getCppPointer(obj)[0]);name=type(obj).__name__
        emit(phase='alive',cpp=pointer,class_name=name,python_owned=shiboken6.ownedByPython(obj))
        obj.destroyed.connect(lambda *_a,pointer=pointer,name=name:emit(phase='destroyed',cpp=pointer,class_name=name),Qt.ConnectionType.DirectConnection)
        weakref.finalize(obj,lambda pointer=pointer,name=name:emit(phase='wrapper_finalized',cpp=pointer,class_name=name))
    if clean:
        until=time.monotonic()+3
        while obs_ready._workers and time.monotonic()<until:app.processEvents()
        assert not obs_ready._workers
        owner.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
        assert not shiboken6.isValid(owner)
source=inspect.getsource(tests.test_obs_not_running_opens_help_automatically)
source=source[source.index('def test_'):].replace('owner.hide()','owner.hide(); track(owner)')
namespace=dict(tests.__dict__,track=track);exec(compile(source,'owned-help-test-body','exec'),namespace)
for index,language in enumerate(('hu','en')):
    with pytest.MonkeyPatch.context() as patch:
        namespace['test_obs_not_running_opens_help_automatically'](Settings(ROOT/'.runtime'/label/str(index)),app,patch,language)
emit(phase='before_worker_gc')
worker=threading.Thread(target=lambda:emit(phase='worker_gc',collected=gc.collect()),daemon=True)
worker.start();worker.join(3);assert not worker.is_alive()
app.processEvents();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
emit(phase='complete');print('Same help body completed;explicit owner cleanup='+str(clean))
