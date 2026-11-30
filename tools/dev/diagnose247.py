"""Bounded offline pytest child diagnostics. No network/native debug downloads.

JSONL: ordered test start/end, Qt messages, Python thread lifecycle, exit code.
The parent timeout is a guard, never a reported success. All files stay on F:.
"""
from pathlib import Path
import sys,os,json,time,threading,subprocess,faulthandler,traceback
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
QA=ROOT/'.tools/native-verification/2.4.7';QA.mkdir(parents=True,exist_ok=True)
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
    import pytest
    class Trace:
        forced_gc=False
        def pytest_runtest_setup(self,item):
            if not self.forced_gc and os.environ.get('DRAGONLENS_QA_FORCE_GC')=='1' and item.nodeid.startswith('tests/test_google_public.py'):
                self.forced_gc=True
                from PySide6.QtWidgets import QApplication
                from PySide6.QtCore import Qt
                import gc
                for widget in QApplication.topLevelWidgets():
                    name=type(widget).__name__
                    widget.destroyed.connect(lambda *_args,name=name:emit('qt_destroyed',class_name=name),Qt.ConnectionType.DirectConnection)
                try:del widget
                except UnboundLocalError:pass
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
    ledger_path=QA/'A-runs.json';ledger=json.loads(ledger_path.read_text(encoding='utf-8')) if ledger_path.exists() else []
    assert len(ledger)<12,'Initial12 process diagnostic cap reached; require a specific new hypothesis'
    command=[sys.executable,str(Path(__file__)), '--child',label,*args]
    with (QA/(label+'-stdout.txt')).open('w',encoding='utf-8') as stdout,(QA/(label+'-stderr.txt')).open('w',encoding='utf-8') as stderr:
        began=time.perf_counter();process=subprocess.Popen(command,cwd=ROOT,stdout=stdout,stderr=stderr)
        timeout=False
        try:code=process.wait(timeout=300)
        except subprocess.TimeoutExpired:timeout=True;process.terminate();code=process.wait(timeout=10)
    row=dict(label=label,command=command,exit_code=code,exit_hex=f'0x{code&0xffffffff:08X}',timeout=timeout,wall_sec=time.perf_counter()-began)
    ledger.append(row);ledger_path.write_text(json.dumps(ledger,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
    raise SystemExit(0)
