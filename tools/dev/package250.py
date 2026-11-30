"""Reuse established portable verification; version250 evidence stays separate."""
from pathlib import Path
import hashlib
from verify_icon249rev3 import embedded_icon
ROOT=Path(__file__).resolve().parents[2]
icon_report=embedded_icon(ROOT/'release/DragonLens-Desktop/DragonLens.exe',ROOT/'dragonlens/assets/dragonlens.ico')
for asset in ('avatar.png','dragonlens.ico'):
    assert hashlib.sha256((ROOT/'dragonlens/assets'/asset).read_bytes()).digest()==hashlib.sha256((ROOT/'release/DragonLens-Desktop/_internal/dragonlens/assets'/asset).read_bytes()).digest()
for folder in ('assets','locales'):
    original=ROOT/'.tools/native-verification/2.5.0/baseline-src/dragonlens'/folder
    for asset in original.rglob('*'):
        if asset.is_file():assert asset.read_bytes()==(ROOT/'dragonlens'/folder/asset.relative_to(original)).read_bytes()
icon_report['packaged_png_and_ico_match_source']=True
source=Path(__file__).with_name('package249.py').read_text(encoding='utf-8')
source=source.replace('2.4.9','2.5.0').replace("modules=['output_window'","modules=['main','region_analysis','output_window'")
source=source.replace('baseline_tests=469','baseline_tests=530')
source=source.replace('excluded_present=excluded)','excluded_present=excluded,embedded_icon=icon_report)')
start=source.index("(release/'CANDIDATE.txt').write_text(");end=source.index('zip_path=',start)
candidate='''DragonLens 2.5.0 - PUBLIC BETA CANDIDATE / TESZTJELOLT
Not a stable release. Targeted original-glyph cover, prefix and text-fit repair.
Synthetic local fixtures and mock HTTP measure local behavior only.
Manual final User overlay and real OBS gameplay/multiline/speaker recording,
paired onset/clear timing (+/-100ms goal) and audio acceptance remain PENDING.
No live OBS connection or external provider measurement in this hotfix.
Local matched mock-HTTP benchmark missed the <=10% regression target in some metrics.
Incomplete first OCR can leave unread original content visible; no whole-ROI mask.
Configured manual font/ratio retained; unfit text leaves the original visible.
Keep the matching _internal beside DragonLens.exe. No Python installation needed.
'''
source=source[:start]+"(release/'CANDIDATE.txt').write_text("+repr(candidate)+",encoding='utf-8')\n"+source[end:]
exec(compile(source,str(Path(__file__).with_name('package249.py')),'exec'))
