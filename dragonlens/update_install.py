"""Independent onedir transaction. No HTTP, provider, credential or OBS imports."""
from pathlib import Path
import ctypes,hashlib,json,logging,os,secrets,shutil,stat,subprocess,sys,time
from .update_package import (UpdateError,MANIFEST,ROOT_FILES,atomic_json,no_reparse,sha,read_manifest,Version,validate_metadata,regular_files)

def lock_name(root,kind):return 'Local\\DragonLens.'+kind+'.'+hashlib.sha256(str(Path(root).absolute()).casefold().encode()).hexdigest()

class Mutex:
    def __init__(self,root,kind):self.name=lock_name(root,kind);self.handle=None
    def __enter__(self):
        if os.name!='nt':raise UpdateError('unsupported_install')
        api=ctypes.WinDLL('kernel32',use_last_error=True)
        api.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p];api.CreateMutexW.restype=ctypes.c_void_p
        api.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint];api.ReleaseMutex.argtypes=[ctypes.c_void_p];api.CloseHandle.argtypes=[ctypes.c_void_p]
        self.api=api;self.handle=api.CreateMutexW(None,False,self.name)
        if not self.handle:raise UpdateError('install_lock')
        if api.WaitForSingleObject(self.handle,0) not in (0,0x80):
            api.CloseHandle(self.handle);self.handle=None;raise UpdateError('install_lock')
        return self
    def __exit__(self,*args):
        if self.handle:self.api.ReleaseMutex(self.handle);self.api.CloseHandle(self.handle);self.handle=None

def install_home(home):
    home=no_reparse(home)
    if home==home.parent or not home.is_dir() or any(home==Path(os.environ[k]).absolute() for k in ('SystemRoot','ProgramFiles') if os.environ.get(k)):raise UpdateError('unsafe_install')
    return home

def units(manifest):return sorted({p.split('/')[0] for p in manifest['files']}|{MANIFEST})

JOURNAL_RETRY_SECONDS=1.0
_journal_log=logging.getLogger(__name__)

def _replace_journal(source,target):
    """Retry only this journal's Windows rename, keeping the durable temp file.

    WinError5 can mean either a transient filter/sharing conflict or a permanent
    ACL denial. A read-only target is permanent; ambiguous denials get the same
    finite budget as sharing/lock errors, then fail explicitly. Other I/O errors
    are never retried. No state is acknowledged until os.replace succeeds.
    """
    deadline=time.monotonic()+JOURNAL_RETRY_SECONDS;delay=.01;attempt=0
    while True:
        attempt+=1
        try:
            os.replace(source,target)
            if attempt>1:_journal_log.info('Journal replacement recovered after %s attempts.',attempt)
            return
        except OSError as error:
            code=getattr(error,'winerror',None)
            # Windows filesystems may report an existing read-only destination
            # as either ACCESS_DENIED or ALREADY_EXISTS; neither is transient.
            if os.name=='nt' and code in (5,183):
                try:readonly=bool(target.stat().st_file_attributes&stat.FILE_ATTRIBUTE_READONLY)
                except OSError:readonly=False
                if readonly:
                    _journal_log.error('Journal replacement denied: read-only target; Windows code %s.',code)
                    raise UpdateError('journal_permission_denied') from None
            if os.name!='nt' or code not in (5,32,33):
                _journal_log.error('Journal replacement failed without retry; Windows code %s.',code)
                raise
            remaining=deadline-time.monotonic()
            if remaining<=0:
                _journal_log.error('Journal replacement retry exhausted; Windows code %s; attempts %s. Last valid journal retained.',code,attempt)
                raise UpdateError('journal_replace_exhausted') from None
            if attempt==1:_journal_log.warning('Journal replacement delayed by Windows code %s; retry budget %.2fs.',code,JOURNAL_RETRY_SECONDS)
            time.sleep(min(delay,remaining));delay=min(.1,delay*2)

def write_journal(tx,data):
    atomic_json(tx/'journal.json',data,replace=_replace_journal)

def unit_matches(path,unit,manifest,manifest_sha):
    if unit==MANIFEST:return path.is_file() and sha(path)==manifest_sha
    names={n:m for n,m in manifest['files'].items() if n.split('/')[0]==unit}
    if not names:return not path.exists()
    if unit=='_internal':
        if not path.is_dir():return False
        actual={unit+'/'+p.relative_to(path).as_posix() for p in regular_files(path)}
        if actual!=names.keys():return False
    for name,meta in names.items():
        file=path/Path(name).relative_to(unit) if unit=='_internal' else path
        if not file.is_file() or file.stat().st_size!=meta['size'] or sha(file)!=meta['sha256']:return False
    return True

def plan_paths(plan_path):
    plan_path=no_reparse(plan_path)
    if plan_path.name!='plan.json' or plan_path.stat().st_size>8*1024**2:raise UpdateError('invalid_plan')
    plan=json.loads(plan_path.read_text(encoding='utf-8'));home=install_home(plan['home']);tx=home/'.runtime/updates'/plan['id']
    if not __import__('re').fullmatch('[a-f0-9]{32}',plan['id']) or plan_path!=tx/'plan.json':raise UpdateError('invalid_plan')
    no_reparse(tx)
    validate_metadata(plan['old_manifest']);validate_metadata(plan['new_manifest'])
    for name in ('old_manifest_sha','new_manifest_sha','helper_sha'):
        if not isinstance(plan.get(name),str) or not __import__('re').fullmatch('[a-f0-9]{64}',plan[name]):raise UpdateError('invalid_plan')
    if type(plan.get('restart')) is not bool:raise UpdateError('invalid_plan')
    if plan['old_manifest']['version']!=plan['old_version'] or plan['new_manifest']['version']!=plan['new_version']:raise UpdateError('invalid_plan')
    if plan['schema']!=1 or type(plan['pid']) is not int or plan['pid']<0 or not __import__('re').fullmatch('[a-f0-9]{64}',plan['nonce']):raise UpdateError('invalid_plan')
    if Version(plan['new_version'])<=Version(plan['old_version']):raise UpdateError('downgrade')
    if set(plan['old_units'])!=set(units(plan['old_manifest'])) or set(plan['new_units'])!=set(units(plan['new_manifest'])):raise UpdateError('invalid_plan')
    return home,tx,plan

def prepare_plan(home,package,pid,restart=True):
    home=install_home(home);old=read_manifest(home);package=no_reparse(package)
    if package.name!='package' or package.parent.parent!=home/'.runtime/updates':raise UpdateError('unsafe_path')
    new=read_manifest(package)
    if Version(new['version'])<=Version(old['version']):raise UpdateError('downgrade')
    tx=package.parent
    if (tx/'plan.json').exists():raise UpdateError('invalid_plan')
    for name in set(units(new))-set(units(old)):
        if (home/name).exists():raise UpdateError('unowned_target')
    if shutil.disk_usage(home).free<64*1024**2:raise UpdateError('disk_space')
    probe=home/('.update-probe-'+secrets.token_hex(8))
    try:
        with probe.open('xb') as f:f.write(b'portable update permission probe');f.flush();os.fsync(f.fileno())
        moved=probe.with_suffix('.moved');os.replace(probe,moved);moved.unlink()
    except OSError:raise UpdateError('unwritable_target') from None
    finally:probe.unlink(missing_ok=True)
    plan=dict(schema=1,id=tx.name,home=str(home),pid=pid,nonce=secrets.token_hex(32),restart=bool(restart),
        old_version=old['version'],new_version=new['version'],old_manifest=old,new_manifest=new,
        old_manifest_sha=sha(home/MANIFEST),new_manifest_sha=sha(package/MANIFEST),old_units=units(old),new_units=units(new))
    # The helper runs from its own private transaction directory, independent
    # of the _internal DLL tree it will replace.
    helper=home/'_internal/DragonLensUpdater.exe';shutil.copy2(helper,tx/'DragonLensUpdater.exe')
    plan['helper_sha']=sha(helper)
    atomic_json(tx/'plan.json',plan);write_journal(tx,dict(state='PREPARED',operation=None))
    (tx/'RECOVERY.txt').write_text('If installation is interrupted, close DragonLens and run the copied DragonLensUpdater.exe with --recover and this directory plan.json. Keep backup/ and journal.json. Never delete your user_data. No administrator rights required.\n',encoding='utf-8')
    return tx/'plan.json'

def wait_for_application(plan,home,timeout=90):
    if plan['pid']==0:raise UpdateError('invalid_pid')
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.OpenProcess.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_uint];api.OpenProcess.restype=ctypes.c_void_p
    api.QueryFullProcessImageNameW.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_uint)]
    api.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint];api.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=api.OpenProcess(0x100000|0x1000,False,plan['pid'])
    if not handle:
        if ctypes.get_last_error()==87:return
        raise UpdateError('invalid_pid_open_'+str(ctypes.get_last_error()))
    try:
        # An exited process can still have an open Windows process object.
        # QueryFullProcessImageNameW may return ERROR_GEN_FAILURE (31) then;
        # the signalled process handle is the authoritative exit condition.
        if api.WaitForSingleObject(handle,0)==0:return
        name=ctypes.create_unicode_buffer(32768);length=ctypes.c_uint(len(name))
        if not api.QueryFullProcessImageNameW(handle,0,name,ctypes.byref(length)):
            reason=ctypes.get_last_error()
            if api.WaitForSingleObject(handle,0)==0:return
            raise UpdateError('invalid_pid_query_'+str(reason))
        if not os.path.samefile(name.value,home/'DragonLens.exe'):raise UpdateError('invalid_pid_identity')
        if api.WaitForSingleObject(handle,int(timeout*1000))!=0:raise UpdateError('application_busy')
    finally:api.CloseHandle(handle)

def health_check(home,tx,plan):
    receipt=tx/'health.json';receipt.unlink(missing_ok=True)
    env=dict(os.environ,TEMP=str(tx),TMP=str(tx))
    process=subprocess.Popen([str(home/'DragonLens.exe'),'--update-health',str(tx/'plan.json'),plan['nonce']],cwd=home,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:code=process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill();process.wait(timeout=5);return False
    if code!=0 or not receipt.is_file() or receipt.stat().st_size>4096:return False
    value=json.loads(receipt.read_text(encoding='utf-8'))
    return value==dict(nonce=plan['nonce'],version=plan['new_version'],manifest_sha256=plan['new_manifest_sha'],healthy=True)

def rollback(home,tx,plan):
    failed=tx/'failed';failed.mkdir(exist_ok=True)
    for name in reversed(sorted(set(plan['old_units'])|set(plan['new_units']))):
        old=name in plan['old_units'];backup=tx/'backup'/name;target=home/name
        if backup.exists():
            if not unit_matches(backup,name,plan['old_manifest'],plan['old_manifest_sha']):raise UpdateError('recovery_required')
            if target.exists():
                if not unit_matches(target,name,plan['new_manifest'],plan['new_manifest_sha']):raise UpdateError('recovery_required')
                os.replace(target,failed/name)
            os.replace(backup,target)
        elif old:
            if not unit_matches(target,name,plan['old_manifest'],plan['old_manifest_sha']):raise UpdateError('recovery_required')
        elif target.exists():
            if not unit_matches(target,name,plan['new_manifest'],plan['new_manifest_sha']):raise UpdateError('recovery_required')
            os.replace(target,failed/name)
    read_manifest(home,plan['old_version']);write_journal(tx,dict(state='ROLLED_BACK',operation=None))

def transact(plan_path,wait=wait_for_application,health=health_check,fault=lambda stage:None,recover=False):
    home,tx,plan=plan_paths(plan_path)
    if sha(tx/'DragonLensUpdater.exe')!=plan['helper_sha']:raise UpdateError('invalid_helper')
    with Mutex(home,'Update'):
        atomic_json(tx/'worker.json',dict(pid=os.getpid()))
        wait(plan,home)
        with Mutex(home,'App'):
            journal=json.loads((tx/'journal.json').read_text(encoding='utf-8'))
            if journal['state']=='COMMITTED':read_manifest(home,plan['new_version']);return True
            if journal['state']=='ROLLED_BACK':read_manifest(home,plan['old_version']);return False
            if recover or journal['state']!='PREPARED':rollback(home,tx,plan);return False
            read_manifest(home,plan['old_version']);read_manifest(tx/'package',plan['new_version'])
            (tx/'backup').mkdir()
            try:
                for name in plan['old_units']:
                    write_journal(tx,dict(state='INSTALLING',operation=['backup',name]));fault('before_backup:'+name)
                    os.replace(home/name,tx/'backup'/name);fault('after_backup:'+name)
                for name in plan['new_units']:
                    write_journal(tx,dict(state='INSTALLING',operation=['install',name]));fault('before_install:'+name)
                    os.replace(tx/'package'/name,home/name);fault('after_install:'+name)
                read_manifest(home,plan['new_version']);write_journal(tx,dict(state='HEALTH_CHECK',operation=None));fault('before_health')
                if not health(home,tx,plan):raise UpdateError('health_failed')
                fault('after_health');write_journal(tx,dict(state='COMMITTED',operation=None));return True
            except Exception as error:
                atomic_json(tx/'transaction-error.json',dict(reason=error.code if isinstance(error,UpdateError) else type(error).__name__))
                try:rollback(home,tx,plan)
                except Exception:
                    try:write_journal(tx,dict(state='RECOVERY_REQUIRED',operation=None))
                    except Exception:_journal_log.error('Recovery required; cannot replace journal. Keep plan, last valid journal and backup.')
                    raise UpdateError('recovery_required') from None
                raise UpdateError('rolled_back') from None

def main(argv=None):
    args=sys.argv[1:] if argv is None else argv
    if len(args)!=2 or args[0] not in ('--install','--recover'):return 2
    handler=None;old_level=_journal_log.level
    try:
        _,tx,_=plan_paths(Path(args[1]).absolute())
        handler=logging.FileHandler(no_reparse(tx/'installer.log'),encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        _journal_log.addHandler(handler);_journal_log.setLevel(logging.INFO)
        installed=transact(Path(args[1]).absolute(),recover=args[0]=='--recover')
        home,tx,plan=plan_paths(Path(args[1]).absolute())
        if installed and plan.get('restart'):
            # Only this validated fixed executable; never release-provided args.
            subprocess.Popen([str(home/'DragonLens.exe')],cwd=home,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return 0 if installed or args[0]=='--recover' else 1
    except (OSError,ValueError,KeyError,TypeError) as error:
        try:
            _,tx,_=plan_paths(Path(args[1]).absolute())
            atomic_json(tx/'installer-error.json',dict(reason=error.code if isinstance(error,UpdateError) else type(error).__name__))
        except (OSError,ValueError,KeyError,TypeError):pass
        return 1
    finally:
        if handler:_journal_log.removeHandler(handler);handler.close()
        _journal_log.setLevel(old_level)
