"""Owned local WGC/OCR background comparison. No HTTP, OBS or user capture.

Every condition uses the same deterministic source pixels except the native
caption backing. Results contain OWNED synthetic text for exact offline replay;
the public summary contains counts/digests only. No OCR confidence is fabricated.
"""
from pathlib import Path
import sys,time,json,hashlib,threading
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import Qt,QTimer,QPointF,QRectF
from PySide6.QtGui import QImage,QPainter
from PySide6.QtWidgets import QApplication,QWidget
from dragonlens.window_capture import WindowCapture
from dragonlens.windows import position_overlay,client_rect
from dragonlens.ocr import WindowsOCR
from dragonlens.region_analysis import crop_hash,estimate_style,subtitle_model
from dragonlens.overlay import OverlayWindow
from dragonlens.settings import DEFAULTS

OUT=ROOT/'.tools/native-verification/2.4.5';OUT.mkdir(parents=True,exist_ok=True)
W,H=960,180;FONT=ImageFont.truetype(str(ROOT/'dragonlens/assets/Inter.ttf'),32)
def caption(frame):
    if frame<4 or 64<=frame<70:return 0,''
    if frame<34:return 1,'Maya: We should use gate 101 now.'
    if frame<64:return 2,'Maya: We should use gate 102 now.\nDo not open the second door.'
    return (3,'Go!') if frame<75 else (4,'No!')
def frame_image(frame,back):
    yy,xx=np.mgrid[:H,:W];rng=np.random.default_rng(1200+frame)
    # Reproducible detailed moving scenery, bright/dark transitions and edges.
    light=35 if (frame//8)%2 else 145
    value=np.clip(light+30*np.sin((xx+frame*11)/19)+22*np.cos((yy-frame*3)/13)+rng.normal(0,9,(H,W)),0,225)
    rgb=np.stack((value*.82,value*.95,value),axis=2).astype('uint8')
    image=Image.fromarray(rgb);draw=ImageDraw.Draw(image)
    for x in range(-40,W,100):draw.line((x+frame*7%90,0,x+80+frame*7%90,H),fill=(90,120,145),width=2)
    eid,text=caption(frame);lines=[]
    if text:
        for i,line in enumerate(text.splitlines()):
            x,y=100,45+i*44;box=draw.textbbox((x,y),line,font=FONT,stroke_width=1)
            lines.append((box[0],box[1],box[2]-box[0],box[3]-box[1]))
        if back!='none':
            mask=Image.new('RGBA',image.size);p=ImageDraw.Draw(mask)
            for x,y,w,h in lines:p.rectangle((x-8,y-5,x+w+8,y+h+5),fill=(7,12,19,255 if back=='opaque' else 170))
            image=Image.alpha_composite(image.convert('RGBA'),mask).convert('RGB');draw=ImageDraw.Draw(image)
        for i,line in enumerate(text.splitlines()):
            x,y=100,45+i*44
            draw.text((x+2,y+2),line,font=FONT,fill=(0,0,0),stroke_width=1)
            draw.text((x,y),line,font=FONT,fill=(245,245,245),stroke_width=1,stroke_fill=(8,10,14))
            if line.startswith('Maya:'):draw.text((x,y),'Maya:',font=FONT,fill=(75,220,255),stroke_width=1,stroke_fill=(8,10,14))
    # Owned frame ID outside the text, excluded by OCR's natural line boxes.
    image.putpixel((0,0),(frame+1,1,1));return image,eid,text,lines

if __name__=='__main__':
    app=QApplication([]);shared={'request':None,'shown':None};lock=threading.Lock();done=threading.Event();rows=[]
    class Source(QWidget):
        def __init__(self):
            super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
            self.setWindowTitle('DragonLens owned background fixture 245');self.image=None
        def paintEvent(self,event):
            if self.image is not None:
                p=QPainter(self);p.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF());p.drawImage(QPointF(),self.image);p.end()
    source=Source();source.show();position_overlay(int(source.winId()),(30,30,W,H));overlay=OverlayWindow()
    capture=WindowCapture(int(source.winId()),.05);capture.start()
    def show():
        with lock:request=shared['request'];shared['request']=None
        if request:
            back,frame,decoration=request;image,eid,text,lines=frame_image(frame,back)
            source.image=QImage(image.tobytes('raw','RGBA'),W,H,QImage.Format.Format_RGBA8888).copy();source.repaint()
            rect=client_rect(int(source.winId()));bounds,options=subtitle_model(rect,lines,dict(DEFAULTS['overlay'],background_opacity=decoration))
            overlay.present_region({'translation':'Saját magyar próba' if text else ''},bounds,options,'hu')
            with lock:shared['shown']=(back,frame,decoration,time.perf_counter())
        if done.is_set():capture.close();overlay.hide();source.close();app.quit()
    timer=QTimer();timer.timeout.connect(show);timer.start(5)
    def worker():
        ocr=None;began=time.perf_counter();cpu=time.process_time()
        try:
            ocr=WindowsOCR({'source':'en','preprocess':DEFAULTS['preprocess']})
            for back in ('none','translucent','opaque'):
                for frame in range(80):
                    with lock:shared['request']=(back,frame,1.)
                    end=time.perf_counter()+3;image=None
                    while time.perf_counter()<end:
                        with lock:shown=shared['shown']
                        image,seq,stamp=capture.latest()
                        if shown and shown[:3]==(back,frame,1.) and image is not None and image.getpixel((0,0))==(frame+1,1,1):break
                        time.sleep(.005)
                    else:raise TimeoutError('Owned WGC frame did not arrive')
                    expected,eid,text,boxes=frame_image(frame,back)
                    started=time.perf_counter();result=ocr.read_result(image);finished=time.perf_counter()
                    style=estimate_style(image,result.lines,.6)
                    rows.append(dict(back=back,frame=frame,event_id=eid,source_ts=shown[3],capture_ts=stamp,
                        ocr_start=started,ocr_end=finished,exact=' '.join(result.text.split())==' '.join(text.split()),
                        false_blank=bool(text and not result.text.strip()),text=result.text,expected=text,
                        lines=[dict(text=line.text,rect=line.rect) for line in result.lines],expected_boxes=boxes,
                        raw_clean=image.tobytes()==expected.tobytes(),feature_hash=crop_hash(image).hex(),style=style))
                    if frame in (15,45):image.save(OUT/(back+'-raw-'+str(frame)+'.png'))
                    # Match the existing 75 ms minimum between OCR operations.
                    time.sleep(max(0,.1-(time.perf_counter()-started)))
            # Decoration feedback check on the exact same source at 0 and 100%.
            feedback=[]
            for decoration in (0.,1.):
                with lock:shared['request']=('none',15,decoration)
                end=time.perf_counter()+3
                while time.perf_counter()<end:
                    with lock:shown=shared['shown']
                    image,seq,stamp=capture.latest()
                    if shown and shown[:3]==('none',15,decoration) and image is not None and image.getpixel((0,0))==(16,1,1):
                        feedback.append(dict(decoration=decoration,clean=image.tobytes()==frame_image(15,'none')[0].tobytes()));break
                    time.sleep(.005)
            result=dict(backend=ocr.name,confidence_exposed=False,real_network_calls=0,obs_calls=0,
                cpu_sec=time.process_time()-cpu,wall_sec=time.perf_counter()-began,feedback=feedback,rows=rows)
            (OUT/'native-background-samples.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
            summary={back:dict(n=80,exact=sum(r['exact'] for r in rows if r['back']==back),
                false_blanks=sum(r['false_blank'] for r in rows if r['back']==back),clean=sum(r['raw_clean'] for r in rows if r['back']==back)) for back in ('none','translucent','opaque')}
            print(json.dumps(dict(summary=summary,feedback=feedback,cpu_sec=result['cpu_sec'],wall_sec=result['wall_sec'])),flush=True)
        except Exception:
            import traceback;traceback.print_exc()
        finally:
            if ocr:ocr.close()
            done.set()
    QTimer.singleShot(500,lambda:threading.Thread(target=worker,daemon=True).start())
    sys.exit(app.exec())
