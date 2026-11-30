"""Real Windows journals and bounded deterministic rename failures; no network."""
from pathlib import Path
import ctypes,errno,json,os,stat,threading,time
import pytest
from dragonlens import update_install as install,update_package as package

def windows_error(code):
    error=PermissionError(errno.EACCES,'owned synthetic failure');error.winerror=code;return error

class Clock:
    def __init__(self):self.now=0.;self.waits=[]
    def monotonic(self):return self.now
    def sleep(self,seconds):self.waits.append(seconds);self.now+=seconds

def fake_clock(monkeypatch):
    clock=Clock();monkeypatch.setattr(install.time,'monotonic',clock.monotonic);monkeypatch.setattr(install.time,'sleep',clock.sleep);return clock

@pytest.mark.parametrize('code',[5,32,33])
def test_transient_journal_replace_retries_same_durable_file(tmp_path,monkeypatch,caplog,code):
    install.write_journal(tmp_path,dict(state='PREPARED'));old=(tmp_path/'journal.json').read_bytes();real=os.replace;clock=fake_clock(monkeypatch);calls=[]
    def replace(a,b):
        calls.append(a);assert json.loads(a.read_text())==dict(state='COMMITTED')
        if len(calls)<3:
            assert b.read_bytes()==old;raise windows_error(code)
        real(a,b)
    monkeypatch.setattr(install.os,'replace',replace)
    with caplog.at_level('INFO',logger=install.__name__):install.write_journal(tmp_path,dict(state='COMMITTED'))
    assert len(calls)==3 and len(set(calls))==1 and clock.waits==[.01,.02]
    assert json.loads((tmp_path/'journal.json').read_text())==dict(state='COMMITTED') and not list(tmp_path.glob('*.tmp'))
    assert 'recoveredafter3' in caplog.text.replace(' ','')

@pytest.mark.parametrize('code',[5,32,33])
def test_persistent_journal_conflict_exhausts_finite_budget_without_lost_state(tmp_path,monkeypatch,caplog,code):
    install.write_journal(tmp_path,dict(state='PREPARED'));old=(tmp_path/'journal.json').read_bytes();clock=fake_clock(monkeypatch);calls=[]
    monkeypatch.setattr(install,'JOURNAL_RETRY_SECONDS',.05)
    def fail(a,b):calls.append(a);raise windows_error(code)
    monkeypatch.setattr(install.os,'replace',fail)
    with pytest.raises(package.UpdateError,match='journal_replace_exhausted'):install.write_journal(tmp_path,dict(state='COMMITTED'))
    assert 1<len(calls)<=6 and clock.now<=.051 and (tmp_path/'journal.json').read_bytes()==old
    assert not list(tmp_path.glob('*.tmp')) and 'exhausted' in caplog.text

@pytest.mark.parametrize('code',[2,3,19,112,None])
def test_unrelated_and_permanent_non_windows_permission_errors_are_not_retried(tmp_path,monkeypatch,code):
    install.write_journal(tmp_path,dict(state='PREPARED'));old=(tmp_path/'journal.json').read_bytes();clock=fake_clock(monkeypatch);calls=[]
    error=windows_error(code)
    def fail(a,b):calls.append(a);raise error
    monkeypatch.setattr(install.os,'replace',fail)
    with pytest.raises(PermissionError) as caught:install.write_journal(tmp_path,dict(state='COMMITTED'))
    assert caught.value is error and len(calls)==1 and clock.waits==[]
    assert (tmp_path/'journal.json').read_bytes()==old and not list(tmp_path.glob('*.tmp'))

def test_real_readonly_journal_denial_is_permanent_and_temp_is_cleaned(tmp_path,monkeypatch):
    install.write_journal(tmp_path,dict(state='PREPARED'));target=tmp_path/'journal.json';old=target.read_bytes();clock=fake_clock(monkeypatch);target.chmod(stat.S_IREAD)
    try:
        with pytest.raises(package.UpdateError,match='journal_permission_denied'):install.write_journal(tmp_path,dict(state='COMMITTED'))
        assert clock.waits==[] and target.read_bytes()==old and not list(tmp_path.glob('*.tmp'))
    finally:target.chmod(stat.S_IREAD|stat.S_IWRITE)

def test_serialization_failure_keeps_old_journal_and_removes_temp(tmp_path):
    install.write_journal(tmp_path,dict(state='PREPARED'));old=(tmp_path/'journal.json').read_bytes()
    with pytest.raises(TypeError):install.write_journal(tmp_path,dict(state=object()))
    assert (tmp_path/'journal.json').read_bytes()==old and not list(tmp_path.glob('*.tmp'))

def test_exhausted_rollback_journal_reports_recovery_required_then_recovers(tmp_path,monkeypatch):
    from test_production_updates import transaction
    home,tx,plan,old,new,preserved=transaction(tmp_path);journal=(tx/'journal.json').read_bytes();real=os.replace;clock=fake_clock(monkeypatch);monkeypatch.setattr(install,'JOURNAL_RETRY_SECONDS',.03)
    def fail_journal(a,b):
        if Path(b).name=='journal.json':raise windows_error(32)
        return real(a,b)
    with monkeypatch.context() as patcher:
        patcher.setattr(install.os,'replace',fail_journal)
        with pytest.raises(package.UpdateError,match='recovery_required'):install.transact(plan,wait=lambda *a:None,health=lambda *a:True)
    assert (tx/'journal.json').read_bytes()==journal and not list(tx.glob('*.tmp'))
    assert all((home/name).read_bytes()==data for name,data in preserved.items())
    assert not install.transact(plan,wait=lambda *a:None,recover=True)
    assert json.loads((tx/'journal.json').read_text())['state']=='ROLLED_BACK'

@pytest.mark.parametrize('concurrent',[False,True])
def test_eighty_atomic_journal_replacements_with_original_shared_delete_observer(tmp_path,concurrent):
    install.write_journal(tmp_path,dict(state='INSTALLING',sequence=-1));done=threading.Event();ready=threading.Event();reads=[];errors=[]
    def reader():
        api=ctypes.WinDLL('kernel32',use_last_error=True);api.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint,ctypes.c_uint,ctypes.c_void_p,ctypes.c_uint,ctypes.c_uint,ctypes.c_void_p];api.CreateFileW.restype=ctypes.c_void_p;api.CloseHandle.argtypes=[ctypes.c_void_p];api.ReadFile.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint,ctypes.POINTER(ctypes.c_uint),ctypes.c_void_p]
        try:
            while not done.is_set():
                h=api.CreateFileW(str(tmp_path/'journal.json'),0x80000000,7,None,3,0x80,None)
                if h!=ctypes.c_void_p(-1).value:
                    try:
                        buffer=ctypes.create_string_buffer(4096);length=ctypes.c_uint()
                        if api.ReadFile(h,buffer,4096,ctypes.byref(length),None):
                            value=json.loads(buffer.raw[:length.value]);assert value['state']=='INSTALLING' and -1<=value['sequence']<80;reads.append(value['sequence']);ready.set()
                    finally:api.CloseHandle(h)
                time.sleep(.001)
        except Exception as error:errors.append(type(error).__name__);ready.set()
    worker=threading.Thread(target=reader)
    if concurrent:worker.start();assert ready.wait(3)
    try:
        for i in range(80):install.write_journal(tmp_path,dict(state='INSTALLING',sequence=i));time.sleep(.002)
    finally:
        done.set()
        if concurrent:worker.join(timeout=5);assert not worker.is_alive()
    assert not errors and (not concurrent or len(reads)>0)
    assert json.loads((tmp_path/'journal.json').read_text())==dict(state='INSTALLING',sequence=79)
    assert not list(tmp_path.glob('*.tmp'))
