"""Prepare an isolated F: portable smoke copy, never user settings/credentials."""
from pathlib import Path
import sys,json,shutil,hashlib,uuid
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));QA=ROOT/'.tools/native-verification/2.4.8'
verified=json.loads((QA/'frozen-source-verification.json').read_text(encoding='utf-8'))
assert verified['version']=='2.4.8' and verified['dev_build'] is False
source=ROOT/'release/DragonLens-Desktop';target=ROOT/'.runtime'/('frozen248-'+uuid.uuid4().hex[:6])
assert not target.exists();target.mkdir()
shutil.copy2(source/'DragonLens.exe',target/'DragonLens.exe');shutil.copytree(source/'_internal',target/'_internal')
from dragonlens.settings import Settings
from dragonlens.monitors import enumerate_monitors
settings=Settings(target)
settings.update({'ui_language':'hu','google_notice_seen':True,'translate_backend':'google','translate_provider_explicit':True,
    'capture_mode':'window','selected_window':'','window_sources':{},'ui':{'mode':'user'},'minimize_to_tray':False,'start_with_windows':False})
settings.remember_monitors(enumerate_monitors());settings.save()
production=ROOT/'user_data/settings.json'
result=dict(folder=str(target.relative_to(ROOT)),exe_sha256=hashlib.sha256((target/'DragonLens.exe').read_bytes()).hexdigest(),
            production_settings_sha256_before=hashlib.sha256(production.read_bytes()).hexdigest() if production.exists() else None,
            clean_settings=True,google_notice_seen=True,empty_source=True,gui_start_attempted=False)
(QA/'frozen-smoke-context.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
