"""Bounded OWNED offscreen layered-HWND/WGC feasibility test, no OBS/network.

No desktop screenshot, no user source, no show-on-monitor fallback. Four timed
observations and a 3 s hard stop; all fixture handles/threads closed afterward.
"""
from pathlib import Path
import sys,time,json,ctypes
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer,Qt
from PySide6.QtGui import QImage,QColor
from dragonlens.output_window import OutputWindow
from dragonlens.windows import _user32,window_rect
from dragonlens.window_capture import WindowCapture
app=QApplication([]);window=OutputWindow();api=_user32();hwnd=int(window.winId())
vx,vy,vw,vh=(api.GetSystemMetrics(i) for i in (76,77,78,79));target=(vx+vw+64,vy,641,117)
capture=None;rows=[];started=time.perf_counter();expected={}
def paint(phase):
    image=QImage(641,117,QImage.Format.Format_ARGB32_Premultiplied);image.fill(Qt.GlobalColor.transparent)
    colour=QColor('#E83B69' if phase==1 else '#42D991')
    for y in range(20,80):
        for x in range(30,580):image.setPixelColor(x,y,colour)
    window.surface.present(hwnd,image);expected[phase]=colour.getRgb()[:3]
def sample(phase):
    image,seq,stamp=capture.latest()
    rows.append(dict(phase=phase,sequence=seq,frame_age_ms=(time.perf_counter()-stamp)*1000 if stamp else None,
        native_rect=window_rect(hwnd),is_visible=bool(api.IsWindowVisible(hwnd)),
        image_size=image.size if image else None,pixel=image.getpixel((100,40)) if image else None,
        exact=bool(image and image.size==(641,117) and image.getpixel((100,40))==expected[phase])))
def finish():
    if capture:capture.close()
    api.ShowWindow(hwnd,0);window.hide();window.deleteLater()
    passed=len(rows)==4 and all(r['exact'] and r['native_rect'][0]>=vx+vw for r in rows) and rows[-1]['sequence']>rows[0]['sequence']
    result=dict(passed=passed,virtual_bounds=(vx,vy,vw,vh),target=target,rows=rows,
        method='atomic native SetWindowPos(SHOWWINDOW), layered RGBA, own HWND WGC',
        obs_verified=False,real_network_calls=0,wall_sec=time.perf_counter()-started)
    out=ROOT/'.tools/native-verification/2.4.6/offscreen-feasibility.json';out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True);app.quit()
try:
    assert api.SetWindowPos(hwnd,None,*target,0x0054),ctypes.get_last_error()
    paint(1);capture=WindowCapture(hwnd,.05);capture.start()
    QTimer.singleShot(400,lambda:sample(1));QTimer.singleShot(700,lambda:sample(1))
    QTimer.singleShot(900,lambda:paint(2));QTimer.singleShot(1300,lambda:sample(2));QTimer.singleShot(1700,lambda:sample(2))
    QTimer.singleShot(2100,finish);QTimer.singleShot(3000,app.quit)
    app.exec()
finally:
    if capture:capture.close()
    api.ShowWindow(hwnd,0)
