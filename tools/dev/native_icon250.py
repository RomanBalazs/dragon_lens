"""Read-only icon handle verification of this relocated frozen candidate."""
from pathlib import Path
script=Path(__file__).with_name('native_icon249rev3.py')
source=script.read_text(encoding='utf-8').replace('2.4.9-rev3','2.5.0').replace('2.4.9','2.5.0')
exec(compile(source,str(script),'exec'))
