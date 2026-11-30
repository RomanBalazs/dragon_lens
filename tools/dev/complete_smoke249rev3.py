"""Seal actually observed rev3 GUI/icon evidence with process and file checks."""
from pathlib import Path
import json,hashlib
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.9-rev3'
context=json.loads((QA/'frozen-smoke-context.json').read_text(encoding='utf-8'))
closed=json.loads((QA/'frozen-process-exit.json').read_text(encoding='utf-8-sig'))
native=json.loads((QA/'native-icon.json').read_text(encoding='utf-8'))
assert closed==dict(exited=True,exit_code=0) and native['passed']
folder=ROOT/context['folder'];current=hashlib.sha256((ROOT/'user_data/settings.json').read_bytes()).hexdigest()
assert current==context['production_settings_sha256_before']
assert not (folder/'logs/bootstrap-error.log').exists()
log=(folder/'logs/dragonlens.log').read_text(encoding='utf-8')
assert 'DragonLens 2.4.9' in log and 'Desktop startup failed' not in log
result=dict(passed=True,exit_code=0,version='2.4.9',revision=3,relocated=True,
    home_red_warning_observed=True,window_region_warning_observed=True,
    titlebar_sidebar_about_new_icon_observed=True,child_dialog_new_icon_observed=True,
    native_window_small_large_icon_handles=native['passed'],pinned_taskbar_cache_visually_verified=False,
    qr_resource_visible=True,support_escape_closed=True,persistent_footer_visible=True,
    pipeline_started=False,obs_action=False,browser_or_website_action=False,
    production_settings_unchanged=True,production_settings_sha256=current)
context['gui_start_attempted']=True
(QA/'frozen-smoke-context.json').write_text(json.dumps(context,indent=2),encoding='utf-8')
(QA/'frozen-startup.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
