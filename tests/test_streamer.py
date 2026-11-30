import json
from types import SimpleNamespace
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QColor
from PySide6.QtWidgets import QApplication
from dragonlens.streamer import SubtitleQueue,render_delay_parts
from dragonlens.streamer_output import OutputWindow,ObsHelpDialog,union_rect
from dragonlens.settings import Settings
from dragonlens.i18n import I18n
from test_compact_ui import make_window


@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])


@pytest.mark.parametrize('latency',[0,5000])
def test_latency_boundaries_and_saved_mode(manager,latency):
    assert manager.get()['ui']['mode']=='user'
    manager.update({'ui':{'mode':'streamer'},'streamer':{'target_latency_ms':latency}})
    manager.save()
    loaded=Settings(manager.home)
    assert loaded.get()['ui']['mode']=='streamer'
    assert loaded.get()['streamer']['target_latency_ms']==latency


@pytest.mark.parametrize('invalid',[-1,5001,True,None,'2000',float('nan'),2.5])
def test_invalid_latency_recovers_without_discarding_regions(manager,invalid):
    manager.update({'streamer':{'target_latency_ms':invalid}})
    assert manager.get()['streamer']['target_latency_ms']==2000


def test_deadline_and_latest_only_per_region():
    now=[10.]; q=SubtitleQueue(lambda:now[0])
    q.submit('1',1,10.,{'translation':'old'},2000)
    q.submit('2',1,10.,{'translation':'other'},2000)
    now[0]=11.
    q.submit('1',2,11.,{'translation':'new'},2000)
    assert len(q.pending)==2
    now[0]=11.999; assert not q.drain(2000)
    now[0]=12.; assert q.drain(2000)
    assert list(q.visible)==['2'] and q.visible['2']['translation']=='other'
    now[0]=13.; assert q.drain(2000) and q.visible['1']['translation']=='new'


def test_processing_supersedes_pending_and_empty_is_delayed():
    now=[1.]; q=SubtitleQueue(lambda:now[0])
    q.submit('1',1,1.,{'translation':'old'},2000)
    now[0]=2.; q.submit('1',2,2.,{'translation':''},2000)
    now[0]=3.; q.drain(2000); assert not q.visible
    now[0]=3.5; q.submit('1',3,2.,{'translation':'new'},2000)
    now[0]=4.; q.drain(2000); assert q.visible['1']['translation']=='new'
    now[0]=5.; q.submit('1',4,5.,{'translation':''},2000)
    now[0]=6.9; q.drain(2000); assert q.visible['1']['translation']=='new'
    now[0]=7.; q.drain(2000); assert not q.visible['1']['translation']


def test_overrun_immediate_and_recommendation():
    q=SubtitleQueue(lambda:10.)
    q.submit('1',1,7.,{'translation':'late'},2000)
    assert q.drain(2000) and q.late_ms==1000 and q.recommendation_ms==3300
    q.drain(5000); assert q.late_ms==0
    assert not q.submit('1',1,7.,{'translation':'late'},2000)
    q.retain([]); assert not q.visible and not q.pending
    q.reset(); assert q.late_ms==0


def test_output_cover_is_opaque_inside_roi_only(manager,qt):
    output=OutputWindow(); style=manager.get()['overlay']
    item=dict(rect=(100,80,400,100),translation='Magyar felirat',options=dict(style,background_opacity=.1),language='hu',token=1)
    output.present({'1':item},[item['rect']],(0,0,800,400),'1080p')
    image=output.render_image()
    assert output.canvas_size==(1920,1080)
    assert image.pixelColor(0,0).alpha()==0
    # Source ROI maps to x=240..1200, y=216..486 in the fixed canvas.
    assert image.pixelColor(245,220).alpha()==0
    import numpy as np
    raster=image.convertToFormat(QImage.Format.Format_RGBA8888)
    assert np.frombuffer(raster.bits(),np.uint8)[3::4].max()>0
    output.present({'1':item},[item['rect']],None,'regions')
    assert output.canvas_size==(400,100)
    assert output.render_image().pixelColor(1,1).alpha()==0
    output.hide(); output.deleteLater()


def test_tabs_share_controls_and_streamer_never_presents_local_overlay(manager,qt,monkeypatch):
    window=make_window(manager); window.show(); qt.processEvents()
    try:
        assert window.mode_tabs.currentIndex()==0 and not window.stream_controls.isVisible()
        window.mode_tabs.setCurrentIndex(1); qt.processEvents()
        window.target.setCurrentIndex(window.target.findData('de'))
        window.provider.setCurrentIndex(window.provider.findData('auto'))
        window.latency_slider.setValue(5000)
        assert manager.get()['target_language']=='de' and manager.get()['translate_backend']=='auto'
        assert manager.get()['streamer']['target_latency_ms']==5000
        state=window.runtime.snapshot(); state.update(running=True,epoch=1)
        state['regions']={'test':dict(id='1',monitor='x',online=True,rect=(10,10,300,100),generation=1,
            translation='Sofort',ocr_text='Now',capture_ts=__import__('time').monotonic(),inferred_style=None,
            frame_count=2,timings={},ocr_engine='fixture',latency_ms=100,lines=((10,20,260,40),))}
        # Observe production local overlay call separately from its native geometry.
        calls=[]
        from dragonlens.overlay import OverlayWindow
        monkeypatch.setattr(OverlayWindow,'present_region',lambda self,s,*args:calls.append(s.get('translation')))
        window.tick()
        assert 'Sofort' not in calls and window.stream_queue.events and not window.stream_queue.visible['test']['translation']
        window.obs_delay_confirmed(5000)
        state['status']='running'; state['regions']['test'].update(generation=2,translation='Spät',latency_ms=6000,capture_ts=__import__('time').monotonic()-6)
        window.tick()
        assert window.stream_queue.visible['test']['translation']=='Spät'
        assert window.tr('stream.overrun',ms=window.stream_queue.late_ms) in window.status.text()
        window.mode_tabs.setCurrentIndex(0)
        assert manager.get()['target_language']=='de' and manager.get()['translate_backend']=='auto'
        assert not window.output.isVisible() and not window.stream_queue.pending
    finally:
        window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide()
        window.output.hide()


def test_obs_copy_is_explicit_and_delay_filters_sum(manager,qt):
    dialog=ObsHelpDialog(I18n('hu'),2000,'regions')
    assert 'DragonLens Output' in dialog.config_text() and '500 + 500 + 500 + 500 ms' in dialog.config_text()
    assert render_delay_parts(0)==[] and sum(render_delay_parts(5000))==5000
    assert max(render_delay_parts(1234))<=500
    assert union_rect([(10,10,20,20),(50,50,10,10)])==(10,10,50,50)


def test_processing_p95_uses_measured_details_not_ui_queue_age():
    queue=SubtitleQueue(lambda:100.)
    queue.submit('1',1,90.,dict(translation='HU',processing_ms=750.),2000)
    assert queue.processing_p95_ms==750 and queue.recommendation_ms==1050
    # The actual presentation can still be late, independently of provider p95.
    assert queue.late_ms==8000
    for i in range(19): queue.submit('1',i+2,99.,dict(translation='HU',processing_ms=2100.),2000)
    assert queue.processing_p95_ms==2100 and queue.recommendation_ms==2400
    queue.reset(); assert queue.processing_p95_ms is None and queue.recommendation_ms is None


@pytest.mark.parametrize('manual',[False,True])
def test_output_opaque_cover_and_effective_text_outline_colours(manager,qt,manual):
    from dragonlens.region_analysis import effective_style
    config=manager.get(); config['style_manual_override']=manual
    config['overlay'].update(text_color='#FF0000',outline_color='#0000FF',font_size_px=64,outline_width_px=4,outline_enabled=True)
    inferred=dict(text_color='#00FF00',outline_color='#FF00FF',font_size_px=64,outline_width_px=4,outline_enabled=True)
    style=effective_style(config,inferred)
    output=OutputWindow(); item=dict(rect=(0,0,450,150),translation='TEST',options=style,language='en',token=1)
    output.present({'1':item},[item['rect']],(0,0,450,150),'regions')
    image=output.render_image()
    colours={image.pixelColor(x,y).name() for x in range(image.width()) for y in range(image.height())}
    assert style['text_color'].lower() in colours and style['outline_color'].lower() in colours
    assert image.pixelColor(0,0).alpha()==0
    output.hide(); output.deleteLater()
