"""Final user-package correspondence/CRC/hash verification; no app/network."""
from pathlib import Path
import sys,json,hashlib,re,types,zipfile,shutil
from PyInstaller.archive.readers import CArchiveReader
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.8'
release=ROOT/'release/DragonLens-Desktop';exe=release/'DragonLens.exe'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def shape(value):
    if isinstance(value,types.CodeType):
        return tuple(getattr(value,n) for n in ('co_argcount','co_posonlyargcount','co_kwonlyargcount','co_flags','co_code','co_names','co_varnames','co_freevars','co_cellvars'))+(tuple(shape(v) for v in value.co_consts),)
    return value
raw=(QA/'build.txt').read_bytes()
try:build=raw.decode('utf-8-sig')
except UnicodeDecodeError:build=raw.decode('cp1250') # Windows localized OSError output; keep raw log intact.
full=re.search(r'(?m)^(\d+) passed in [^\r\n]+',build);assert full,'No passed full build gate'
(QA/'pytest.txt').write_text(build[:full.end()]+'\n',encoding='utf-8')
archive=CArchiveReader(str(exe));pyz=archive.open_embedded_archive(next(n for n in archive.toc if n.endswith('.pyz')))
modules=['output_window','native_alpha','ocr','stabilizer','monitor_runtime','streamer','overlay','desktop_ui','obs_ready','window_capture','windows','version','providers','google_public','translation_router','settings']
checks={n:shape(pyz.extract('dragonlens.'+n))==shape(compile((ROOT/'dragonlens'/(n+'.py')).read_text(encoding='utf-8'),n,'exec',dont_inherit=True,optimize=0)) for n in modules}
def filenames(code):
    result={code.co_filename}
    for value in code.co_consts:
        if isinstance(value,types.CodeType):result.update(filenames(value))
    return result
code_paths={n:sorted(filenames(pyz.extract('dragonlens.'+n))) for n in modules}
assert all(not re.match(r'^[A-Za-z]:[\\/]',path) for paths in code_paths.values() for path in paths),'Absolute application source path embedded'
scope={};exec(pyz.extract('dragonlens.version'),scope);assert scope['VERSION']=='2.4.8'
scope={};exec(pyz.extract('dragonlens.build_info'),scope);assert scope['DEV_BUILD'] is False
excluded=[n for n in pyz.toc if n=='dragonlens.updates' or n.startswith(('tools.','dragonlens.demo','dragonlens.verification'))]
locales={p.name:p.read_bytes()==(release/'_internal/dragonlens/locales'/p.name).read_bytes() for p in (ROOT/'dragonlens/locales').glob('*.json')}
assert len(locales)==11 and all(locales.values()) and all(checks.values()) and not excluded
assert (release/'_internal').is_dir()
paths=[ROOT/'dist/portable-user/DragonLens/DragonLens.exe',exe]
if '--release-only' not in sys.argv:paths.insert(0,ROOT/'DragonLens.exe')
hashes={str(p.relative_to(ROOT)):sha(p) for p in paths}
assert len(set(hashes.values()))==1
result=dict(version='2.4.8',full_tests=int(full.group(1)),modules_match=checks,locales_match=locales,
    application_code_paths_relative=True,
    dev_build=False,excluded_present=excluded,exe_hashes=hashes,release_ready=False,
    native_abort_unresolved=False,native_resource_type_not_fully_mapped=True,
    real_obs_geometry_verified_after_fix=False,real_obs_timing_verified=False,
    root_copy_pending='--release-only' in sys.argv)
if '--verify-only' in sys.argv:
    (QA/'frozen-source-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2));raise SystemExit()
# Existing build copies the prior generic log. Move only generated package
# logs into private QA; the248 public package expressly excludes all logs.
log_archive=QA/'excluded-package-logs';log_archive.mkdir(exist_ok=True)
for log in release.rglob('*.log'):
    assert release.resolve() in log.resolve().parents
    relative=log.relative_to(release);target=log_archive/relative
    target.parent.mkdir(parents=True,exist_ok=True);log.replace(target)

(release/'CANDIDATE.txt').write_text('''DragonLens2.4.8 - PORTABLE TESZTJELOLT / TEST CANDIDATE
Ez nem stabil kiadas. / This is not a stable release.
Az OBS402 elutasitas utani transzformacio-javitas offline ellenorzott;
az uj elo OBS-proba a felhasznalo keresere nem futott le.
L=0/L=2000 felveteles szinkron, valodi jatek es hang: nem igazolt.
A nagyon rovid250ms feliratok egy resze kimaradhat.
Korabbi USER-eroforras-elteres pontos nativ tipusa nem azonositott;
a javitott tesztobjektum-lezaras offline ellenorzott.
OBS transform after rejection402: offline checked, live recheck pending.
Recording-based sync, actual gameplay and audio acceptance remain pending.
Extract the full folder and keep _internal beside DragonLens.exe.
''',encoding='utf-8')

zip_path=ROOT/'release/DragonLens-Desktop-Windows-x64.zip'
with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(release.rglob('*')):
        if path.is_file():z.write(path,Path('DragonLens-Desktop')/path.relative_to(release))
with zipfile.ZipFile(zip_path) as z:
    assert z.testzip() is None
    assert hashlib.sha256(z.read('DragonLens-Desktop/DragonLens.exe')).hexdigest()==sha(exe)
    forbidden=[n for n in z.namelist() if any(part in ('user_data','logs','.runtime','.venv','.tools') for part in Path(n).parts)]
    assert not forbidden and not any(n.lower().endswith('.log') for n in z.namelist())
    result.update(zip_files=len(z.namelist()),zip_crc_passed=True,forbidden_paths=forbidden)
zip_hash=sha(zip_path);result['zip_sha256']=zip_hash
(ROOT/'release/SHA256SUMS.txt').write_text(zip_hash+'  '+zip_path.name+'\n'+sha(exe)+'  DragonLens.exe\n',encoding='ascii')
smoke=QA/'frozen-startup.json';result['frozen_startup']=json.loads(smoke.read_text(encoding='utf-8')) if smoke.exists() else {'passed':False,'reason':'not run'}
(QA/'package-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2),flush=True)
