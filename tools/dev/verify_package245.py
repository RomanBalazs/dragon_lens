"""Offline frozen bytecode/locale checks and a disposable portable smoke copy.

Does not launch/control any app. The smoke copy is opened separately using Sky.
"""
from pathlib import Path
import sys,json,hashlib,shutil,types
from PyInstaller.archive.readers import CArchiveReader
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
OUT=ROOT/'.tools/native-verification/2.4.5'
package=ROOT/'release/DragonLens-Desktop';exe=package/'DragonLens.exe'
archive=CArchiveReader(str(exe));pyz=archive.open_embedded_archive(next(n for n in archive.toc if n.endswith('.pyz')))

def comparable(code):
    if isinstance(code,types.CodeType):
        return tuple(getattr(code,n) for n in ('co_argcount','co_posonlyargcount','co_kwonlyargcount','co_nlocals','co_stacksize','co_flags','co_code','co_names','co_varnames','co_freevars','co_cellvars'))+(tuple(comparable(v) for v in code.co_consts),)
    return code

modules=['stabilizer','monitor_runtime','region_analysis','overlay','streamer','version']
checks={}
for name in modules:
    source=ROOT/'dragonlens'/(name+'.py')
    checks[name]=comparable(pyz.extract('dragonlens.'+name))==comparable(compile(source.read_text(encoding='utf-8'),str(source),'exec',dont_inherit=True,optimize=0))
scope={};exec(pyz.extract('dragonlens.version'),scope);version=scope['VERSION']
scope={};exec(pyz.extract('dragonlens.build_info'),scope)
locales={p.name:p.read_bytes()==(package/'_internal/dragonlens/locales'/p.name).read_bytes() for p in (ROOT/'dragonlens/locales').glob('*.json')}
report=dict(version=version,dev_build=scope['DEV_BUILD'],modules_match=checks,locales_match=locales,
    forbidden_modules=[n for n in pyz.toc if n=='dragonlens.updates' or n.startswith(('tools.','dragonlens.demo','dragonlens.verification'))],
    exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
assert version=='2.4.5' and not scope['DEV_BUILD'] and all(checks.values()) and all(locales.values()) and not report['forbidden_modules'],report
smoke=ROOT/'.runtime/frozen245'
smoke.mkdir(parents=True,exist_ok=True)
shutil.copy2(exe,smoke/exe.name)
shutil.copytree(package/'_internal',smoke/'_internal',dirs_exist_ok=True)
from dragonlens.settings import Settings
from dragonlens.monitors import enumerate_monitors
settings=Settings(smoke)
settings.update({'ui_language':'hu','google_notice_seen':True,'minimize_to_tray':False,'ui':{'mode':'user'},'selected_window':'','window_sources':{}})
settings.remember_monitors(enumerate_monitors());settings.save()
report['smoke_path']=str(smoke/exe.name)
(OUT/'frozen-modules.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report),flush=True)
