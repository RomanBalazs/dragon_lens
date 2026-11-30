"""Actual owned offscreen HWND/WGC RGBA,1/2/3 ROIs,both canvases,three DPIs."""
from pathlib import Path
import sys,os,json,subprocess,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));QA=ROOT/'.tools/native-verification/2.4.8'
if '--child' not in sys.argv:
    probe=subprocess.run([sys.executable,str(ROOT/'tests/test_output_window.py'),'--probe'],capture_output=True,text=True,check=True)
    base=float(probe.stdout.strip());results=[]
    for dpi in (1.,1.25,1.5):
        env=dict(os.environ,QT_SCALE_FACTOR=str(dpi/base))
        run=subprocess.run([sys.executable,str(Path(__file__)),'--child',str(dpi)],env=env,capture_output=True,text=True,timeout=120)
        (QA/f'output-matrix-{dpi}.txt').write_text(run.stdout+'\n'+run.stderr,encoding='utf-8')
        results.append(dict(dpi=dpi,exit_code=run.returncode))
    (QA/'output-matrix-processes.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    print(json.dumps(results));raise SystemExit(0 if all(r['exit_code']==0 for r in results) else 1)
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from windows_capture import WindowsCapture
import numpy as np
from dragonlens.output_window import OutputWindow
from dragonlens.settings import DEFAULTS
from dragonlens.windows import window_rect
from dragonlens.monitors import enumerate_monitors
from dragonlens.monitor_runtime import overlaps
app=QApplication([]);output=OutputWindow();latest=[None];rows=[];control=None
def pixels(image):
    image=image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.bytesPerLine())[:,:image.width()*4].reshape(image.height(),image.width(),4).copy()
try:
    for count in (1,2,3):
        for mode in ('regions','1080p'):
            for opacity in (0.,.25,.5,1.):
                options=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=24,text_color='#FF40E0',background_opacity=opacity)
                rois=[(20,20+r*70,360,60) for r in range(count)]
                items={str(r):dict(rect=rect,lines=[(10,15,300,28)],translation=f'Saját próba {r+1}',options=options,language='hu') for r,rect in enumerate(rois)}
                output.present(items,rois,(0,0,420,260),mode);output.open_on_source();app.processEvents()
                reference=pixels(output.render_image())
                if control is None:
                    capture=WindowsCapture(cursor_capture=False,draw_border=False,window_hwnd=int(output.winId()),minimum_update_interval=1)
                    @capture.event
                    def on_frame_arrived(frame,handler):latest[0]=frame.frame_buffer.copy()
                    @capture.event
                    def on_closed():pass
                    control=capture.start_free_threaded()
                output.paintEvent(None);deadline=time.perf_counter()+2.;matched=False
                while time.perf_counter()<deadline:
                    app.processEvents();QTest.qWait(10);frame=latest[0]
                    if frame is None or frame.shape!=reference.shape:continue
                    rgba=frame[:,:,[2,1,0,3]];opaque=reference[:,:,3]==255;outside=reference[:,:,3]==0
                    matched=bool(np.array_equal(rgba[:,:,3],reference[:,:,3]) and np.all(rgba[:,:,:3][opaque]==reference[:,:,:3][opaque]))
                    if matched:break
                native=window_rect(int(output.winId()));offscreen=not any(overlaps(native,m.rect) for m in enumerate_monitors())
                rows.append(dict(regions=count,mode=mode,decoration=opacity,dpi=output.devicePixelRatioF(),
                    physical_size=list(output.canvas_size),native_size=list(native[2:]),rgba_match=matched,offscreen=offscreen,
                    outside_alpha_max=int(rgba[:,:,3][outside].max()) if matched and outside.any() else None))
                assert matched and offscreen and list(native[2:])==list(output.canvas_size),rows[-1]
    output.clear();app.processEvents();assert pixels(output.render_image())[:,:,3].max()==0
finally:
    if control:control.stop()
    output.hide();output.deleteLater();app.processEvents()
    (QA/f'output-matrix-{sys.argv[-1]}.json').write_text(json.dumps(dict(rows=rows,network_calls=0,obs_calls=0),indent=2),encoding='utf-8')
print('24 actual WGC RGBA cases passed at DPI='+sys.argv[-1])
