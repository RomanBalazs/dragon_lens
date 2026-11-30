"""Latency, useful timeline and physical RGBA renderer regression contracts."""
import copy,threading
import numpy as np
import pytest
from PIL import Image,ImageDraw
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QPainter
from PySide6.QtWidgets import QApplication
from dragonlens.region_analysis import subtitle_model,effective_style,crop_hash
from dragonlens.overlay import draw_subtitle
from dragonlens.streamer import SubtitleQueue
from dragonlens.stabilizer import comparison_key
from dragonlens.output_window import OutputWindow

@pytest.fixture
def qt():return QApplication.instance() or QApplication([])

def rgba(image):
    image=image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.bytesPerLine())[:,:image.width()*4].reshape(image.height(),image.width(),4).copy()

def raster(config,opacity=1.,**patch):
    options=dict(config['overlay'],font_family='Arial',font_size_px=24,background_opacity=opacity,**patch)
    rect,options=subtitle_model((0,0,500,180),[(45,40,300,38),(85,110,320,38)],options)
    image=QImage(500,180,QImage.Format.Format_ARGB32_Premultiplied);image.fill(Qt.GlobalColor.transparent)
    p=QPainter(image);p.translate(*rect[:2]);draw_subtitle(p,QRectF(0,0,*rect[2:]),'Őrizd a kaput! Tűrő próba.',options,'hu');p.end()
    return image,rect,options

@pytest.mark.parametrize('opacity',[0,.25,.5,1.])
def test_decoration_alpha_independent_of_original_removal_and_text(manager,qt,opacity):
    image,rect,options=raster(manager.get(),opacity)
    assert image.pixelColor(38,33).alpha()==round(opacity*255)
    assert image.pixelColor(42,37).alpha()==255
    assert image.pixelColor(0,0).alpha()==0 and image.pixelColor(100,95).alpha()==0
    assert any((rgba(image)[:,:,:3].min(axis=2)>180).flat)
    assert options['background_opacity']==opacity

@pytest.mark.parametrize('field,first,second',[
    ('font_family','Arial','Courier New'),('font_weight',400,800),('italic',False,True),
    ('font_size_px',14,24),('text_color','#FFFFFF','#FF4400'),('outline_color','#000000','#55FF00'),
    ('outline_width_px',0,4),('outline_enabled',False,True),('align','left','right'),
    ('background_color','#000000','#3322FF')])
def test_actual_style_fields_change_raster(manager,qt,field,first,second):
    c=manager.get();c['overlay'][field]=first;a=raster(c)[0]
    c['overlay'][field]=second;b=raster(c)[0]
    # font family and size are supplied explicitly by raster for repeatability.
    if field in ('font_family','font_size_px'):
        def render(value):
            rect,options=subtitle_model((0,0,500,180),[(45,40,400,90)],dict(c['overlay'],**{field:value}))
            image=QImage(*rect[2:],QImage.Format.Format_ARGB32_Premultiplied);image.fill(Qt.GlobalColor.transparent)
            p=QPainter(image);draw_subtitle(p,QRectF(0,0,*rect[2:]),'Árvíztűrő próba!',options,'hu');p.end();return image
        a,b=render(first),render(second)
    assert a!=b,field

def test_output_and_local_use_identical_geometry_and_pixels(manager,qt):
    config=manager.get();image,rect,options=raster(config,.5)
    output=OutputWindow();style=dict(config['overlay'],font_family='Arial',font_size_px=24,background_opacity=.5)
    item=dict(rect=(0,0,500,180),lines=[(45,40,300,38),(85,110,320,38)],options=style,
        translation='Őrizd a kaput! Tűrő próba.',language='hu')
    output.present({'one':item},[item['rect']],item['rect'],'regions')
    assert np.array_equal(rgba(output.render_image()),rgba(image))
    output.present({},[],None,'regions');assert not rgba(output.render_image())[:,:,3].any()
    output.hide();output.deleteLater()

def test_ratio_live_uses_original_glyph_height_manual_font_is_preserved(manager):
    config=manager.get();inferred={'_glyph_height':60.,'_confidence':.9,'font_size_px':36}
    config['style_size_ratio']=.4;assert effective_style(config,inferred)['font_size_px']==24
    config['style_size_ratio']=1.;assert effective_style(config,inferred)['font_size_px']==60
    config['style_manual_override']=True;assert effective_style(config,inferred)['font_size_px']==config['overlay']['font_size_px']

def test_jitter_does_not_merge_numbers_negations_speakers_or_short_lines():
    assert comparison_key('We should go now...')==comparison_key('We should go now.')
    for a,b in [('Go!','Go?'),('Gate 101 is closed.','Gate 102 is closed.'),('Do not open it.','Do open it.'),('Anna: stay here.','John: stay here.')]:assert comparison_key(a)!=comparison_key(b)

def test_low_contrast_motion_is_filtered_but_periodic_fallback_remains_required():
    a=Image.new('RGB',(500,180),'#152030');b=a.copy();ImageDraw.Draw(b).rectangle((3,3,15,15),fill='#192438')
    assert crop_hash(a)==crop_hash(b)
    ImageDraw.Draw(b).text((50,50),'101',fill='white');assert crop_hash(a)!=crop_hash(b)

def test_timeline_retains_useful_old_event_and_delays_clear():
    now=[1.];q=SubtitleQueue(lambda:now[0])
    first=dict(event_id=1,capture_ts=1.,end_ts=2.,translation='HU 1')
    second=dict(event_id=2,capture_ts=2.,end_ts=3.,translation='HU 2')
    q.submit_event('one',first,2000);q.submit_event('one',second,2000)
    now[0]=3.;q.drain(2000);assert q.visible['one']['translation']=='HU 1'
    now[0]=4.;q.drain(2000);assert q.visible['one']['translation']=='HU 2'
    now[0]=5.;q.drain(2000);assert not q.visible['one']['translation']
    now[0]=6.;q.submit_event('one',dict(first,translation='late old'),2000);q.drain(2000)
    assert not q.visible['one']['translation'] and q.expired==1

def test_timeline_is_bounded_and_epoch_reset_clears():
    q=SubtitleQueue(lambda:0.)
    for i in range(200):q.submit_event('one',dict(event_id=i,capture_ts=float(i),end_ts=i+1.,translation='x'),2000)
    assert len(q.events['one'])==64 and q.timeline_drops==136
    q.reset();assert not q.events and not q.visible

def test_one_slow_ocr_region_does_not_block_other_regions(manager,monkeypatch):
    import time
    from dragonlens import monitor_runtime as module
    from dragonlens.monitors import Monitor
    from dragonlens.ocr import OCRResult,OCRLine
    monitor=Monitor('fixture','Owned fixture','TEST',(0,0,900,600))
    monkeypatch.setattr(module,'enumerate_monitors',lambda:[monitor])
    monkeypatch.setattr(module,'enumerate_windows',lambda:[])
    frame=Image.new('RGB',(900,600));draw=ImageDraw.Draw(frame)
    for row in range(3):
        draw.rectangle((0,row*200,899,(row+1)*200-1),fill=(40+row*50,20,20))
        draw.text((15,row*200+25),'Independent region '+str(row),fill='white')
    class Camera:
        def __init__(self,*args):pass
        def grab(self):return frame
        def close(self):pass
    entered=threading.Event();release=threading.Event()
    class OCR:
        name='owned mock'
        def read_result(self,image):
            row=(image.getpixel((1,1))[0]-40)//50
            if row==0:entered.set();assert release.wait(5)
            text='Independent region '+str(row)
            return OCRResult(text,(OCRLine(text,(10,20,300,40)),))
    monkeypatch.setattr(module,'DesktopCapture',Camera)
    monkeypatch.setattr(module,'create_backend',lambda c:OCR())
    monkeypatch.setattr(module.TranslationService,'translate',lambda self,text,*args:('HU '+text,False))
    manager.update({'capture_mode':'monitor','poll_interval_sec':.1});manager.remember_monitors([monitor])
    for row in range(3):
        rid=manager.add_region(monitor.id);manager.change_region(monitor.id,rid,dict(x=0.,y=row/3,w=1.,h=1/3))
    runtime=module.DesktopRuntime(manager);runtime.start()
    try:
        assert entered.wait(3);deadline=time.perf_counter()+3
        while time.perf_counter()<deadline:
            states=runtime.snapshot()['regions']
            if all(states.get('fixture:'+str(i),{}).get('translation') for i in (2,3)):break
            time.sleep(.01)
        assert all(states.get('fixture:'+str(i),{}).get('translation') for i in (2,3))
        assert not states['fixture:1']['translation']
        assert len(runtime.frames)<=1
        deadline=time.perf_counter()+2
        while time.perf_counter()<deadline:
            states=runtime.snapshot()['regions']
            if all(states['fixture:'+str(i)]['inferred_style'] for i in (2,3)):break
            time.sleep(.01)
        for i in (2,3):
            current=states['fixture:'+str(i)]
            assert current['inferred_style']
            assert current['events'][-1]['inferred_style']==current['inferred_style']
    finally:release.set();runtime.shutdown()

def test_google_retry_after_is_honored_with_bounded_jitter_and_no_request_during_wait(monkeypatch):
    import requests
    from dragonlens import google_public as module
    from dragonlens.translation_errors import TranslationError
    now=[0.];calls=[]
    driver=module.PublicGoogle(clock=lambda:now[0],wait=lambda delay:now.__setitem__(0,now[0]+delay),jitter=lambda delay:.25)
    def fail(*args,**kwargs):
        calls.append(1);response=requests.Response();response.status_code=429;response.headers['Retry-After']='120'
        raise requests.HTTPError(response=response)
    monkeypatch.setattr(module.http_sessions,'get',fail)
    config={'backend':'google','source':'en','target':'hu'}
    with pytest.raises(TranslationError):driver.request('Owned fixture',config)
    assert driver.status()['remaining']==pytest.approx(120.25)
    with pytest.raises(TranslationError):driver.request('Owned fixture',config)
    assert len(calls)==1
