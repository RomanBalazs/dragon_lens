"""Reuse established249 package checks, with separate rev3 evidence and icon proof."""
from pathlib import Path
import hashlib
from verify_icon249rev3 import embedded_icon
ROOT=Path(__file__).resolve().parents[2]
icon_report=embedded_icon(ROOT/'release/DragonLens-Desktop/DragonLens.exe',ROOT/'dragonlens/assets/dragonlens.ico')
for asset in ('avatar.png','dragonlens.ico'):
    assert hashlib.sha256((ROOT/'dragonlens/assets'/asset).read_bytes()).digest()==hashlib.sha256((ROOT/'release/DragonLens-Desktop/_internal/dragonlens/assets'/asset).read_bytes()).digest()
icon_report['packaged_png_and_ico_match_source']=True
source=(Path(__file__).with_name('package249.py')).read_text(encoding='utf-8')
source=source.replace("QA=ROOT/'.tools/native-verification/2.4.9'","QA=ROOT/'.tools/native-verification/2.4.9-rev3'")
source=source.replace("modules=['output_window'","modules=['main','output_window'")
source=source.replace('baseline_tests=469','baseline_tests=501,original_baseline_tests=469,revision=3')
source=source.replace('excluded_present=excluded)','excluded_present=excluded,embedded_icon=icon_report)')
start=source.index("(release/'CANDIDATE.txt').write_text(")
end=source.index("zip_path=",start)
candidate='''DragonLens 2.4.9 Revision 3 - PORTABLE TESZTJELOLT / TEST CANDIDATE
Not a stable release. Revision3 changes: warnings and approved dragon/flask icon.
Revision2 offline pipeline and OBS transform findings are inherited, not rerun live.
No new live OBS connection or external provider test in this revision.
Full OBS program recording, L0/L2000 onset/clear timing, <=2px alignment,
actual gameplay/audio and live translator latency acceptance remain PENDING.
Keep _internal beside DragonLens.exe. No separate Python installation needed.
'''
source=source[:start]+"(release/'CANDIDATE.txt').write_text("+repr(candidate)+",encoding='utf-8')\n"+source[end:]
exec(compile(source,str(Path(__file__).with_name('package249.py')),'exec'))
