"""Verify source/binary correspondence, refresh handoff/docs and seal both ZIPs."""
from pathlib import Path
import hashlib,json,shutil,subprocess,sys,types,zipfile
root=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(root))
from PyInstaller.archive.readers import CArchiveReader
from dragonlens.version import VERSION

def sha(path):
    with path.open('rb') as handle: return hashlib.file_digest(handle,'sha256').hexdigest()
def canonical(value):
    if isinstance(value,types.CodeType):
        return {'code':value.co_code.hex(),'names':value.co_names,'vars':value.co_varnames,
            'free':value.co_freevars,'cells':value.co_cellvars,'flags':value.co_flags,
            'args':(value.co_argcount,value.co_posonlyargcount,value.co_kwonlyargcount),
            'consts':[canonical(v) for v in value.co_consts]}
    if isinstance(value,tuple): return [canonical(v) for v in value]
    if isinstance(value,frozenset): return sorted([canonical(v) for v in value],key=repr)
    if isinstance(value,bytes): return {'bytes':value.hex()}
    if value is Ellipsis: return {'ellipsis':True}
    return value

modules=['main','paths','settings','monitors','dxgi','capture_guard','monitor_runtime','desktop_ui',
         'dialogs','region_editor','overlay','feedback','providers','provider_http','translate',
         'translation_errors','translation_router','google_public','mode','version','window_capture','ocr','region_analysis','http_sessions',
         'windows','stabilizer','glossary','credentials','languages','i18n','theme','support','source_state','ui_controls','streamer','streamer_output']
result={'version':VERSION,'user_exe_sha256':sha(root/'DragonLens.exe'),'source_modules_match':{},'frozen_modes':{}}
# Locales are external data in this onedir package, not PYZ code. Refresh final
# wording alongside release docs in every delivered copy before sealing archives.
for package in (root,root/'dist/portable-user/DragonLens',root/'dist/portable-dev/DragonLens',
                root/'release/DragonLens-Desktop',root/'release/dev/DragonLens-Desktop'):
    target=package/'_internal/dragonlens/locales'
    assert target.is_dir(),str(target)
    for locale in (root/'dragonlens/locales').glob('*.json'): shutil.copy2(locale,target/locale.name)
for dev in (False,True):
    package=root/('release/dev/DragonLens-Desktop' if dev else 'release/DragonLens-Desktop')
    exe=package/'DragonLens.exe'; name='dev' if dev else 'user'
    pyz=CArchiveReader(str(exe)).open_embedded_archive('PYZ.pyz')
    scope={}; exec(pyz.extract('dragonlens.build_info'),scope)
    assert scope['DEV_BUILD']==dev
    assert ('dragonlens.updates' in pyz.toc)==dev
    assert not any(n=='deep_translator' or n.startswith('deep_translator.') for n in pyz.toc)
    for locale in (root/'dragonlens/locales').glob('*.json'):
        assert locale.read_bytes()==(package/'_internal/dragonlens/locales'/locale.name).read_bytes()
    checked=modules+(['updates'] if dev else [])
    for module in checked:
        expected=compile((root/f'dragonlens/{module}.py').read_bytes(),module+'.py','exec',dont_inherit=True)
        actual=pyz.extract('dragonlens.'+module)
        assert canonical(expected)==canonical(actual),'Stale frozen module: '+name+'/'+module
    result['source_modules_match'][name]=checked
    startup=json.loads((root/('.tools/native-verification/'+VERSION+('/frozen-dev-startup.json' if dev else '/frozen-startup.json'))).read_text(encoding='utf-8'))
    assert startup['passed'] and startup['sha256']==sha(exe)
    result['frozen_modes'][name]={'dev_build':dev,'updater_present':dev,'sha256':sha(exe),'native_startup':'PASS',
        'support_issues_url_configured':bool(scope.get('SUPPORT_ISSUES_URL','')),
        'support_qr_present':(package/'_internal/dragonlens/assets/support/revolut_qr.png').is_file()}
    if VERSION.startswith('2.3.'):
        stream=json.loads((root/('.tools/native-verification/'+VERSION+'/streamer-'+('frozen-dev-startup.json' if dev else 'frozen-startup.json'))).read_text(encoding='utf-8'))
        assert stream['passed'] and stream['sha256']==sha(exe) and stream['ui_mode']=='streamer'
        result['frozen_modes'][name]['streamer_startup']='PASS'
    assert not any(set(path.relative_to(package).parts)&{'user_data','logs','.runtime','.tools','.venv'} for path in package.rglob('*'))
assert sha(root/'DragonLens.exe')==sha(root/'release/DragonLens-Desktop/DragonLens.exe')==sha(root/'dist/portable-user/DragonLens/DragonLens.exe')
for file in ('.tools/native-verification/dxgi-guard.json','.tools/native-verification/2.2/desktop-results.json','.tools/native-verification/2.2/obs/obs-results.json'):
    assert json.loads((root/file).read_text(encoding='utf-8'))['passed'],file
if VERSION=='2.2.3':
    qa=root/'.tools/native-verification/2.2.3'
    for name in ('regions.json','manual-regions.json','dialogs.json','compact-ui.json'):
        value=json.loads((qa/name).read_text(encoding='utf-8'))
        assert all(row['passed'] for row in value) if isinstance(value,list) else value['passed']
result['passed']=True
if VERSION.startswith('2.3.'):
    qa=root/'.tools/native-verification'/VERSION
    assert all(row['passed'] for row in json.loads((qa/'layout.json').read_text(encoding='utf-8')))
    assert all(row['passed'] for row in json.loads((qa/'dialogs.json').read_text(encoding='utf-8')))
    historical=root/'.tools/native-verification/2.3.0'
    for name in ('obs/result.json','obs/result-fixed.json'):
        value=json.loads((historical/name).read_text(encoding='utf-8'))
        assert value['passed'] and value['original_obs_config_restored'] and not value['stream_started']
    value=json.loads((historical/'output-guard.json').read_text(encoding='utf-8'))
    assert value['passed'] and value['overlay_restored']
    assert value['code_sha256']['streamer_output.py']==sha(root/'dragonlens/streamer_output.py')
output=root/('.tools/native-verification/'+VERSION+'/release-verification.json'); output.parent.mkdir(parents=True,exist_ok=True); output.write_text(json.dumps(result,indent=2),encoding='utf-8')
subprocess.run([sys.executable,str(root/'tools/dev/write_claude_log.py')],check=True)
integrity=[]
for dev in (False,True):
    base=root/('release/dev' if dev else 'release'); package=base/'DragonLens-Desktop'
    for name in ('README.md','THIRD_PARTY_NOTICES.md','VERIFY.md','CLAUDE_ATADASI_NAPLO.log'):
        (package/name).write_bytes((root/name).read_bytes())
    (package/'docs').mkdir(exist_ok=True)
    shutil.copy2(root/'docs/GOOGLE_TRANSPORT_RESEARCH.md',package/'docs/GOOGLE_TRANSPORT_RESEARCH.md')
    exe_sha=sha(package/'DragonLens.exe'); (package/'SHA256.txt').write_text(exe_sha+'  DragonLens.exe\n',encoding='ascii')
    target=base/'DragonLens-Desktop-Windows-x64.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(package.rglob('*')):
            if file.is_file(): archive.write(file,Path('DragonLens-Desktop')/file.relative_to(package))
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert archive.read('DragonLens-Desktop/CLAUDE_ATADASI_NAPLO.log')==(root/'CLAUDE_ATADASI_NAPLO.log').read_bytes()
        assert hashlib.sha256(archive.read('DragonLens-Desktop/DragonLens.exe')).hexdigest()==exe_sha
    zip_sha=sha(target)
    (base/'SHA256SUMS.txt').write_text(zip_sha+'  '+target.name+'\n'+exe_sha+'  DragonLens.exe\n',encoding='ascii')
    integrity.append({'dev':dev,'zip_sha256':zip_sha,'exe_sha256':exe_sha,'zip_crc':'PASS','bytes':target.stat().st_size})
(root/('.tools/native-verification/'+VERSION+'/final-integrity.json')).write_text(json.dumps(integrity,indent=2),encoding='utf-8')
print(json.dumps(integrity,indent=2))
