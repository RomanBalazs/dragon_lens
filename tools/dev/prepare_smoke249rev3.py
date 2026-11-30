"""Reuse isolated portable smoke preparation with revision3 paths."""
from pathlib import Path
source=Path(__file__).with_name('prepare_smoke249.py').read_text(encoding='utf-8')
source=source.replace("QA=ROOT/'.tools/native-verification/2.4.9'","QA=ROOT/'.tools/native-verification/2.4.9-rev3'")
source=source.replace("'frozen249-'","'frozen249rev3-'")
exec(compile(source,str(Path(__file__).with_name('prepare_smoke249.py')),'exec'))
