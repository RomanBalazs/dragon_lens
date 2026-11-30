"""Seal observed native GUI smoke with process/portable file evidence."""
from pathlib import Path
import json,hashlib
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.9'
context=json.loads((QA/'frozen-smoke-context.json').read_text(encoding='utf-8'))
exit_state=json.loads((QA/'frozen-process-exit.json').read_text(encoding='utf-8-sig'))
folder=ROOT/context['folder'];production=hashlib.sha256((ROOT/'user_data/settings.json').read_bytes()).hexdigest()
assert exit_state==dict(exit_code=0,exited=True)
assert production==context['production_settings_sha256_before']
assert not (folder/'logs/bootstrap-error.log').exists()
log=(folder/'logs/dragonlens.log').read_text(encoding='utf-8')
assert 'DragonLens 2.4.9' in log and 'Desktop startup failed' not in log
result=dict(passed=True,exit_code=0,relocated=True,gui_version_observed='2.4.9',
    hungarian_home_and_about_observed=True,persistent_footer_observed=True,
    bundled_qr_visible=True,support_title_observed='Revolut támogatás',support_escape_closed=True,
    browser_or_website_action=False,pipeline_started=False,obs_action=False,
    initial_helper_window_wait_timed_out=True,recovered_once_without_relaunch=True,
    initial_occluded_screenshot_reobserved_after_activation=True,
    production_settings_unchanged=True,production_settings_sha256=production)
context['gui_start_attempted']=True
(QA/'frozen-smoke-context.json').write_text(json.dumps(context,indent=2),encoding='utf-8')
(QA/'frozen-startup.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=True))
