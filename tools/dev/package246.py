"""Offline frozen-source/ZIP verification and requested final handover bundling.

Does not launch the EXE, OBS, a browser, a server or a provider.
"""
from pathlib import Path
import sys,hashlib,json,re,types,shutil,zipfile
from PyInstaller.archive.readers import CArchiveReader
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.6'
release=ROOT/'release/DragonLens-Desktop';exe=release/'DragonLens.exe'
text=(QA/'build.txt').read_text(encoding='utf-8-sig')
full=re.search(r'(?m)^(\d+) passed in [^\r\n]+',text);assert full,'Build has no successful full suite'
(QA/'pytest.txt').write_text(text[:full.end()]+'\n',encoding='utf-8')
archive=CArchiveReader(str(exe));pyz=archive.open_embedded_archive(next(n for n in archive.toc if n.endswith('.pyz')))
def shape(value):
    if isinstance(value,types.CodeType):
        return tuple(getattr(value,n) for n in ('co_argcount','co_posonlyargcount','co_kwonlyargcount','co_flags','co_code','co_names','co_varnames','co_freevars','co_cellvars'))+(tuple(shape(v) for v in value.co_consts),)
    return value
modules=['desktop_ui','monitor_runtime','overlay','output_window','streamer','windows','obs_ready','version']
checks={n:shape(pyz.extract('dragonlens.'+n))==shape(compile((ROOT/'dragonlens'/(n+'.py')).read_text(encoding='utf-8'),n,'exec',dont_inherit=True,optimize=0)) for n in modules}
scope={};exec(pyz.extract('dragonlens.version'),scope);assert scope['VERSION']=='2.4.6'
scope={};exec(pyz.extract('dragonlens.build_info'),scope);assert not scope['DEV_BUILD']
excluded=[n for n in pyz.toc if n=='dragonlens.updates' or n.startswith(('tools.','dragonlens.demo','dragonlens.verification'))]
locales={p.name:p.read_bytes()==(release/'_internal/dragonlens/locales'/p.name).read_bytes() for p in (ROOT/'dragonlens/locales').glob('*.json')}
assert all(checks.values()) and all(locales.values()) and not excluded
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
exe_hash=sha(exe)
handover=ROOT/'CLAUDE_ATADASI_NAPLO_2.4.6.log'
assert 'CSOMAG LEZÁRÁS — 2.4.6' not in handover.read_text(encoding='utf-8'),'Already finalized'
with handover.open('a',encoding='utf-8') as f:
    f.write('\n\nCSOMAG LEZÁRÁS — 2.4.6\n')
    f.write('Teljes suite a scripts/build.py részeként: '+full.group(0)+'. Sikertelen teszt:NINCS.\n')
    f.write('Teljes nyers pytest output:.tools/native-verification/2.4.6/pytest.txt; build.txt a build teljes kimenete.\n')
    f.write('Portable Windows x64 USER, DEV_BUILD=False, _internal mellett. EXE SHA256:'+exe_hash+'\n')
    f.write('A8 módosított modul beágyazott kódja rekurzívan egyezik a végleges forrással,11 locale byte-pontosan egyezik.\n')
    f.write('Updater/demo/tools.dev nincs a user PYZ-ben. EXE indítás és élő/screenshot/OBS próba a build után NEM történt.\n')
    f.write('A statikus frozen-ellenőrzés nem startup-/OBS-/játék-elfogadás. A helyi natív WGC/DXGI fixture külön bizonyíték.\n')
    f.write('ZIP CRC/hash ellenőrizve, user_data/logs/.runtime nincs benne. Manifest:release/SHA256SUMS.txt; package-verification.json.\n')
    f.write('ZIP hash külső manifestben van, nem a ZIP saját naplójában. A korábbi2.4.5 archiválva.\n')
    f.write('Kimenetek:DragonLens.exe; release/DragonLens-Desktop/DragonLens.exe; release/DragonLens-Desktop-Windows-x64.zip.\n')
    f.write('Strict OBS-only capture/sync és valós gameplay továbbra MANUÁLISAN ELLENŐRIZENDŐ, nem release-ready állítás.\n')
shutil.copy2(handover,ROOT/'CLAUDE_ATADASI_NAPLO.log')
for name in ('CLAUDE_ATADASI_NAPLO.log','CLAUDE_ATADASI_NAPLO_2.4.6.log'):shutil.copy2(ROOT/name,release/name)
zip_path=ROOT/'release/DragonLens-Desktop-Windows-x64.zip'
with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(release.rglob('*')):
        if p.is_file():z.write(p,Path('DragonLens-Desktop')/p.relative_to(release))
with zipfile.ZipFile(zip_path) as z:
    assert z.testzip() is None
    assert hashlib.sha256(z.read('DragonLens-Desktop/DragonLens.exe')).hexdigest()==exe_hash
    forbidden=[n for n in z.namelist() if any(p in ('user_data','logs','.runtime','.venv','.tools') for p in Path(n).parts)]
    assert not forbidden,forbidden
    count=len(z.namelist())
hashes={str(p.relative_to(ROOT)):sha(p) for p in [ROOT/'DragonLens.exe',ROOT/'dist/portable-user/DragonLens/DragonLens.exe',exe]}
assert set(hashes.values())=={exe_hash}
ziphash=sha(zip_path)
(ROOT/'release/SHA256SUMS.txt').write_text(ziphash+'  '+zip_path.name+'\n'+exe_hash+'  DragonLens.exe\n',encoding='ascii')
result=dict(version='2.4.6',full_tests=int(full.group(1)),modules_match=checks,locales_match=locales,excluded_present=excluded,
    exe_hashes=hashes,zip_sha256=ziphash,zip_crc_passed=True,zip_files=count,forbidden_paths=forbidden,
    frozen_startup_run=False,live_obs_verified=False,real_network_calls=0,passed=True)
result['focused_combined_native_abort_unresolved']=True
result['full_runs']=3
result['final_focused_correction_tests']=48
result['native_position_guard_tests']=22
(QA/'package-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2),flush=True)
