"""D1: bounded, actual OCR/layout/raster diagnosis; synthetic text, no HTTP/OBS."""
from pathlib import Path
import sys,json,copy,hashlib
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
QA=ROOT/'.tools/native-verification/2.5.0';OUT=QA/'diagnostic';OUT.mkdir(exist_ok=True)
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QImage,QPainter,QFont,QFontMetricsF,QFontDatabase,QPainterPath
from PIL import Image
import numpy as np
from dragonlens import overlay
from dragonlens.ocr import WindowsOCR,OCRLine
from dragonlens.region_analysis import subtitle_model,CaptionGeometry,effective_style,estimate_style
from dragonlens.settings import DEFAULTS
app=QApplication([])
for p in (ROOT/'dragonlens/assets').glob('*.ttf'):QFontDatabase.addApplicationFont(str(p))

def pixels(image):
    image=image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.width(),4).copy()

def fixture(count=2,speaker=True,dx=0):
    w,h=960,240;font=QFont('Arial');font.setPixelSize(36);font.setWeight(QFont.Weight.Bold)
    original=QImage(w,h,QImage.Format.Format_RGBA8888);original.fill('#111923')
    truth=QImage(w,h,QImage.Format.Format_RGBA8888);truth.fill(Qt.GlobalColor.transparent)
    p=QPainter(original);m=QPainter(truth);p.setRenderHint(QPainter.RenderHint.Antialiasing);m.setRenderHint(QPainter.RenderHint.Antialiasing)
    fm=QFontMetricsF(font);lines=[]
    texts=['Keep the gate closed.','We will return before sunrise.','Do not leave your friends behind.'][:count]
    for i,text in enumerate(texts):
        y=60+i*58;x=90+dx
        full=('MAYA: ' if speaker and i==0 else '')+text
        path=QPainterPath();path.addText(QPointF(x,y),font,full);m.fillPath(path,Qt.GlobalColor.white)
        if speaker and i==0:
            prefix=QPainterPath();prefix.addText(QPointF(x,y),font,'MAYA: ');p.fillPath(prefix,QColor('#3BB8FF'))
            x+=fm.horizontalAdvance('MAYA: ')
        body=QPainterPath();body.addText(QPointF(x,y),font,text);p.fillPath(body,Qt.GlobalColor.white)
        rect=path.boundingRect();lines.append(OCRLine(full,rect.getRect()))
    p.end();m.end();raw=pixels(original)
    return Image.fromarray(raw[:,:,:3]),pixels(truth)[:,:,3]>0,tuple(lines)

from PySide6.QtGui import QColor
layout_factory=overlay.QTextLayout;created=[]
def observed_layout(*args):
    layout=layout_factory(*args);created.append(layout);return layout
overlay.QTextLayout=observed_layout

def measure(image,truth,lines,text,tag,style=None,flow=False):
    created.clear();options=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=36,font_weight=700,outline_width_px=2,background_opacity=0.)
    if style:options.update(style)
    rect,options=subtitle_model((0,0,*image.size),lines,options)
    if flow and rect:
        boxes=options['_layout_boxes'];left=min(b[0] for b in boxes);top=min(b[1] for b in boxes)
        right=max(b[0]+b[2] for b in boxes);bottom=max(b[1]+b[3] for b in boxes)
        options['_layout_boxes']=[(left,top,right-left,bottom-top)]
    raster=QImage(*image.size,QImage.Format.Format_RGBA8888);raster.fill(Qt.GlobalColor.transparent)
    if rect:
        painter=QPainter(raster);painter.translate(*rect[:2]);overlay.draw_subtitle(painter,QRectF(0,0,*rect[2:]),text,options,'hu');painter.end()
    raw=pixels(raster);uncovered=int(np.count_nonzero(truth&(raw[:,:,3]!=255)))
    final=created[-1] if created else None
    ink=(raw[:,:,:3].min(axis=2)>180)&(raw[:,:,3]>180)
    y,x=np.where(ink)
    result=dict(tag=tag,line_count=len(lines),source_boxes=[list(line.rect if hasattr(line,'rect') else line) for line in lines],cover_rect=rect,
        source_glyph_pixels=int(truth.sum()),exposed_original_pixels=uncovered,font_px=final.font().pixelSize() if final else None,
        target_line_count=final.lineCount() if final else 0,ink_bounds=[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)] if len(x) else None)
    raster.save(str(OUT/(tag+'-overlay.png')));Image.fromarray(np.where(truth[:,:,None],255,0).astype('uint8').repeat(3,axis=2)).save(OUT/(tag+'-truth.png'))
    return result

backend=WindowsOCR(dict(source='en',preprocess=dict(grayscale=True,contrast=2.,scale=2)))
results=[]
try:
    for count in (1,2,3):
        image,truth,known=fixture(count);image.save(OUT/f'original-{count}.png')
        read=backend.read_result(image)
        for kind,text in (('short','MAYA: Várj!'),('long','MAYA: Tartsátok zárva a kaput! Napkelte előtt visszatérünk. Ne hagyjátok hátra a barátaitokat!')):
            tag=f'{count}-{kind}'
            data=measure(image,truth,read.lines,text,tag)
            data.update(ocr_speaker_present='MAYA' in read.text.upper(),ocr_lines=len(read.lines),ocr_text_hash=hashlib.sha256(read.text.encode()).hexdigest())
            results.append(data)
        # Correct independent input geometry isolates fitting from OCR.
        results.append(measure(image,truth,known,'MAYA: Őrizd a kaput! Napkelte előtt visszatérünk.',f'{count}-complete-geometry'))
    image,truth,known=fixture(2)
    # Same occurrence, same wording, different OCR grouping: two boxes -> three.
    first=known[0];prefix_width=QFontMetricsF(QFont('Arial',26)).horizontalAdvance('MAYA:')
    expanded=(OCRLine('MAYA:',(first.rect[0]-32,first.rect[1],prefix_width,first.rect[3])),*known)
    latch=CaptionGeometry(known,image.size);latch.observe(expanded,image.size,1.)
    results.append(measure(image,truth,latch.lines,'MAYA: Őrizd a kaput!', 'same-occurrence-grouping'))
finally:backend.close()
(QA/'diagnostic-before.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print(json.dumps([dict(tag=r['tag'],exposed=r['exposed_original_pixels'],font_px=r['font_px'],ocr_lines=r.get('ocr_lines'),speaker=r.get('ocr_speaker_present')) for r in results],indent=2))
