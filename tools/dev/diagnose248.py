"""Bounded offline pytest child diagnostics. No network/native debug downloads.

JSONL: ordered test start/end, Qt messages, Python thread lifecycle, exit code.
The parent timeout is a guard, never a reported success. All files stay on F:.
"""
from pathlib import Path
import sys,os,json,time,threading,subprocess,faulthandler,traceback
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
QA=ROOT/'.tools/native-verification/2.4.8';QA.mkdir(parents=True,exist_ok=True)
HISTORICAL=['tests/test_streamer_246.py','tests/test_streamer.py','tests/test_native_pipeline.py',
 'tests/test_repair_244.py','tests/test_stability_245.py','tests/test_output_window.py',
 'tests/test_obs_ready.py','tests/test_obs_help.py','tests/test_google_public.py','tests/test_save_232.py']

def child(label,args):
    faulthandler.enable(all_threads=True)
    sink=(QA/(label+'-events.jsonl')).open('w',encoding='utf-8',buffering=1)
    lock=threading.RLock();started=time.perf_counter()
    def emit(event,**data):
        with lock:sink.write(json.dumps(dict(at=time.perf_counter()-started,event=event,thread=threading.current_thread().name,**data))+'\n')
    from PySide6.QtCore import qInstallMessageHandler
    def qt_message(kind,context,message):emit('qt',kind=int(kind),message=message)
    qInstallMessageHandler(qt_message)
    original_start=threading.Thread.start;original_join=threading.Thread.join;original_run=threading.Thread.run
    def start(self,*a,**kw):emit('thread_start',name=self.name,daemon=self.daemon);return original_start(self,*a,**kw)
    def run(self):
        emit('thread_enter',name=self.name)
        try:return original_run(self)
        finally:emit('thread_exit',name=self.name)
    def join(self,*a,**kw):
        result=original_join(self,*a,**kw);emit('thread_join',name=self.name,alive=self.is_alive());return result
    threading.Thread.start=start;threading.Thread.run=run;threading.Thread.join=join
    if os.environ.get('DRAGONLENS_QA_TRACE_GUI')=='1':
        import weakref,shiboken6
        from PySide6.QtCore import QObject,Qt
        from PySide6.QtWidgets import QApplication,QWidget,QLabel,QDialog
        from dragonlens.desktop_ui import MainWindow
        from dragonlens.overlay import OverlayWindow
        from dragonlens.output_window import OutputWindow
        from dragonlens.dialogs import HelpDialog
        from dragonlens.obs_ready import ObsReadyDialog
        registered=set()
        def track(obj):
            pointer=hex(shiboken6.getCppPointer(obj)[0])
            token=(pointer,id(obj))
            if token in registered:return
            registered.add(token);name=type(obj).__name__
            emit('qt_inventory',cpp=pointer,class_name=name,python_owned=shiboken6.ownedByPython(obj))
            obj.destroyed.connect(lambda *_args,name=name,pointer=pointer:emit('qt_destroyed',cpp=pointer,class_name=name),Qt.ConnectionType.DirectConnection)
            weakref.finalize(obj,lambda name=name,pointer=pointer:emit('qt_wrapper_finalized',cpp=pointer,class_name=name))
        for cls in (QWidget,QLabel,QDialog,MainWindow,OverlayWindow,OutputWindow,HelpDialog,ObsReadyDialog):
            original=cls.__init__
            def init(self,*args,_original=original,**kwargs):
                _original(self,*args,**kwargs)
                track(QApplication.instance());track(self)
                for obj in self.findChildren(QObject):track(obj)
            cls.__init__=init
    import pytest
    class Trace:
        forced_gc=False
        def pytest_runtest_setup(self,item):
            if not self.forced_gc and os.environ.get('DRAGONLENS_QA_FORCE_GC')=='1' and item.nodeid.startswith('tests/test_google_public.py'):
                self.forced_gc=True
                from PySide6.QtWidgets import QApplication
                from PySide6.QtCore import Qt
                import gc,weakref,shiboken6
                from PySide6.QtCore import QObject
                inventory={}
                objects=[] if os.environ.get('DRAGONLENS_QA_TRACE_GUI')=='1' or os.environ.get('DRAGONLENS_QA_GC_ONLY')=='1' else [QApplication.instance(),*QApplication.allWidgets()]
                for widget in list(objects):objects.extend(widget.findChildren(QObject))
                for widget in objects:
                    if not shiboken6.isValid(widget):continue
                    pointer=hex(shiboken6.getCppPointer(widget)[0])
                    if pointer in inventory:continue
                    name=type(widget).__name__;inventory[pointer]=name
                    emit('qt_inventory',cpp=pointer,class_name=name,python_owned=shiboken6.ownedByPython(widget))
                    widget.destroyed.connect(lambda *_args,name=name,pointer=pointer:emit('qt_destroyed',cpp=pointer,class_name=name),Qt.ConnectionType.DirectConnection)
                    weakref.finalize(widget,lambda name=name,pointer=pointer:emit('qt_wrapper_finalized',cpp=pointer,class_name=name))
                try:del widget
                except UnboundLocalError:pass
                del objects
                def collect():
                    emit('forced_worker_gc_enter');count=gc.collect();emit('forced_worker_gc_exit',collected=count)
                worker=threading.Thread(target=collect,name='diagnostic-forced-gc',daemon=True)
                worker.start();worker.join(3)
                assert not worker.is_alive(),'Diagnostic worker GC did not retire'
        def pytest_collection_finish(self,session):
            (QA/(label+'-nodeids.json')).write_text(json.dumps([i.nodeid for i in session.items],indent=2),encoding='utf-8')
            emit('collected',count=len(session.items))
        def pytest_runtest_logstart(self,nodeid,location):emit('test_start',nodeid=nodeid)
        def pytest_runtest_logreport(self,report):emit('test_report',nodeid=report.nodeid,phase=report.when,outcome=report.outcome)
        def pytest_runtest_logfinish(self,nodeid,location):emit('test_end',nodeid=nodeid)
    emit('environment',python=sys.version,executable=sys.executable,cwd=str(ROOT),
         relevant_env={k:os.environ.get(k) for k in ['QT_SCALE_FACTOR','QT_QPA_PLATFORM','PYTHONFAULTHANDLER','PYTHONPYCACHEPREFIX','TEMP','DRAGONLENS_DEV']})
    result=pytest.main(args or HISTORICAL+['-q'],plugins=[Trace()])
    emit('pytest_return',code=result,threads=[t.name for t in threading.enumerate()])
    return result

if __name__=='__main__':
    if sys.argv[1]=='--child':raise SystemExit(child(sys.argv[2],sys.argv[3:]))
    label=sys.argv[1];args=sys.argv[2:] or HISTORICAL+['-q']
    ledger_path=QA/'C-runs.json';ledger=json.loads(ledger_path.read_text(encoding='utf-8')) if ledger_path.exists() else []
    assert len(ledger)<12 or os.environ.get('DRAGONLENS_QA_VERIFICATION')=='owner-lifetime-correction','Initial diagnostic cap reached'
    command=[sys.executable,str(Path(__file__)), '--child',label,*args]
    with (QA/(label+'-stdout.txt')).open('w',encoding='utf-8') as stdout,(QA/(label+'-stderr.txt')).open('w',encoding='utf-8') as stderr:
        began=time.perf_counter();process=subprocess.Popen(command,cwd=ROOT,stdout=stdout,stderr=stderr)
        timeout=False
        try:code=process.wait(timeout=300)
        except subprocess.TimeoutExpired:timeout=True;process.terminate();code=process.wait(timeout=10)
    row=dict(label=label,command=command,exit_code=code,exit_hex=f'0x{code&0xffffffff:08X}',timeout=timeout,wall_sec=time.perf_counter()-began)
    ledger.append(row);ledger_path.write_text(json.dumps(ledger,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
    raise SystemExit(0)
