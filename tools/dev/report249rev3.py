"""Seal revision3 delivery while retaining historical revision2 evidence verbatim."""
from pathlib import Path
import json,hashlib,shutil
ROOT=Path(__file__).resolve().parents[2];QA=ROOT/'.tools/native-verification/2.4.9-rev3'
baseline=json.loads((QA/'baseline.json').read_text(encoding='utf-8'))
package=json.loads((QA/'package-verification.json').read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert package['embedded_icon']['passed'] and package['zip_crc_passed']
assert package['frozen_startup']['passed'] and package['frozen_startup']['exit_code']==0
assert sha(ROOT/'user_data/settings.json')==baseline['settings_sha256']
core=('capture_guard.py','dxgi.py','window_capture.py','windows.py','ocr.py','monitor_runtime.py','translate.py','translation_router.py','google_public.py','provider_http.py','stabilizer.py','settings.py','source_state.py','region_editor.py','overlay.py','output_window.py','streamer.py','obs_ready.py','credentials.py','support.py','version.py')
unchanged={name:sha(ROOT/'dragonlens'/name)==sha(QA/'baseline-src/dragonlens'/name) for name in core};assert all(unchanged.values())
archive=ROOT/baseline['rollback'];old=(archive/'CLAUDE_ATADASI_NAPLO_2.4.9.log').read_text(encoding='utf-8')
shutil.copy2(QA/'pytest.txt',ROOT/'.tools/native-verification/2.4.9/pytest.txt')
body=f'''DragonLens 2.4.9 REVISION 3 - CLAUDE HANDOVER
Date:2026-11-27. CANDIDATE ONLY, NOT stable. Version remains2.4.9 as requested.
This section supersedes the revision2 package hashes. Historical report follows.

BASELINE / PRESERVATION
Actual revision2 baseline501 tests, EXE:{baseline['baseline_exe_sha256']}
Rollback package, original ZIP/manifest/log:{archive}
Source snapshot:{QA/'baseline-src'}
Current user settings preserved byte-for-byte SHA256:{baseline['settings_sha256']}
No commit/push/publication; project/temp/build writes on F: via scripts/f_env.ps1.

SCOPE AND FUNCTION
Only rev3 presentation additions implemented. Six pages, one runtime, source/ROI
identity, explicit Save/Discard/Cancel, OCR/provider/cache/pacing, shared renderer,
OBS-only Streamer routing and original native lifetime fixes are retained.
Home recommendation is now a high-contrast dark-red warning card with a triangle.
Regions has the supplied active-source-window guidance, ONLY in window capture.
Both existing Add/Edit flows, card Edit and Ctrl+Alt+E callback share the notice.
One foreground HWND read occurs on a valid window editor attempt. If background,
a localized inline action notice is shown; Regions scrolls to it if already open.
No new foreground veto, automatic activation/restore or hidden capture change.
Existing snapshot/editor path and real errors continue unchanged. Monitor paths
do not query or require foreground. Static advice is visible before interaction.

Important audit: baseline source_state.probe/evaluate and MainWindow editor entry
do NOT contain a foreground gate. Clicking DragonLens normally foregrounds its
own UI. The rev3 final Execution checkpoint explicitly prohibits adding a new
restriction, so the earlier suggested 'required' copy is UI guidance, not a newly
enforced technical limitation. No unproven capture fix was invented.
Detailed audit:{QA/'foreground-audit.txt'}
All three new keys localized in11 UI languages, Arabic RTL retained.
Layouts verified at1920x1080/1366x768 and100/125/150percent, both modes and both
capture settings:72 changed-page screenshot cases, plus Arabic screenshots.
Warnings can be read via existing vertical page scroll on small work areas;
Save/Start/Stop/status remain accessible. No horizontal scroll/clipped warning.

APPROVED ICON / EXE LAUNCHER
User-supplied dragon/flask ICO copied unchanged to assets/dragonlens.ico.
ICO SHA256:acefdcd154abff46b69d9b3af3be95495e79b2d132a5fa81db069d665a5fd1c1
User-supplied PNG copied unchanged to existing assets/avatar.png resource.
PNG SHA256:dce10f9492f035d1c569ad7fa14a5e97e9d0bf03ada20cc9713a2efd4900e68b
All7 sizes16/24/32/48/64/128/256 preserved. Existing PyInstaller --icon path now
embeds this exact ICO. PE GROUP_ICON/ICON image payloads compared byte-hash by
resolution with the approved ICO, not merely checking the Qt title-bar icon.
QApplication default icon, existing MainWindow/tray icon and sidebar/About use the
approved resource. Missing approved resources now stop asset preparation instead
of silently generating the older placeholder. No icon-cache purge or OS changes.
Frozen Qt window/branding and taskbar-icon evidence is detailed in frozen-startup
and native-icon artifacts; pinned Explorer/taskbar cache behavior is not guaranteed.

TESTS / BUILD
Original historical baseline469; revision2 baseline501.
New revision3 targeted29 passed; combined focused84 passed, no failures.
Final full gate:{package['full_tests']} passed,zero failing tests. Invoked once by
existing scripts/build.py after final product changes. No old test assertion was
removed/changed, and no skip/xfail was added for this revision.
Full raw output:{QA/'pytest.txt'}
Canonical latest raw output:.tools/native-verification/2.4.9/pytest.txt
Raw build:{QA/'build.txt'}
Source/frozen correspondence:{len(package['modules_match'])} modules,11 locales,
approved icon/PNG and QR resources; AMD64 PE, DEV_BUILD=False, updater excluded.
Root/dist/release EXEs and all{package['all_internal_files_match']} _internal files match.
Final ZIP CRC and privacy checks passed: no logs/user_data/SQLite/recordings,
reference mockups or original Revolut JPEG. Privacy repack adds CANDIDATE.txt and
removes generic historical log; final ZIP hash supersedes raw build's initial ZIP.
EXE SHA256:{next(iter(package['exe_hashes'].values()))}
Final ZIP SHA256:{package['zip_sha256']}
Root EXE:{ROOT/'DragonLens.exe'}
Release EXE:{ROOT/'release/DragonLens-Desktop/DragonLens.exe'}
ZIP:{ROOT/'release/DragonLens-Desktop-Windows-x64.zip'}
Manifest:{ROOT/'release/SHA256SUMS.txt'}
Isolated, relocated frozen startup/close:{json.dumps(package['frozen_startup'],ensure_ascii=True)}
No production user configuration was used or overwritten in the GUI smoke.

COMMANDS (each uses scripts/f_env.ps1 and .venv/Scripts/python.exe)
tools/dev/baseline249rev3.py (before edits)
tools/dev/localize249rev3.py
pytest tests/test_revision3_249.py -q
pytest tests/test_revision3_249.py tests/test_workspace_249.py tests/test_source_223.py tests/test_status_241.py tests/test_output_249.py -q
tools/dev/layout249rev3.py (effective scales1.0/1.25/1.5; no system DPI change)
scripts/build.py (DRAGONLENS_DEV=0)
tools/dev/package249rev3.py --verify-only; tools/dev/prepare_smoke249rev3.py
Native GUI smoke through Computer Use, then tools/dev/package249rev3.py
tools/dev/report249rev3.py
Core files unchanged by SHA comparison:{json.dumps(unchanged,sort_keys=True)}

UNCHANGED RELEASE BLOCKERS
No new live OBS connection, external provider HTTP test, recording or stream
start/stop in this revision. Previous OBS protocol/empty-input findings remain
historical revision2 evidence, not newly verified current OBS state.
Full OBS source setup + actual Hungarian program recording, L0/L2000 >=20 onset
and >=20 clear events, frame uncertainty/p95/max/misses, <=100ms timing and <=2px
alignment, real gameplay/audio and live provider latency remain UNVERIFIED.
Any further automated OBS connection requires fresh finite-budget permission.
User starts/stops recordings manually. Prior native/resource/short-caption limits
are retained; UI tests and icon proof do not establish Streamer recording success.

=== HISTORICAL REVISION 2 HANDOVER (previous hashes/state, retained verbatim) ===
'''
(ROOT/'CLAUDE_ATADASI_NAPLO_2.4.9.log').write_text(body+old,encoding='utf-8')
(QA/'core-unchanged.json').write_text(json.dumps(unchanged,indent=2),encoding='utf-8')
(ROOT/'.tools/native-verification/2.4.9/LATEST_REVISION.txt').write_text('Revision3 latest evidence: ../2.4.9-rev3/\n',encoding='utf-8')
print(json.dumps(dict(full_tests=package['full_tests'],revision=3,settings_unchanged=True,exe_sha256=next(iter(package['exe_hashes'].values())),zip_sha256=package['zip_sha256']),indent=2))
