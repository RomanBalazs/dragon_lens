"""D2: actual glyph masks isolate regrouping coverage loss and prefix-box fitting."""
from pathlib import Path
source=Path(__file__).with_name('diagnose_cover250.py').read_text(encoding='utf-8').split("backend=WindowsOCR(")[0]
exec(compile(source,str(Path(__file__).with_name('diagnose_cover250.py')),'exec'))
image,truth,merged=fixture(2)
font=QFont('Arial');font.setPixelSize(36);font.setWeight(QFont.Weight.Bold)
fm=QFontMetricsF(font)
def box(text,x,baseline):
    path=QPainterPath();path.addText(QPointF(x,baseline),font,text);return path.boundingRect().getRect()
separate=(OCRLine('MAYA:',box('MAYA:',90,60)),OCRLine('Keep the gate closed.',box('Keep the gate closed.',90+fm.horizontalAdvance('MAYA: '),60)),merged[1])
latest,latest_truth,latest_lines=fixture(2,dx=7)
latch=CaptionGeometry(separate,image.size)
for stamp in (0.,.1,.2,.3):latch.observe(latest_lines,image.size,stamp)
data=[measure(latest,latest_truth,latch.lines,'MAYA: Őrizd a kaput! Napkelte előtt visszatérünk.','group-count-change'),
      measure(image,truth,separate,'MAYA: Őrizd a kaput! Napkelte előtt visszatérünk.','prefix-separated-boxes'),
      measure(image,truth,merged,'MAYA: Őrizd a kaput! Napkelte előtt visszatérünk.','prefix-merged-boxes')]
(QA/'D2-grouping-before.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
print(json.dumps([dict(tag=r['tag'],exposed=r['exposed_original_pixels'],font_px=r['font_px'],target_lines=r['target_line_count']) for r in data],indent=2))
