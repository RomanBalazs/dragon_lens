"""Match frozen source/resources, verify portable CRC/privacy and mark candidate."""
from pathlib import Path
import sys,json,hashlib,re,types,zipfile,struct
from PyInstaller.archive.readers import CArchiveReader
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.9'
release=ROOT/'release/DragonLens-Desktop';exe=release/'DragonLens.exe'
binary=exe.read_bytes();pe=struct.unpack_from('<I',binary,0x3c)[0]
assert binary[:2]==b'MZ' and binary[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',binary,pe+4)[0]==0x8664
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def shape(value):
    if isinstance(value,types.CodeType):
        return tuple(getattr(value,n) for n in ('co_argcount','co_posonlyargcount','co_kwonlyargcount','co_flags','co_code','co_names','co_varnames','co_freevars','co_cellvars'))+(tuple(shape(v) for v in value.co_consts),)
    return value
raw=(QA/'build.txt').read_bytes()
try:build=raw.decode('utf-8-sig')
except UnicodeDecodeError:build=raw.decode('cp1250')
full=re.search(r'(?m)^(\d+) passed in [^\r\n]+',build);assert full,'Full build gate did not pass'
(QA/'pytest.txt').write_text(build[:full.end()]+'\n',encoding='utf-8')
archive=CArchiveReader(str(exe));pyz=archive.open_embedded_archive(next(n for n in archive.toc if n.endswith('.pyz')))
modules=['output_window','native_alpha','ocr','stabilizer','monitor_runtime','streamer','overlay','desktop_ui','obs_ready','window_capture','windows','version','providers','google_public','translation_router','settings','workspace_ui','dialogs','ui_controls','support','theme','i18n']
checks={n:shape(pyz.extract('dragonlens.'+n))==shape(compile((ROOT/'dragonlens'/(n+'.py')).read_text(encoding='utf-8'),n,'exec',dont_inherit=True,optimize=0)) for n in modules}
def filenames(code):
    out={code.co_filename}
    for value in code.co_consts:
        if isinstance(value,types.CodeType):out.update(filenames(value))
    return out
assert all(not re.match(r'^[A-Za-z]:[\\/]',p) for n in modules for p in filenames(pyz.extract('dragonlens.'+n)))
scope={};exec(pyz.extract('dragonlens.version'),scope);assert scope['VERSION']=='2.4.9'
scope={};exec(pyz.extract('dragonlens.build_info'),scope);assert scope['DEV_BUILD'] is False
excluded=[n for n in pyz.toc if n=='dragonlens.updates' or n.startswith(('tools.','dragonlens.demo','dragonlens.verification'))]
locales={p.name:p.read_bytes()==(release/'_internal/dragonlens/locales'/p.name).read_bytes() for p in (ROOT/'dragonlens/locales').glob('*.json')}
assert len(locales)==11 and all(locales.values()) and all(checks.values()) and not excluded
qr=ROOT/'dragonlens/assets/support/revolut_qr.png';assert sha(qr)==sha(release/'_internal/dragonlens/assets/support/revolut_qr.png')
locations=[ROOT,ROOT/'dist/portable-user/DragonLens',release]
hashes={str(p.relative_to(ROOT)/'DragonLens.exe'):sha(p/'DragonLens.exe') for p in locations};assert len(set(hashes.values()))==1
trees=[{str(f.relative_to(p/'_internal')):sha(f) for f in (p/'_internal').rglob('*') if f.is_file()} for p in locations]
assert trees[0]==trees[1]==trees[2]
result=dict(version='2.4.9',pe_machine='AMD64',baseline_tests=469,full_tests=int(full.group(1)),modules_match=checks,locales_match=locales,qr_sha256=sha(qr),all_internal_files_match=len(trees[0]),exe_hashes=hashes,release_ready=False,dev_build=False,excluded_present=excluded)
if '--verify-only' in sys.argv:
    (QA/'frozen-source-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2));raise SystemExit()
log_archive=QA/'excluded-package-logs';log_archive.mkdir(exist_ok=True)
for path in release.rglob('*.log'):
    assert release.resolve() in path.resolve().parents
    target=log_archive/path.relative_to(release);target.parent.mkdir(parents=True,exist_ok=True);path.replace(target)
(release/'CANDIDATE.txt').write_text('''DragonLens 2.4.9 - PORTABLE TESZTJELOLT / TEST CANDIDATE
Nem stabil kiadas. / Not a stable release.
Offline WGC/Windows OCR/mock HTTP/native RGBA/WGC path passed L0/L2000.
Installed OBS transform402 reproduced, sanitized, neutral transform readback passed.
Current OBS inputs had zero dimensions/empty pixels in authorized read-only check.
Full OBS setup + Hungarian program recording, L0/L2000 >=20 onset/clear timing
events, actual gameplay and audio acceptance remain PENDING.
Native lifetime regressions tested; this is not a guarantee against all native risks.
Keep the entire _internal folder beside DragonLens.exe. No Python installation needed.
''',encoding='utf-8')
zip_path=ROOT/'release/DragonLens-Desktop-Windows-x64.zip'
with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
    for path in sorted(release.rglob('*')):
        if path.is_file():z.write(path,Path('DragonLens-Desktop')/path.relative_to(release))
with zipfile.ZipFile(zip_path) as z:
    assert z.testzip() is None
    assert hashlib.sha256(z.read('DragonLens-Desktop/DragonLens.exe')).hexdigest()==sha(exe)
    forbidden=[n for n in z.namelist() if any(p in ('user_data','logs','.runtime','.venv','.tools','reference') for p in Path(n).parts) or n.lower().endswith(('.log','.sqlite3','.mp4','.jpeg')) or re.search(r'/0[1-6]_(home|regions|translation|settings|tools|about)\.png$',n)]
    assert not forbidden,forbidden
    result.update(zip_files=len(z.namelist()),zip_crc_passed=True,forbidden_paths=forbidden)
zip_hash=sha(zip_path);result['zip_sha256']=zip_hash
(ROOT/'release/SHA256SUMS.txt').write_text(zip_hash+'  '+zip_path.name+'\n'+sha(exe)+'  DragonLens.exe\n',encoding='ascii')
smoke=QA/'frozen-startup.json';result['frozen_startup']=json.loads(smoke.read_text(encoding='utf-8')) if smoke.exists() else {'passed':False,'reason':'not run'}
(QA/'package-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
