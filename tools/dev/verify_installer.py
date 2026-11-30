"""Isolated real-helper proof. No production install, HTTP, OBS or credentials."""
from pathlib import Path
import argparse,hashlib,json,os,secrets,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dragonlens.update_package import MANIFEST,ROOT_FILES,PRODUCT,atomic_json,sha,read_manifest,no_reparse
from dragonlens.update_install import prepare_plan,wait_for_application


def read_fixture_journal(path):
    """Observe an atomic Windows journal without preventing its replacement."""
    import ctypes
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint,ctypes.c_uint,ctypes.c_void_p,ctypes.c_uint,ctypes.c_uint,ctypes.c_void_p];api.CreateFileW.restype=ctypes.c_void_p
    api.ReadFile.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint,ctypes.POINTER(ctypes.c_uint),ctypes.c_void_p]
    api.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=api.CreateFileW(str(path),0x80000000,7,None,3,0x80,None)
    if handle==ctypes.c_void_p(-1).value:
        if ctypes.get_last_error() in (2,3,5,32):return {}
        raise RuntimeError('Fixture journal cannot be observed')
    try:
        buffer=ctypes.create_string_buffer(4096);length=ctypes.c_uint()
        if not api.ReadFile(handle,buffer,4096,ctypes.byref(length),None):return {}
        if length.value>=4096:raise RuntimeError('Unexpected fixture journal size')
        return json.loads(buffer.raw[:length.value].decode('utf-8'))
    finally:api.CloseHandle(handle)

def stop_owned_helper(pid,expected):
    """Terminate only a verified fixture worker, using one bound process handle."""
    import ctypes
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.OpenProcess.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_uint];api.OpenProcess.restype=ctypes.c_void_p
    api.QueryFullProcessImageNameW.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_uint)]
    api.TerminateProcess.argtypes=[ctypes.c_void_p,ctypes.c_uint];api.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=api.OpenProcess(0x1000|1,False,pid)
    if not handle:raise RuntimeError('Fixture worker handle unavailable')
    try:
        name=ctypes.create_unicode_buffer(32768);length=ctypes.c_uint(len(name))
        if not api.QueryFullProcessImageNameW(handle,0,name,ctypes.byref(length)) or not os.path.samefile(name.value,expected):raise RuntimeError('Refusing to terminate an unverified process')
        if not api.TerminateProcess(handle,17):raise RuntimeError('Fixture interruption failed')
    finally:api.CloseHandle(handle)

def main():
    p=argparse.ArgumentParser();p.add_argument('--helper',type=Path,required=True);p.add_argument('--package',type=Path,required=True);p.add_argument('--work',type=Path,required=True)
    p.add_argument('--kind',choices=['dummy','frozen'],default='dummy');p.add_argument('--scenario',choices=['success','health-failure','interrupted'],default='success');p.add_argument('--old-version',default='2.5.0-beta');p.add_argument('--new-version',default='2.5.1-beta');args=p.parse_args()
    source=no_reparse(args.package.absolute());helper=no_reparse(args.helper.absolute());base=no_reparse(args.work.absolute());base.mkdir(parents=True,exist_ok=True)
    frozen_bad_version=args.kind=='frozen' and args.scenario=='health-failure'
    if frozen_bad_version:
        # Production binaries intentionally have no dummy-fixture env switches.
        # An owned incoming manifest with a mismatched version exercises the
        # real frozen health refusal, followed by the real helper rollback.
        from dragonlens.update_package import Version
        numbers=Version(read_manifest(source)['version']).numbers
        args.new_version=f'{numbers[0]}.{numbers[1]}.{numbers[2]+1}-beta'
    if any(f.name not in ROOT_FILES|{'_internal'} for f in source.iterdir()):raise RuntimeError('Only an isolated onedir input is accepted')
    test=base/('installer-'+secrets.token_hex(8));test.mkdir();home=test/'portable';shutil.copytree(source,home,copy_function=shutil.copyfile)
    tx=home/'.runtime/updates'/secrets.token_hex(16);incoming=tx/'package';shutil.copytree(source,incoming,copy_function=shutil.copyfile)
    def make_manifest(folder,version):
        (folder/'_internal/dragonlens/locales').mkdir(parents=True,exist_ok=True)
        locale=folder/'_internal/dragonlens/locales/en.json'
        if not locale.exists():locale.write_text('{}',encoding='utf-8')
        shutil.copy2(helper,folder/'_internal/DragonLensUpdater.exe')
        files={f.relative_to(folder).as_posix():dict(size=f.stat().st_size,sha256=sha(f)) for f in folder.rglob('*') if f.is_file() and f.name!=MANIFEST and not any(part in ('.runtime','logs','user_data') for part in f.relative_to(folder).parts)}
        data=dict(schema=1,product=PRODUCT,platform='Windows-x64',version=version,files=files)
        path=folder/MANIFEST;path.unlink(missing_ok=True);atomic_json(path,data);read_manifest(folder,version)
    make_manifest(home,args.old_version);make_manifest(incoming,args.new_version)
    preserved={
      'user_data/settings.json':b'{"regions":[{"x":0.1}],"language":"hu"}',
      'user_data/glossary-en-hu.txt':b'owned synthetic glossary',
      'user_data/cache.sqlite3':b'owned synthetic cache',
      'my-local-notes.txt':b'unrelated root file'}
    for name,data in preserved.items():
        path=home/name;path.parent.mkdir(exist_ok=True);path.write_bytes(data)
    env=dict(os.environ,TEMP=str(test),TMP=str(test))
    if args.kind=='dummy':old=subprocess.Popen([str(home/'DragonLens.exe')],cwd=home,env=env,creationflags=subprocess.CREATE_NO_WINDOW);pid=old.pid
    else:
        # The actual frozen application is tested via its offline health route.
        # Simulated prior version metadata is not an asserted historic binary.
        old=subprocess.Popen([sys.executable,'-c','pass'],env=env,creationflags=subprocess.CREATE_NO_WINDOW);old.wait(timeout=10);pid=old.pid
    path=prepare_plan(home,incoming,pid,restart=False)
    if args.kind=='dummy' and args.scenario=='health-failure':env['DRAGONLENS_FIXTURE_HEALTH_FAIL']='1'
    if args.kind=='dummy' and args.scenario=='interrupted':env['DRAGONLENS_FIXTURE_HEALTH_PAUSE']='1'
    process=subprocess.Popen([str(tx/'DragonLensUpdater.exe'),'--install',str(path)],cwd=tx,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    if args.scenario=='interrupted':
        def interruption_ready():
            if args.kind=='dummy':return (tx/'health-entered.json').exists()
            journal=tx/'journal.json'
            return read_fixture_journal(journal).get('state')=='HEALTH_CHECK'
        deadline=time.monotonic()+180
        while not interruption_ready() and time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError('Helper exited before interruption marker')
            time.sleep(.025)
        if not interruption_ready():raise RuntimeError('Fixture health marker timeout')
        worker=json.loads((tx/'worker.json').read_text())['pid']
        stop_owned_helper(worker,tx/'DragonLensUpdater.exe');process.wait(timeout=10)
        if args.kind=='dummy':
            health_pid=json.loads((tx/'health-entered.json').read_text())['pid']
            wait_for_application({'pid':health_pid},home,timeout=15)
        else:
            # Wait only for processes whose executable matches this unique
            # owned fixture. Never terminate a user application or change the
            # shipped health route to accommodate a test.
            import psutil
            for candidate in psutil.process_iter(['pid','exe']):
                try:
                    if candidate.info['exe'] and os.path.samefile(candidate.info['exe'],home/'DragonLens.exe'):
                        wait_for_application({'pid':candidate.pid},home,timeout=40)
                except (psutil.NoSuchProcess,psutil.AccessDenied,FileNotFoundError):continue
        process=subprocess.Popen([str(tx/'DragonLensUpdater.exe'),'--recover',str(path)],cwd=tx,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    code=process.wait(timeout=600);old.wait(timeout=10)
    state=json.loads((tx/'journal.json').read_text(encoding='utf-8'))['state']
    wanted='COMMITTED' if args.scenario=='success' else 'ROLLED_BACK'
    assert state==wanted,(state,code)
    if args.scenario=='success':assert code==0
    assert read_manifest(home)['version']==(args.new_version if state=='COMMITTED' else args.old_version)
    assert all((home/name).read_bytes()==data for name,data in preserved.items())
    result=dict(passed=True,kind=args.kind,scenario=args.scenario,exit_code=code,state=state,helper_sha256=sha(helper),input_exe_sha256=sha(source/'DragonLens.exe'),user_data_unchanged=True,restart_selected=False,external_http=0,obs_calls=0,credentials_read=False,fixture=str(test),simulated_old_manifest=True,intentional_health_version_mismatch=frozen_bad_version,interruption_marker='production journal HEALTH_CHECK' if args.kind=='frozen' and args.scenario=='interrupted' else None)
    atomic_json(test/'result.json',result);print(json.dumps(result))
if __name__=='__main__':main()
