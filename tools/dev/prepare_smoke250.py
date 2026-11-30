"""Reuse isolated portable smoke setup with this candidate's verified manifest."""
from pathlib import Path
script=Path(__file__).with_name('prepare_smoke249.py')
source=script.read_text(encoding='utf-8').replace('2.4.9','2.5.0').replace('frozen249-','frozen250-')
exec(compile(source,str(script),'exec'))
