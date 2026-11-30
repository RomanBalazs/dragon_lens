"""Portable directory build; no fixed drive, extraction path, demo or user data."""
from pathlib import Path
import hashlib,importlib.metadata,json,os,shutil,subprocess,sys,sysconfig,time,zipfile

root=Path(os.environ.get('DRAGONLENS_ROOT',Path(__file__).resolve().parent.parent)).resolve()
os.chdir(root); sys.path.insert(0,str(root))
from dragonlens.version import VERSION
from scripts.build_policy import verify_build_runtime,assert_ocr_bundle,assert_package_without_microsoft_runtime,record_built_helper
runtime_evidence=verify_build_runtime(root)
dev=os.environ.get('DRAGONLENS_DEV')=='1'
from dragonlens import build_info as source_build_info
issues_url=os.environ.get('DRAGONLENS_SUPPORT_ISSUES_URL',getattr(source_build_info,'SUPPORT_ISSUES_URL','')).strip()
from urllib.parse import urlsplit
if issues_url:
    issue_parts=urlsplit(issues_url)
    if not issues_url.startswith('https://') or not issue_parts.hostname or issue_parts.username or issue_parts.password:
        raise SystemExit('SUPPORT_ISSUES_URL must be an HTTPS URL without credentials')
for key,relative in {'TEMP':'.runtime/temp','TMP':'.runtime/temp','PIP_CACHE_DIR':'.tools/pip-cache',
 'PYINSTALLER_CONFIG_DIR':'.tools/pyinstaller-cache','PYTHONPYCACHEPREFIX':'.tools/pycache',
 'PRE_COMMIT_HOME':'.tools/pre-commit'}.items():
    folder=root/relative; folder.mkdir(parents=True,exist_ok=True); os.environ[key]=str(folder)
sys.pycache_prefix=str(root/'.tools/pycache')
windows=Path(os.environ['SystemRoot'])
os.environ['PATH']=os.pathsep.join([sys.base_prefix,str(Path(sys.base_prefix)/'DLLs'),str(windows/'System32'),str(windows)])
licenses=root/'licenses'; licenses.mkdir(exist_ok=True)
native=root/'.tools/ocr-runtime.zip'
if not native.exists(): raise SystemExit('Build the pinned OCR sources and prepare the verified OCR bundle first; see BUILDING.md')
assert_ocr_bundle(root)
if not all((root/'dragonlens/assets'/name).exists() for name in ('dragonlens.ico','Inter.ttf','Orbitron.ttf','JetBrainsMono.ttf','NotoSansArabic.ttf','NotoSansDevanagari.ttf')):
    subprocess.run([sys.executable,str(root/'scripts/prepare_assets.py')],check=True)
for dist in importlib.metadata.distributions():
    for file in dist.files or []:
        if '.dist-info' in str(file) and any(s in str(file).lower() for s in ('license','copying','notice')):
            source=Path(dist.locate_file(file))
            if source.is_file():
                target=licenses/'python-packages'/dist.metadata['Name']/Path(*file.parts[1:])
                target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source,target)
(licenses/'python-packages.json').write_text(json.dumps({d.metadata['Name']:d.version for d in importlib.metadata.distributions()},indent=2),encoding='utf-8')
offline_env=dict(os.environ,PYTHONPATH=os.pathsep.join([str(root/'tests/offline_site'),str(root)]))
test_log=root/'.tools/native-verification'/VERSION/'pytest.txt'
test_log.parent.mkdir(parents=True,exist_ok=True)
with test_log.open('w',encoding='utf-8') as output:
    test_result=subprocess.run([sys.executable,'-m','pytest','tests','-q'],env=offline_env,
                               stdout=output,stderr=subprocess.STDOUT)
print(test_log.read_text(encoding='utf-8'),flush=True)
test_result.check_returncode()
guard_report=root/'.tools/native-verification/dxgi-guard.json'
expected={name:hashlib.sha256((root/'dragonlens'/name).read_bytes()).hexdigest() for name in ('capture_guard.py','dxgi.py','overlay.py')}
guard=json.loads(guard_report.read_text(encoding='utf-8')) if guard_report.exists() else {}
if not (guard.get('passed') and guard.get('overlay_restored') and guard.get('code_sha256')==expected):
    subprocess.run([sys.executable,str(root/'tools/dev/verify_dxgi_guard.py')],check=True,env=offline_env)
    guard=json.loads(guard_report.read_text(encoding='utf-8'))
    if not guard.get('passed') or not guard.get('overlay_restored'): raise SystemExit('Overlay feedback test failed; release blocked')
window_report=root/'.tools/native-verification/2.2/desktop-results.json'
window_hashes={name:hashlib.sha256((root/'dragonlens'/name).read_bytes()).hexdigest() for name in ('window_capture.py','monitor_runtime.py','ocr.py','overlay.py','region_analysis.py')}
window_check=json.loads(window_report.read_text(encoding='utf-8')) if window_report.exists() else {}
if not (window_check.get('passed') and window_check.get('code_sha256')==window_hashes):
    subprocess.run([sys.executable,str(root/'tools/dev/verify_desktop_22.py')],check=True,env=offline_env)
info=root/'dragonlens/build_info.py'; original=info.read_text(encoding='utf-8')
extra=[]
if not dev: extra+=['--exclude-module','dragonlens.updates']
mode='dev' if dev else 'user'
out=root/'dist'/('portable-'+mode)
helper_out=root/'build/helper-dist'
def freeze_with_policy(command,label):
    """Generate the ordinary spec, then enforce the approved native policy."""
    args=[];paths={};index=3
    while index<len(command):
        item=command[index]
        if item in ('--noconfirm','--clean'):index+=1;continue
        if item in ('--distpath','--workpath'):
            paths[item]=command[index+1];index+=2;continue
        args.append(item);index+=1
    subprocess.run([sys.executable,'-m','PyInstaller.utils.cliutils.makespec',*args],check=True)
    name=args[args.index('--name')+1]
    spec=root/'build'/(name+'.spec');text=spec.read_text(encoding='utf-8')
    marker='pyz = PYZ('
    if text.count(marker)!=1:raise RuntimeError('Generated PyInstaller spec shape changed; review native-policy insertion')
    policy='from scripts.build_policy import apply_spec_policy\napply_spec_policy(a, '+repr(str(root))+', '+repr(label)+')\n\n'
    text='import sys\nsys.path.insert(0, '+repr(str(root))+')\n'+text.replace(marker,policy+marker,1)
    spec.write_text(text,encoding='utf-8')
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--clean',
                    '--distpath',paths['--distpath'],'--workpath',paths['--workpath'],str(spec)],check=True)

freeze_with_policy([sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onefile','--windowed',
 '--name','DragonLensUpdater','--distpath',str(helper_out),'--workpath',str(root/'build/helper-work'),
 '--specpath',str(root/'build'),'--runtime-hook',str(root/'scripts/runtime_hook.py'),
 '--exclude-module','PySide6','--exclude-module','requests','--exclude-module','dragonlens.updates',
 '--exclude-module','tools',str(root/'scripts/updater_entry.py')],'helper')
helper=helper_out/'DragonLensUpdater.exe'
record_built_helper(root)
from scripts.package_compliance import license_tree
portable_licenses=license_tree(licenses,root/'build'/('compliance-'+str(time.time_ns())))
from dragonlens.update_package import Version
numbers=Version(VERSION).numbers+(0,)
version_file=root/'build/windows-version.txt'
version_file.write_text('VSVersionInfo(ffi=FixedFileInfo(filevers='+repr(numbers)+',prodvers='+repr(numbers)+',mask=0x3f,flags=2,OS=0x40004,fileType=1,subtype=0,date=(0,0)),kids=[StringFileInfo([StringTable("040904B0",[StringStruct("FileVersion","'+'.'.join(map(str,numbers))+'"),StringStruct("ProductVersion","'+VERSION+'"),StringStruct("ProductName","DragonLens"),StringStruct("CompanyName","Dragon989 Labs")])]),VarFileInfo([VarStruct("Translation",[1033,1200])])])',encoding='utf-8')
extra+=['--version-file',str(version_file)]
command=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--windowed',
 '--name','DragonLens','--icon',str(root/'dragonlens/assets/dragonlens.ico'),
 '--runtime-hook',str(root/'scripts/runtime_hook.py'),'--workpath',str(root/'build'/('native-'+mode)),
 '--distpath',str(out),'--specpath',str(root/'build'),
 '--add-data',f'{root/"dragonlens/assets"};dragonlens/assets',
 '--add-data',f'{root/"dragonlens/locales"};dragonlens/locales',
 '--add-data',f'{native};.','--add-data',f'{portable_licenses};licenses','--add-data',f'{helper};.',
 '--collect-data','certifi','--collect-submodules','winrt',
 '--collect-binaries','winrt','--collect-data','winrt','--collect-all','dxcam','--collect-all','windows_capture',
 '--exclude-module','tkinter','--exclude-module','pytest','--exclude-module','obsws_python',
 '--exclude-module','dragonlens.demo',
 '--exclude-module','dragonlens.verification','--exclude-module','tools',
 '--exclude-module','PySide6.QtWebEngineCore','--exclude-module','PySide6.QtWebEngineWidgets',
 '--exclude-module','PySide6.QtWebEngineQuick','--exclude-module','PySide6.QtQml',
 '--exclude-module','PySide6.QtQuick','--exclude-module','PySide6.QtNetwork',*extra,str(root/'main.py')]
try:
    info.write_text(f'"""Generated build mode."""\nDEV_BUILD = {dev!r}\nSUPPORT_ISSUES_URL = {issues_url!r}\n',encoding='utf-8')
    freeze_with_policy(command,'application')
finally: info.write_text(original,encoding='utf-8')
package=out/'DragonLens'
from scripts.build_policy import normalize_external_runtime_imports
import_remediation=normalize_external_runtime_imports(package)
remediation_blob=json.dumps(import_remediation,indent=2).encode('utf-8')
(licenses/'native-import-remediation.json').write_bytes(remediation_blob)
(package/'_internal/licenses/native-import-remediation.json').write_bytes(remediation_blob)
# Add the newly generated receipt to the same byte-preserving notice index.
receipt_sha=hashlib.sha256(remediation_blob).hexdigest()
receipt_path='texts/'+receipt_sha[:32]+'.txt'
(package/'_internal/licenses'/receipt_path).write_bytes(remediation_blob)
receipt_index=package/'_internal/licenses/license-index.json'
receipt_value=json.loads(receipt_index.read_text(encoding='utf-8'))
receipt_value['files']=[row for row in receipt_value['files'] if row.get('source')!='native-import-remediation.json']
receipt_value['files'].append(dict(source='native-import-remediation.json',file=receipt_path,sha256=receipt_sha,bytes=len(remediation_blob)))
receipt_index.write_text(json.dumps(receipt_value,indent=2),encoding='utf-8')
package_runtime_policy=assert_package_without_microsoft_runtime(package)
(root/'build/runtime-policy-final.json').write_text(json.dumps(package_runtime_policy,indent=2),encoding='utf-8')
from scripts.package_compliance import compact_duplicate_metadata_notices,sanitize_vendor_sboms
sanitize_vendor_sboms(package)
compact_duplicate_metadata_notices(package,root/'build'/('metadata-notice-backup-'+str(time.time_ns())))
release_root=root/'release'/('dev' if dev else '')
release_root.mkdir(parents=True,exist_ok=True); release=release_root/'DragonLens-Desktop'
archive=root/'.tools/previous-releases'/str(time.time_ns()); archive.mkdir(parents=True)
if release.exists(): release.rename(archive/'DragonLens-Desktop')
shutil.copytree(package,release)
for name in ('README.md','THIRD_PARTY_NOTICES.md','LICENSE','RELEASE_NOTES.md'):
    if (root/name).exists(): shutil.copy2(root/name,release/name)
if 'BLOCKED' in (licenses/'COMPLIANCE.md').read_text(encoding='utf-8'):
    (release/'CANDIDATE.txt').write_text('UNPUBLISHED REVIEW CANDIDATE — NOT CLEARED FOR DISTRIBUTION\nDragonLens '+VERSION+'\nSee _internal/licenses/COMPLIANCE.md and SOURCES.md. Third-party obligations and owner publication approval remain unresolved.\n',encoding='utf-8')
checksum=hashlib.file_digest((release/'DragonLens.exe').open('rb'),'sha256').hexdigest()
(release/'SHA256.txt').write_text(checksum+'  DragonLens.exe\n',encoding='ascii')
from dragonlens.update_package import PRODUCT,MANIFEST,read_manifest
manifest=dict(schema=1,product=PRODUCT,platform='Windows-x64',version=VERSION,files={})
for file in sorted(release.rglob('*')):
    if file.is_file():manifest['files'][file.relative_to(release).as_posix()]=dict(size=file.stat().st_size,sha256=hashlib.file_digest(file.open('rb'),'sha256').hexdigest())
(release/MANIFEST).write_text(json.dumps(manifest,sort_keys=True,indent=2),encoding='utf-8')
read_manifest(release,VERSION)
for target in (package,):
    for name in ('README.md','THIRD_PARTY_NOTICES.md','LICENSE','RELEASE_NOTES.md','SHA256.txt',MANIFEST):
        if target==root and name in ('README.md','THIRD_PARTY_NOTICES.md','LICENSE','RELEASE_NOTES.md'):continue
        shutil.copy2(release/name,target/name)
    if (release/'CANDIDATE.txt').exists():shutil.copy2(release/'CANDIDATE.txt',target/'CANDIDATE.txt')
zip_path=release_root/('DragonLens-'+VERSION+'-Windows-x64.zip')
with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as bundle:
    for file in sorted(release.rglob('*')):
        if file.is_file(): bundle.write(file,Path('DragonLens-Desktop')/file.relative_to(release))
zip_hash=hashlib.file_digest(zip_path.open('rb'),'sha256').hexdigest()
(release_root/'SHA256SUMS.txt').write_text(zip_hash+'  '+zip_path.name+'\n'+checksum+'  DragonLens.exe\n',encoding='ascii')
print(json.dumps({'version':VERSION,'dev':dev,'exe':str(release/'DragonLens.exe'),'sha256':checksum,'zip_sha256':zip_hash}),flush=True)
