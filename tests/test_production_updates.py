"""Offline adversarial release fixtures and real Windows filesystem transactions."""
from pathlib import Path
import copy,json,os,secrets,stat,struct,threading,zipfile
import pytest
from dragonlens import release_config as cfg,update_package as pkg,update_install as install
from dragonlens.release_service import ReleaseService,choose_release,asset_contract,PublicHTTP,valid_url,retry_delay
from dragonlens.update_package import Version,UpdateError

def pe(machine=0x8664):
    data=bytearray(128);data[:2]=b'MZ';struct.pack_into('<I',data,60,64);data[64:68]=b'PE\0\0';struct.pack_into('<H',data,68,machine);return bytes(data)

def package(root,version='2.5.1-beta',marker=b'new'):
    files={'DragonLens.exe':pe()+marker,'_internal/DragonLensUpdater.exe':pe()+b'helper',
        '_internal/python312.dll':b'owned dummy runtime '+marker,'_internal/dragonlens/locales/en.json':b'{}','README.md':b'owned test documentation '+marker}
    for name,data in files.items():
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    manifest=dict(schema=1,product=pkg.PRODUCT,platform='Windows-x64',version=version,
        files={n:dict(size=len(v),sha256=pkg.sha(root/n)) for n,v in files.items()})
    pkg.atomic_json(root/pkg.MANIFEST,manifest);return manifest

def archive(root,path):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for p in root.rglob('*'):
            if p.is_file():z.write(p,'DragonLens-Desktop/'+p.relative_to(root).as_posix())
    return path

@pytest.mark.parametrize('runtime,accepted',[('python312.dll',True),('python313.dll',True),('python314.dll',False)])
def test_manifest_runtime_tracks_supported_distribution_without_mislabeling(tmp_path,runtime,accepted):
    manifest=package(tmp_path)
    old='_internal/python312.dll';new='_internal/'+runtime
    metadata=manifest['files'].pop(old)
    if old!=new:(tmp_path/old).rename(tmp_path/new)
    manifest['files'][new]=metadata
    pkg.atomic_json(tmp_path/pkg.MANIFEST,manifest)
    if accepted:
        assert pkg.read_manifest(tmp_path)['files'][new]==metadata
    else:
        with pytest.raises(UpdateError,match='invalid_manifest'):pkg.read_manifest(tmp_path)

@pytest.mark.parametrize('ambiguous',[False,True])
def test_manifest_rejects_missing_or_multiple_python_runtime_identities(tmp_path,ambiguous):
    manifest=package(tmp_path)
    if ambiguous:manifest['files']['_internal/python313.dll']=dict(manifest['files']['_internal/python312.dll'])
    else:del manifest['files']['_internal/python312.dll']
    with pytest.raises(UpdateError,match='invalid_manifest'):pkg.validate_metadata(manifest)

def release(version='2.5.1-beta',size=500):
    tag='v'+version;filename='DragonLens-'+version+'-Windows-x64.zip'
    return dict(id=7,tag_name=tag,draft=False,prerelease=bool(Version(version).pre),url=cfg.RELEASES_API+'/7',html_url=cfg.RELEASES_URL+'/tag/'+tag,
        body='<script>owned fixture</script>',assets=[dict(name=n,size=size if n==filename else 90,state='uploaded',browser_download_url=cfg.REPOSITORY_URL+'/releases/download/'+tag+'/'+n) for n in (filename,'SHA256SUMS.txt')])

@pytest.mark.parametrize('a,b',[('2.5.0-beta','2.5.0-beta.1'),('2.5.0-beta.2','2.5.0-beta.10'),('2.5.0-beta.10','2.5.0'),('2.9.0','2.10.0'),('2.5.0-alpha','2.5.0-beta')])
def test_strict_semver_ordering(a,b):assert Version(a)<Version(b)

@pytest.mark.parametrize('tag',['2.05.0','2.5','v2.5.0-beta.01','2.5.0-','2.5.0-a..b','2.5.0/evil','2.5.0+'])
def test_invalid_tags(tag):
    with pytest.raises(UpdateError):Version(tag)

def test_beta_stable_channels_and_no_reinstall_or_downgrade():
    values=[release('2.5.0'),release('2.6.0-beta.2'),release('2.7.0-alpha'),release('2.4.9')]
    assert choose_release(values,'2.5.0-beta','stable')['version']=='2.5.0'
    assert choose_release(values,'2.5.0-beta','beta')['version']=='2.6.0-beta.2'
    assert choose_release([release('2.5.0-beta'),release('2.4.9')],'2.5.0-beta','beta') is None
    assert choose_release([dict(release(),draft=True)],'2.5.0-beta','beta') is None

@pytest.mark.parametrize('change',['duplicate','missing','wrong_repo','wrong_tag_url','wrong_arch_name','oversize','false_prerelease'])
def test_release_contract_rejects_ambiguous_or_malicious_metadata(change):
    r=release()
    if change=='duplicate':r['assets'].append(r['assets'][0])
    if change=='missing':r['assets'].pop()
    if change=='wrong_repo':r['assets'][0]['browser_download_url']='https://github.com/other/other/releases/download/v2.5.1-beta/asset.zip'
    if change=='wrong_tag_url':r['html_url']=cfg.RELEASES_URL+'/tag/v2.0.0'
    if change=='wrong_arch_name':r['assets'][0]['name']=r['assets'][0]['name'].replace('x64','x86')
    if change=='oversize':r['assets'][0]['size']=pkg.MAX_ZIP+1
    if change=='false_prerelease':r['prerelease']=False
    with pytest.raises(UpdateError):asset_contract(r)

@pytest.mark.parametrize('url',['http://github.com/x','https://github.com.evil.invalid/a','https://user:pass@github.com/x','file:///x','https://127.0.0.1/x','https://github.com:8443/x','https://example.invalid/secret'])
def test_unexpected_hosts_and_credentials_never_accepted(url):
    with pytest.raises(UpdateError):valid_url(url)

class HTTP:
    def __init__(self,results):self.results=list(results);self.calls=[]
    def fetch(self,url,limit,**kw):
        self.calls.append((url,kw.get('headers')));item=self.results.pop(0)
        if isinstance(item,Exception):raise item
        return item
    def close(self):pass

@pytest.mark.parametrize('response,status',[( (200,{},b'[]'),'no_update'),((404,{},b''),'no_update'),((200,{},b'{bad'),'invalid_json'),((200,{},b'{}'),'invalid_release'),((500,{},b''),'http_500'),((403,{},b''),'http_403'),((429,{'Retry-After':'120'},b''),'http_429'),(UpdateError('timeout'),'timeout'),(UpdateError('network'),'network')])
def test_check_errors_are_bounded_and_attempt_persists(tmp_path,response,status):
    now=[200000.];http=HTTP([response]);s=ReleaseService(tmp_path,lambda:http,lambda:now[0])
    assert s.check()['status']==status and len(http.calls)==1
    another=ReleaseService(tmp_path,lambda:pytest.fail('Restart must not repeat the request'),lambda:now[0]+1)
    assert another.check()['status'] in ('not_due','rate_limited')

def test_active_session_debounce_single_flight_etag_and_lookup_bound(tmp_path):
    now=[200000.];data=json.dumps([release()]).encode();http=HTTP([(200,{'ETag':'"owned"'},data),(304,{},b'')]);s=ReleaseService(tmp_path,lambda:http,lambda:now[0])
    assert s.check(manual=True,busy=True)['status']=='session_busy' and not http.calls
    assert s.check(manual=True)['status']=='available'
    assert s.check(manual=True)['status']=='debounced';now[0]+=31
    assert s.check(manual=True)['status']=='available' and http.calls[-1][1]=={'If-None-Match':'"owned"'}
    s.lock.acquire()
    try:assert s.check(manual=True)['status']=='check_busy'
    finally:s.lock.release()
    now[0]+=31;http.results=[(200,{},json.dumps([dict(release(),draft=True)]*50).encode())]*2
    assert s.check(manual=True)['status']=='incomplete_lookup' and len(http.calls)==4

def test_redirect_validation_happens_before_second_request(monkeypatch):
    class R:
        status_code=302;headers={'Location':'https://evil.invalid/payload'}
        def close(self):pass
    http=PublicHTTP();calls=[];monkeypatch.setattr(http.session,'get',lambda *a,**kw:calls.append((a,kw)) or R())
    with pytest.raises(UpdateError,match='unsafe_url'):http.fetch(cfg.RELEASES_API,100)
    assert len(calls)==1 and calls[0][1]['allow_redirects'] is False and http.session.trust_env is False
    assert not http.session.auth and 'Authorization' not in http.session.headers
    assert http.session.headers['Accept-Encoding']=='identity'

def test_checksum_exact_name_and_no_duplicate_entries(tmp_path):
    path=tmp_path/'payload.zip';path.write_bytes(b'owned');good=pkg.sha(path)+'  payload.zip\n'
    assert pkg.verify_checksum(path,good,'payload.zip')==pkg.sha(path)
    for text in (good+good,good+good.replace('payload.zip','PAYLOAD.ZIP'),'0'*64+'  payload.zip\n',pkg.sha(path)+'  other.zip\n','malformed'):
        with pytest.raises(UpdateError):pkg.verify_checksum(path,text,'payload.zip')

@pytest.mark.parametrize('name',['../evil','/absolute','C:/evil','\\\\server\\evil','DragonLens-Desktop/../evil','DragonLens-Desktop/_internal/name:ads','DragonLens-Desktop/_internal/NUL.txt','DragonLens-Desktop/_internal/a.','DragonLens-Desktop/user_data/settings.json'])
def test_archive_paths_fail_before_extraction(tmp_path,name):
    path=tmp_path/'bad.zip'
    with zipfile.ZipFile(path,'w') as z:z.writestr(name,'owned')
    with pytest.raises(UpdateError):pkg.extract_verified(path,tmp_path/'out','2.5.1-beta')
    assert not (tmp_path/'out').exists()

@pytest.mark.parametrize('kind',['symlink','case_collision','duplicate','bomb','truncated','wrong_arch','cancel','disk'])
def test_archive_and_environment_fail_closed(tmp_path,monkeypatch,kind):
    source=tmp_path/'source';package(source);path=archive(source,tmp_path/'valid.zip')
    if kind=='symlink':
        with zipfile.ZipFile(path,'a') as z:
            info=zipfile.ZipInfo('DragonLens-Desktop/_internal/link');info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(info,'../../outside')
    if kind in ('case_collision','duplicate'):
        if kind=='duplicate':
            with pytest.warns(UserWarning),zipfile.ZipFile(path,'a') as z:z.writestr('DragonLens-Desktop/DragonLens.exe',pe())
        else:
            with zipfile.ZipFile(path,'a') as z:z.writestr('DragonLens-Desktop/DRAGONLENS.EXE',pe())
    if kind=='bomb':
        with zipfile.ZipFile(path,'a',zipfile.ZIP_DEFLATED) as z:z.writestr('DragonLens-Desktop/_internal/bomb',b'0'*(2*1024**2))
    if kind=='truncated':path.write_bytes(path.read_bytes()[:-40])
    if kind=='wrong_arch':
        (source/'DragonLens.exe').write_bytes(pe(0x14c));manifest=json.loads((source/pkg.MANIFEST).read_text());manifest['files']['DragonLens.exe']=dict(size=128,sha256=pkg.sha(source/'DragonLens.exe'));(source/pkg.MANIFEST).write_text(json.dumps(manifest));archive(source,path)
    if kind=='disk':monkeypatch.setattr(pkg.shutil,'disk_usage',lambda p:__import__('types').SimpleNamespace(free=0))
    with pytest.raises(UpdateError):pkg.extract_verified(path,tmp_path/'out','2.5.1-beta',lambda:kind=='cancel')

def transaction(tmp_path):
    home=tmp_path/'portable';old=package(home,'2.5.0-beta',b'old');tx=home/'.runtime/updates'/secrets.token_hex(16);new=package(tx/'package')
    for name,content in [('user_data/settings.json',b'{"roi":"keep"}'),('user_data/glossary.txt',b'owned glossary'),('user_data/cache.sqlite3',b'owned cache'),('my-notes.txt',b'unrelated')]:
        p=home/name;p.parent.mkdir(exist_ok=True);p.write_bytes(content)
    preserved={p.relative_to(home).as_posix():p.read_bytes() for p in (home/'user_data').iterdir()};preserved['my-notes.txt']=b'unrelated'
    plan=install.prepare_plan(home,tx/'package',os.getpid(),restart=False)
    return home,tx,plan,old,new,preserved

def test_actual_windows_transaction_success_and_backup_preserves_user_data(tmp_path):
    home,tx,plan,old,new,preserved=transaction(tmp_path)
    assert install.transact(plan,wait=lambda *a:None,health=lambda *a:True)
    assert pkg.read_manifest(home)['version']==new['version'] and pkg.read_manifest(tx/'backup')['version']==old['version']
    assert all((home/n).read_bytes()==v for n,v in preserved.items())
    assert install.transact(plan,wait=lambda *a:None,health=lambda *a:pytest.fail('No reinstall'))

@pytest.mark.parametrize('phase',[a+':'+n for a in ('before_backup','after_backup','before_install','after_install') for n in ('DragonLens.exe','README.md','_internal','application-manifest.json')]+['before_health','after_health'])
@pytest.mark.parametrize('crash',[False,True])
def test_interruption_and_failure_roll_back_consistent_onedir(tmp_path,phase,crash):
    home,tx,plan,old,new,preserved=transaction(tmp_path)
    class Crash(BaseException):pass
    def fault(stage):
        if stage==phase:raise Crash() if crash else OSError('owned injected failure')
    with pytest.raises(Crash if crash else UpdateError):install.transact(plan,wait=lambda *a:None,health=lambda *a:True,fault=fault)
    if crash:assert not install.transact(plan,wait=lambda *a:None,recover=True)
    assert pkg.read_manifest(home)['version']==old['version']
    assert all((home/n).read_bytes()==v for n,v in preserved.items())

def test_failed_health_locked_target_concurrent_update_and_modified_package(tmp_path,monkeypatch):
    home,tx,plan,old,new,preserved=transaction(tmp_path)
    with install.Mutex(home,'Update'):
        ready=threading.Event();result=[]
        def attempt():
            try:install.transact(plan,wait=lambda *a:None)
            except UpdateError as e:result.append(e.code)
            ready.set()
        thread=threading.Thread(target=attempt);thread.start();assert ready.wait(3);thread.join()
        assert result==['install_lock']
    with pytest.raises(UpdateError,match='rolled_back'):install.transact(plan,wait=lambda *a:None,health=lambda *a:False)
    assert pkg.read_manifest(home)['version']==old['version']

def test_unwritable_probe_and_unknown_internal_files_block_before_changes(tmp_path,monkeypatch):
    home=tmp_path/'portable';package(home,'2.5.0-beta',b'old');tx=home/'.runtime/updates'/secrets.token_hex(16);package(tx/'package')
    extra=home/'_internal/my-file.txt';extra.write_text('user-created')
    with pytest.raises(UpdateError,match='unowned_internal_files'):install.prepare_plan(home,tx/'package',123)
    extra.unlink();original=install.os.replace
    monkeypatch.setattr(install.os,'replace',lambda a,b:(_ for _ in ()).throw(PermissionError()) if '.update-probe-' in str(a) else original(a,b))
    with pytest.raises(UpdateError,match='unwritable_target'):install.prepare_plan(home,tx/'package',123)
    assert pkg.read_manifest(home)['version']=='2.5.0-beta'

def test_real_windows_exclusive_lock_blocks_before_changes(tmp_path):
    import ctypes
    home,tx,plan,old,new,preserved=transaction(tmp_path)
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint,ctypes.c_uint,ctypes.c_void_p,ctypes.c_uint,ctypes.c_uint,ctypes.c_void_p];api.CreateFileW.restype=ctypes.c_void_p
    api.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=api.CreateFileW(str(home/'_internal/python312.dll'),0x80000000,0,None,3,0,None)
    assert handle not in (None,ctypes.c_void_p(-1).value)
    try:
        with pytest.raises(UpdateError,match='package_locked'):install.transact(plan,wait=lambda *a:None,health=lambda *a:True)
    finally:api.CloseHandle(handle)
    assert pkg.read_manifest(home)['version']==old['version']
    assert all((home/n).read_bytes()==v for n,v in preserved.items())
    assert json.loads((tx/'journal.json').read_text())['state']=='PREPARED' and not (tx/'backup').exists()

def test_forged_plan_paths_and_manifest_never_change_unrelated_files(tmp_path):
    home,tx,path,old,new,preserved=transaction(tmp_path)
    value=json.loads(path.read_text());value['old_manifest']['files']['../private.txt']=value['old_manifest']['files'].pop('README.md');path.write_text(json.dumps(value))
    with pytest.raises(UpdateError):install.transact(path,wait=lambda *a:None)
    assert all((home/n).read_bytes()==v for n,v in preserved.items())

@pytest.mark.parametrize('failure',['none','cancel','checksum','size'])
def test_real_service_download_contract_uses_only_two_mocked_official_assets(tmp_path,failure):
    source=tmp_path/'source';package(source);path=archive(source,tmp_path/'payload.zip');data=path.read_bytes()
    r=asset_contract(release(size=len(data)));text=pkg.sha(path)+'  '+r['zip']['name']+'\n'
    class AssetHTTP:
        def __init__(self):self.calls=[]
        def fetch(self,url,limit,**kw):
            self.calls.append(url)
            if url.endswith('SHA256SUMS.txt'):return 200,{},(text if failure!='checksum' else '0'*64+'  '+r['zip']['name']+'\n').encode()
            chunk=data[:-1] if failure=='size' else data;kw['output'].write(chunk);kw['progress'](len(chunk))
            if failure=='cancel':service.cancel.set()
            return 200,{},b''
        def close(self):pass
    http=AssetHTTP();home=tmp_path/'portable';home.mkdir();service=ReleaseService(home,lambda:http)
    if failure=='none':assert pkg.read_manifest(service.download(r))['version']=='2.5.1-beta'
    else:
        with pytest.raises(UpdateError):service.download(r)
    assert http.calls==[r['checksum']['url'],r['zip']['url']]
    assert not (home/'DragonLens.exe').exists()

def test_retry_after_date_and_reset_are_honored():
    assert retry_delay({'Retry-After':'Thu, 01 Jan 1970 00:05:00 GMT'},100)==200
    assert retry_delay({'Retry-After':'90','X-RateLimit-Reset':'500'},100)==400
    assert retry_delay({'Retry-After':'99999999999'},100)==86400

def test_already_exited_windows_process_with_retained_handle_is_not_identity_failure(tmp_path):
    import subprocess,sys
    child=subprocess.Popen([sys.executable,'-c','pass'],creationflags=subprocess.CREATE_NO_WINDOW)
    assert child.wait(timeout=10)==0
    # Keep Popen's process handle open: OpenProcess may succeed for a dead PID,
    # while QueryFullProcessImageNameW returns Windows error31.
    install.wait_for_application({'pid':child.pid},tmp_path,timeout=1)

def test_relaunch_is_only_the_verified_fixed_executable(tmp_path,monkeypatch):
    home,tx,plan,old,new,preserved=transaction(tmp_path);p=json.loads(plan.read_text());p['restart']=True;plan.write_text(json.dumps(p));calls=[]
    monkeypatch.setattr(install,'transact',lambda *a,**kw:True)
    monkeypatch.setattr(install.subprocess,'Popen',lambda argv,**kw:calls.append((argv,kw)))
    assert install.main(['--install',str(plan)])==0
    assert calls[0][0]==[str(home/'DragonLens.exe')] and calls[0][1]['cwd']==home
