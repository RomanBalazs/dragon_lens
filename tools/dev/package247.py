"""Final user-package correspondence/CRC/hash verification; no app/network."""
from pathlib import Path
import sys,json,hashlib,re,types,zipfile,shutil
from PyInstaller.archive.readers import CArchiveReader
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.7'
release=ROOT/'release/DragonLens-Desktop';exe=release/'DragonLens.exe'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def shape(value):
    if isinstance(value,types.CodeType):
        return tuple(getattr(value,n) for n in ('co_argcount','co_posonlyargcount','co_kwonlyargcount','co_flags','co_code','co_names','co_varnames','co_freevars','co_cellvars'))+(tuple(shape(v) for v in value.co_consts),)
    return value
build=(QA/'build.txt').read_text(encoding='utf-8-sig');full=re.search(r'(?m)^(\d+) passed in [^\r\n]+',build);assert full,'No passed full build gate'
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
scope={};exec(pyz.extract('dragonlens.version'),scope);assert scope['VERSION']=='2.4.7'
scope={};exec(pyz.extract('dragonlens.build_info'),scope);assert scope['DEV_BUILD'] is False
excluded=[n for n in pyz.toc if n=='dragonlens.updates' or n.startswith(('tools.','dragonlens.demo','dragonlens.verification'))]
locales={p.name:p.read_bytes()==(release/'_internal/dragonlens/locales'/p.name).read_bytes() for p in (ROOT/'dragonlens/locales').glob('*.json')}
assert len(locales)==11 and all(locales.values()) and all(checks.values()) and not excluded
assert (release/'_internal').is_dir()
hashes={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'DragonLens.exe',ROOT/'dist/portable-user/DragonLens/DragonLens.exe',exe)}
assert len(set(hashes.values()))==1
result=dict(version='2.4.7',full_tests=int(full.group(1)),modules_match=checks,locales_match=locales,
    application_code_paths_relative=True,
    dev_build=False,excluded_present=excluded,exe_hashes=hashes,release_ready=False,
    native_abort_unresolved=True,real_obs_timing_verified=False)
if '--verify-only' in sys.argv:
    (QA/'frozen-source-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2));raise SystemExit()
handover=ROOT/'CLAUDE_ATADASI_NAPLO_2.4.7.log';assert handover.exists()
shutil.copy2(handover,ROOT/'CLAUDE_ATADASI_NAPLO.log')
for name in ('CLAUDE_ATADASI_NAPLO.log','CLAUDE_ATADASI_NAPLO_2.4.7.log'):shutil.copy2(ROOT/name,release/name)
zip_path=ROOT/'release/DragonLens-Desktop-Windows-x64.zip'
with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(release.rglob('*')):
        if path.is_file():z.write(path,Path('DragonLens-Desktop')/path.relative_to(release))
with zipfile.ZipFile(zip_path) as z:
    assert z.testzip() is None
    assert hashlib.sha256(z.read('DragonLens-Desktop/DragonLens.exe')).hexdigest()==sha(exe)
    forbidden=[n for n in z.namelist() if any(part in ('user_data','logs','.runtime','.venv','.tools') for part in Path(n).parts)]
    assert not forbidden
    result.update(zip_files=len(z.namelist()),zip_crc_passed=True,forbidden_paths=forbidden)
zip_hash=sha(zip_path);result['zip_sha256']=zip_hash
(ROOT/'release/SHA256SUMS.txt').write_text(zip_hash+'  '+zip_path.name+'\n'+sha(exe)+'  DragonLens.exe\n',encoding='ascii')
smoke=QA/'frozen-startup.json';result['frozen_startup']=json.loads(smoke.read_text(encoding='utf-8')) if smoke.exists() else {'passed':False,'reason':'not run'}
(QA/'package-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2),flush=True)
