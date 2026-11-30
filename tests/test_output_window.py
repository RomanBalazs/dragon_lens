"""Output HWND capture, physical geometry and the real Streamer button."""
import ctypes
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from dragonlens.streamer_output import OutputWindow


@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])


def pixels(image):
    from PySide6.QtGui import QImage
    image=image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.bytesPerLine())[:, :image.width()*4].reshape(image.height(),image.width(),4).copy()


def capture_client(hwnd,bitblt=False):
    """Print this test's own HWND into a top-down 32-bit DIB, with explicit stride."""
    user=ctypes.WinDLL('user32',use_last_error=True); gdi=ctypes.WinDLL('gdi32',use_last_error=True)
    user.GetClientRect.argtypes=[W.HWND,ctypes.POINTER(W.RECT)]
    user.GetDC.argtypes=[W.HWND]; user.GetDC.restype=W.HDC
    user.ReleaseDC.argtypes=[W.HWND,W.HDC]
    user.PrintWindow.argtypes=[W.HWND,W.HDC,W.UINT]
    gdi.CreateCompatibleDC.argtypes=[W.HDC]; gdi.CreateCompatibleDC.restype=W.HDC
    gdi.SelectObject.argtypes=[W.HDC,W.HGDIOBJ]; gdi.SelectObject.restype=W.HGDIOBJ
    gdi.DeleteObject.argtypes=[W.HGDIOBJ]; gdi.DeleteDC.argtypes=[W.HDC]
    gdi.BitBlt.argtypes=[W.HDC,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,W.HDC,ctypes.c_int,ctypes.c_int,W.DWORD]
    class Header(ctypes.Structure):
        _fields_=[('size',W.DWORD),('width',W.LONG),('height',W.LONG),('planes',W.WORD),('bits',W.WORD),
                  ('compression',W.DWORD),('size_image',W.DWORD),('xppm',W.LONG),('yppm',W.LONG),('used',W.DWORD),('important',W.DWORD)]
    gdi.CreateDIBSection.argtypes=[W.HDC,ctypes.POINTER(Header),W.UINT,ctypes.POINTER(ctypes.c_void_p),W.HANDLE,W.DWORD]
    gdi.CreateDIBSection.restype=W.HBITMAP
    rect=W.RECT(); assert user.GetClientRect(hwnd,ctypes.byref(rect))
    width,height=rect.right,rect.bottom
    dc=user.GetDC(hwnd); memory=gdi.CreateCompatibleDC(dc); bits=ctypes.c_void_p()
    bitmap=gdi.CreateDIBSection(dc,ctypes.byref(Header(40,width,-height,1,32,0,width*height*4)),0,ctypes.byref(bits),None,0)
    assert bitmap and bits.value
    previous=gdi.SelectObject(memory,bitmap)
    try:
        ctypes.memset(bits,0,width*height*4)
        assert (gdi.BitBlt(memory,0,0,width,height,dc,0,0,0x00CC0020) if bitblt else user.PrintWindow(hwnd,memory,3)),ctypes.get_last_error()
        bgra=np.ctypeslib.as_array(ctypes.cast(bits,ctypes.POINTER(ctypes.c_ubyte)),shape=(width*height*4,)).reshape(height,width,4).copy()
        return bgra[:,:,[2,1,0]],(width,height)
    finally:
        gdi.SelectObject(memory,previous); gdi.DeleteObject(bitmap); gdi.DeleteDC(memory); user.ReleaseDC(hwnd,dc)


@pytest.mark.parametrize('dpi',[1.,1.25,1.5])
@pytest.mark.parametrize('offscreen',[False,True])
def test_native_output_bitmap_flags_size_and_alpha(dpi,offscreen):
    env=dict(os.environ,QT_SCALE_FACTOR='1')
    probe=subprocess.run([sys.executable,__file__,'--probe'],cwd=ROOT,env=env,capture_output=True,text=True,timeout=30)
    assert probe.returncode==0,probe.stderr
    env['QT_SCALE_FACTOR']=str(dpi/float(probe.stdout.strip()))
    result=subprocess.run([sys.executable,__file__,'--bitmap']+(['--offscreen'] if offscreen else []),cwd=ROOT,env=env,capture_output=True,text=True,timeout=40)
    assert result.returncode==0,result.stdout+result.stderr
    line=next(s for s in result.stdout.splitlines() if s.startswith('OUTPUT_MEASUREMENT '))
    measured=json.loads(line.removeprefix('OUTPUT_MEASUREMENT ')); print(line,flush=True)
    assert measured['dpi']==pytest.approx(dpi)
    assert measured['layered'] and not measured['click_through']
    assert measured['native_size']==measured['canvas_size']==[641,117]
    assert measured['minimum_alpha']==0 and measured['empty_alpha']==0
    # GDI RGB equality was the old opaque transport contract. The replacement
    # WGC preserves alpha; verify opaque glyphs and exact native dimensions here.
    # Real OBS composed pixels are checked by tools/dev/verify_obs244.py.
    assert measured['opaque_pixels']>100
    assert measured['wgc_size']==[641,117]
    assert measured['wgc_opaque_match']>=.995 and measured['wgc_outside_alpha']==0
    assert measured['fixed_size'] and measured['size_after_resize']==[641,117]
    if offscreen:assert measured['offscreen']


@pytest.fixture
def main_window(manager,qt):
    from test_compact_ui import make_window
    manager.update({'ui_language':'hu','ui':{'mode':'streamer'}})
    window=make_window(manager); window.show(); qt.processEvents()
    yield window
    window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide()
    window.hide()
    if getattr(window,'output',None): window.output.hide()


def test_button_creates_missing_window_and_reports_success(main_window,qt):
    from PySide6.QtTest import QTest
    old=main_window.output; old.hide(); main_window.output=None
    QTest.mouseClick(main_window.output_button,Qt.MouseButton.LeftButton); qt.processEvents()
    assert isinstance(main_window.output,OutputWindow) and main_window.output.isVisible()
    assert main_window.capture_overlays['stream-output'] is main_window.output
    assert 'Kimeneti ablak megnyitva' in main_window.status.text()
    old.deleteLater()


def test_button_restores_hidden_minimized_and_existing_window(main_window,qt):
    from PySide6.QtTest import QTest
    output=main_window.output
    for state in ('hidden','minimized','offscreen','visible'):
        if state=='hidden': output.hide()
        elif state=='minimized': output.showMinimized()
        elif state=='offscreen': output.move(-50000,-50000)
        QTest.mouseClick(main_window.output_button,Qt.MouseButton.LeftButton); qt.processEvents()
        assert main_window.output is output and output.isVisible() and not output.isMinimized()
        assert 'Kimeneti ablak megnyitva' in main_window.status.text()
    assert sum(w is output for w in qt.topLevelWidgets())==1
    from dragonlens.windows import window_rect
    from dragonlens.monitors import enumerate_monitors
    from dragonlens.monitor_runtime import overlaps
    assert not any(overlaps(window_rect(int(output.winId())),m.rect) for m in enumerate_monitors())


def test_button_failure_is_visible_and_does_not_claim_success(main_window,qt,monkeypatch):
    def broken(*args,**kwargs): raise OSError(5,'Access denied by test')
    monkeypatch.setattr(main_window.output,'open_on_source',broken)
    main_window.open_output(); qt.processEvents()
    assert 'Access denied by test' in main_window.status.text()
    assert 'Kimeneti ablak megnyitva' not in main_window.status.text()


def test_external_move_and_resize_cannot_place_output_on_any_monitor(qt):
    from dragonlens.windows import _user32,window_rect
    from dragonlens.monitors import enumerate_monitors
    from dragonlens.monitor_runtime import overlaps
    window=OutputWindow();window.open_on_source();api=_user32()
    try:
        for x,y in ((20,20),(-1300,20),(500,300)):
            assert api.SetWindowPos(int(window.winId()),None,x,y,1200,500,0x0014)
            rect=window_rect(int(window.winId()))
            assert rect[2:]==window.canvas_size
            assert not any(overlaps(rect,m.rect) for m in enumerate_monitors())
    finally:window.hide();window.deleteLater()

def test_offscreen_output_does_not_participate_in_capture_hide_restore(qt):
    from dragonlens.windows import _user32
    window=OutputWindow(); window.open_on_source(); qt.processEvents()
    try:
        window.capture_hidden(True); qt.processEvents()
        assert not window.hidden_for_capture and _user32().IsWindowVisible(int(window.winId()))
        window.capture_hidden(False); qt.processEvents()
        assert not window.hidden_for_capture and window.isVisible() and _user32().IsWindowVisible(int(window.winId()))
        flags=int(_user32().GetWindowLongPtrW(int(window.winId()),-20))
        assert flags&0x80000 and not flags&0x20
    finally: window.hide(); window.deleteLater()


@pytest.mark.parametrize('dpi',[1.,1.25,1.5])
@pytest.mark.parametrize('size_mode',['regions','1080p'])
def test_saved_roi_maps_to_game_canvas_and_crops_full_output(dpi,size_mode,manager):
    from dragonlens import obs_ready as obs
    from test_obs_ready import GAME
    config=manager.get(); config.update(selected_window='game',window_sources={'game':dict(regions=[dict(id='1',active=True,x=.1,y=.72,w=.8,h=.18)])})
    config['streamer']['output_size']=size_mode
    game=obs.CaptureTarget(GAME.hwnd,GAME.pid,GAME.process,GAME.selector,(70,110,round(1280*dpi),round(720*dpi)))
    roi=obs.subtitle_rect(config,game)
    expected=(round(.1*game.rect[2]),round(.72*game.rect[3]),round(.9*game.rect[2])-round(.1*game.rect[2]),round(.9*game.rect[3])-round(.72*game.rect[3]))
    assert roi==expected
    output_size=(1920,1080) if size_mode=='1080p' else roi[2:]
    output=obs.CaptureTarget(222,12,'DragonLens.exe','output',(0,0,*output_size))
    plan=dict(width=1920,height=1200,output_rect=obs.output_rect(config,game),subtitle_rect=roi,output_size=size_mode)
    rectangle,crop=obs.overlay_transform(plan,game,output)
    factor=1920/game.rect[2]; gy=(1200-game.rect[3]*factor)/2
    if size_mode=='1080p':
        # At 100%, y=.72 is source pixel 518; mapping that exact raster pixel
        # to 1080 gives 777. Crop the rendered buffer, not a separately rounded ROI.
        assert crop==dict(cropLeft=192,cropTop=777 if dpi==1. else 778,cropRight=192,cropBottom=108)
        # Placement follows the exact rounded raster crop once; no second
        # fractional source-to-raster rounding/independent x/y stretch.
        assert rectangle==pytest.approx((crop['cropLeft'],gy+crop['cropTop'],1920-crop['cropLeft']-crop['cropRight'],1080-crop['cropTop']-crop['cropBottom']))
    else:
        assert rectangle==pytest.approx((expected[0]*factor,gy+expected[1]*factor,expected[2]*factor,expected[3]*factor))
        assert crop==dict(cropLeft=0,cropTop=0,cropRight=0,cropBottom=0)


def test_setup_places_nested_overlay_at_canvas_origin_without_touching_old_scenes():
    from dragonlens import obs_ready as obs
    from test_obs_ready import GAME,OUTPUT,FakeOBS,plan
    client=FakeOBS(); session=obs.SetupSession(client)
    session.execute(plan(),GAME,OUTPUT)
    inputs=[d for k,d in client.calls if k=='CreateInput']
    assert inputs[0]['inputSettings']['method']==2 and inputs[1]['inputSettings']['method']==2
    nested=next(d for k,d in client.calls if k=='SetSceneItemTransform' and d['sceneName']==obs.GAME_SCENE and d['sceneItemId']==3)
    transform=nested['sceneItemTransform']
    assert (transform['positionX'],transform['positionY'],transform['scaleX'],transform['scaleY'])==(0,0,1,1)
    assert transform['boundsType']=='OBS_BOUNDS_NONE'
    assert not any(d.get('sceneName')=='Original Scene' for k,d in client.calls if k=='SetSceneItemTransform')
    session.undo(); assert client.collection=='Original' and client.scene=='Original Scene'


@pytest.mark.parametrize('language,expected',[('hu','Kimeneti ablak megnyitva'),('en','Output window opened'),('de','Output window opened')])
def test_output_status_follows_program_language(main_window,qt,language,expected):
    main_window.tr.set_language(language); main_window.open_output(); qt.processEvents()
    assert expected in main_window.status.text()


def test_changed_saved_region_is_applied_only_to_a_new_collection(manager):
    from dragonlens import obs_ready as obs
    from test_obs_ready import GAME,OUTPUT,FakeOBS,plan
    config=manager.get(); config.update(selected_window='game',window_sources={'game':dict(regions=[dict(id='1',active=True,x=.1,y=.8,w=.8,h=.1)])})
    client=FakeOBS()
    placements=[]
    for top in (.8,.6):
        config['window_sources']['game']['regions'][0]['y']=top
        current=plan(name=obs.collection_name('streaming',client.names))
        roi=obs.subtitle_rect(config,GAME);current.update(output_rect=roi,subtitle_rect=roi,output_size='regions')
        output=obs.CaptureTarget(OUTPUT.hwnd,OUTPUT.pid,OUTPUT.process,OUTPUT.selector,(0,0,*roi[2:]))
        client.capture_sizes[obs.OUTPUT_INPUT]=roi[2:]
        session=obs.SetupSession(client); start=len(client.calls); session.execute(current,GAME,output)
        placements.append(next(d['sceneItemTransform']['positionY'] for k,d in client.calls[start:] if k=='SetSceneItemTransform' and d['sceneName']==obs.OVERLAY_SCENE))
        session.undo()
    assert placements==[864,648]
    assert client.names==['Original','DragonLens – Stream','DragonLens – Stream 2']


def measure_bitmap():
    from dragonlens.settings import DEFAULTS
    from dragonlens.windows import _user32
    window=OutputWindow(); style=dict(DEFAULTS['overlay'])
    item=dict(rect=(100,200,641,117),translation='READABLE Magyar felirat 012345',options=style,language='hu',token=1)
    window.present({'one':item},[item['rect']],(0,0,1000,700),'regions')
    if '--offscreen' in sys.argv:window.open_on_source()
    else:window.showNormal(); window.raise_()
    app.processEvents();window.repaint()
    expected=window.render_image() if hasattr(window,'render_image') else window.grab().toImage()
    native,size=capture_client(int(window.winId())); reference=pixels(expected)
    matching=float(np.all(native==reference[:,:,:3],axis=2).mean()) if list(size)==[reference.shape[1],reference.shape[0]] else 0.
    copied,copied_size=capture_client(int(window.winId()),bitblt=True)
    bitblt_matching=float(np.all(copied==reference[:,:,:3],axis=2).mean()) if list(copied_size)==[reference.shape[1],reference.shape[0]] else 0.
    fixed_size=window.minimumSize()==window.maximumSize()
    window.resize(2000,1000); app.processEvents()
    _,size_after_resize=capture_client(int(window.winId()))
    exstyle=int(_user32().GetWindowLongPtrW(int(window.winId()),-20))
    import time
    from windows_capture import WindowsCapture
    from PySide6.QtTest import QTest
    frames=[]
    capture=WindowsCapture(cursor_capture=False,draw_border=False,window_hwnd=int(window.winId()),minimum_update_interval=1)
    @capture.event
    def on_frame_arrived(frame,control):frames.append(frame.frame_buffer.copy())
    @capture.event
    def on_closed():pass
    control=capture.start_free_threaded()
    try:
        deadline=time.perf_counter()+5
        while not frames and time.perf_counter()<deadline:app.processEvents();QTest.qWait(10)
        assert frames,'No native WGC frame from the owned RGBA output'
        frame=frames[-1][:,:,[2,1,0,3]]
        assert frame.shape==reference.shape
        opaque=reference[:,:,3]==255;outside=reference[:,:,3]==0
        wgc_match=float(np.all(frame[:,:,:3][opaque]==reference[:,:,:3][opaque],axis=1).mean())
        outside_alpha=int(frame[:,:,3][outside].max())
    finally:control.stop()
    window.present({},[],None,'regions'); window.repaint(); app.processEvents()
    empty=window.render_image() if hasattr(window,'render_image') else window.grab().toImage()
    result=dict(dpi=window.devicePixelRatioF(),canvas_size=list(item['rect'][2:]),native_size=size,
                layered=bool(exstyle&0x80000),click_through=bool(exstyle&0x20),
                minimum_alpha=int(reference[:,:,3].min()),empty_alpha=int(pixels(empty)[:,:,3].min()),matching_pixels=matching,bitblt_matching_pixels=bitblt_matching,
                opaque_pixels=int((reference[:,:,3]==255).sum()),
                wgc_size=[frame.shape[1],frame.shape[0]],wgc_opaque_match=wgc_match,wgc_outside_alpha=outside_alpha,
                fixed_size=fixed_size,size_after_resize=size_after_resize)
    from dragonlens.windows import window_rect
    from dragonlens.monitors import enumerate_monitors
    from dragonlens.monitor_runtime import overlaps
    result['offscreen']=not any(overlaps(window_rect(int(window.winId())),m.rect) for m in enumerate_monitors())
    window.hide(); window.deleteLater()
    return result


if __name__=='__main__':
    app=QApplication([])
    if '--probe' in sys.argv: print(app.primaryScreen().devicePixelRatio())
    elif '--bitmap' in sys.argv: print('OUTPUT_MEASUREMENT '+json.dumps(measure_bitmap()),flush=True)
