"""D5: same renderer and removal masks; compare permitted source-envelope fitting."""
from pathlib import Path
source=Path(__file__).with_name('diagnose_cover250.py').read_text(encoding='utf-8').split('backend=WindowsOCR(')[0]
exec(compile(source,str(Path(__file__).with_name('diagnose_cover250.py')),'exec'))
image,truth,known=fixture(2)
text='MAYA: Tartsátok zárva a kaput! Napkelte előtt visszatérünk. Ne hagyjátok hátra a barátaitokat!'
data=[measure(image,truth,known,text,'fit-current-rows'),measure(image,truth,known,text,'fit-permitted-envelope',flow=True)]
(QA/'D5-fit-before.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
print(json.dumps([dict(tag=r['tag'],font_px=r['font_px'],exposed=r['exposed_original_pixels'],target_lines=r['target_line_count']) for r in data],indent=2))
