"""User-started offline OBS acceptance fixture; no OBS connection or providers.

English source and known Hungarian output are synthetic TEST DATA, bypass OCR
and translation intentionally. This verifies transport/scheduling, not OCR.
"""
from pathlib import Path
import sys,time,argparse
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QPainter,QColor,QFont
from dragonlens.output_window import OutputWindow
from dragonlens.settings import DEFAULTS
from dragonlens.streamer import SubtitleQueue
from dragonlens.windows import position_overlay

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--latency-ms',type=int,choices=(0,2000),default=2000)
    parser.add_argument('--regions',type=int,choices=(1,2,3),default=1)
    parser.add_argument('--seconds',type=int,default=45)
    parser.add_argument('--timing',action='store_true',help='Owned20-on/20-clear marker corpus,not real OCR/provider data')
    parser.add_argument('--obs248',action='store_true',help='Reuse the1280x960/three-ROI geometry fixture selection')
    args=parser.parse_args();app=QApplication([]);began=time.perf_counter();current=['']*args.regions;marker=[0xD000];timing_started=[not args.timing]
    source_size=(1280,960) if args.obs248 else (960,480)
    rois=[(150,700,980,120),(40,360,500,120),(700,80,500,100)] if args.obs248 else [(20,30+r*140,920,110) for r in range(args.regions)]
    def tag(painter,x,y,code):
        for bit in range(16):painter.fillRect(QRectF(x+bit*8,y,8,8),QColor('white' if code&(1<<bit) else 'black'))
    class Source(QWidget):
        def keyPressEvent(self,event):
            if args.timing and event.key()==Qt.Key.Key_Space and not timing_started[0]:start_timing();event.accept()
            else:super().keyPressEvent(event)
        def paintEvent(self,event):
            painter=QPainter(self);painter.scale(1/self.devicePixelRatioF(),1/self.devicePixelRatioF());painter.fillRect(QRectF(0,0,*source_size),QColor('#132030'))
            painter.setPen(QColor('white'));font=QFont('Arial');font.setPixelSize(28);painter.setFont(font)
            for row,item in enumerate(current):
                painter.drawText(QRectF(*rois[row]),Qt.AlignmentFlag.AlignCenter,item)
            if args.timing:
                tag(painter,20,20,marker[0]);painter.drawText(QRectF(200,0,740,20),('SPACE: start after recording is running' if not timing_started[0] else 'SOURCE '+str(marker[0])+' · '+str(round((time.perf_counter()-began)*1000))+' ms'))
            painter.end()
    source=Source();source.setWindowTitle('DragonLens owned248 physical1280x960' if args.obs248 else 'DragonLens owned offline acceptance fixture 247')
    source.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
    source.show();position_overlay(int(source.winId()),(20,20,*source_size));output=OutputWindow();queue=SubtitleQueue()
    prior=[None];counter=[0];events={};bounds=(0,0,*source_size)
    style=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=28,background_opacity=1.)
    if args.timing:
        original_render=output.render_image
        def render_with_marker():
            image=original_render();visible=queue.visible.get('0',{})
            if visible.get('translation'):
                painter=QPainter(image);tag(painter,8,8,visible['_test_code']);painter.end()
            return image
        output.render_image=render_with_marker
    def tick():
        if not timing_started[0]:
            output.present({},rois,bounds,'regions');return
        now=time.perf_counter();step=int((now-began)/.7)
        if step!=prior[0]:
            prior[0]=step;counter[0]+=1;blank=(step%2==1 or step>=40) if args.timing else step%5==4
            marker[0]=0xD000|((step//2+1)<<1)|(not blank)
            for row in range(args.regions):
                key=str(row);rect=rois[row]
                if key in events:events[key]['end_ts']=now;queue.submit_event(key,events[key],args.latency_ms)
                current[row]='' if blank else f'TEST {step:03d}/{row+1}: Keep gate {100+step} closed. Do not open!'
                item=dict(event_id=counter[0],epoch=1,routing_generation=0,capture_ts=now,end_ts=None,
                    translation='' if blank else f'PRÓBA {step:03d}/{row+1}: A(z) {100+step}. kapu maradjon zárva. Ne nyisd ki!',
                    rect=rect,options=style,language='hu',source_bounds=bounds,_test_code=marker[0],token=(counter[0],marker[0]))
                events[key]=item;queue.submit_event(key,item,args.latency_ms)
            source.update()
        queue.drain(args.latency_ms)
        output.present(queue.visible,rois,bounds,'regions')
    timer=QTimer();timer.timeout.connect(tick);timer.start(5);tick();output.open_on_source()
    def finish():timer.stop();output.hide();output.deleteLater();source.close();app.quit()
    seconds=32+args.latency_ms/1000 if args.timing else max(3,min(args.seconds,300))
    def start_timing():
        nonlocal began
        began=time.perf_counter();timing_started[0]=True
        print('TIMING STARTED:20 onset and20 clear;known Hungarian test data,OCR/provider bypassed',flush=True)
        QTimer.singleShot(round(seconds*1000),finish)
    if not args.timing:QTimer.singleShot(round(seconds*1000),finish)
    print('OFFLINE fixture: no OCR/provider/OBS; source and output titles are test-only. L='+str(args.latency_ms),flush=True)
    try:return app.exec()
    finally:
        timer.stop()
        from shiboken6 import isValid
        if isValid(output):output.hide();output.deleteLater()
if __name__=='__main__':raise SystemExit(main())
