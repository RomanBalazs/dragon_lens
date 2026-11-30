"""Offline routing/interval regressions. Never connects to OBS or a provider."""
import time
import threading
from collections import OrderedDict,deque
import pytest
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication
from test_compact_ui import make_window
from dragonlens.overlay import OverlayWindow
from dragonlens.streamer import SubtitleQueue,rebase_event,render_delay_parts
from dragonlens.monitor_runtime import DesktopRuntime,overlaps
from dragonlens import monitor_runtime as runtime_module
from dragonlens.monitors import pixel_rect

_application=None
@pytest.fixture
def qt():
    # Hold the application on the main thread for the entire test process.
    # Later non-Qt worker tests may trigger GC after this module's fixtures end.
    global _application
    _application=QApplication.instance() or QApplication([])
    return _application

def region(text='Magyar',stamp=None):
    return dict(id='1',monitor='fixture',online=True,rect=(20,40,400,100),generation=1,
        translation=text,ocr_text='Original English',capture_ts=time.perf_counter() if stamp is None else stamp,
        inferred_style=None,frame_count=2,timings={},ocr_engine='fixture',latency_ms=200,lines=((20,20,320,40),))

def dispose(window):
    window.timer.stop();window.output_timer.stop();window.hotkey.close();window.tray.hide();window.hide();window.output.hide()
    app=QApplication.instance();app.removeNativeEventFilter(window.hotkey)
    for overlay in window.overlays.values():overlay.hide();overlay.deleteLater()
    # Hidden parentless widgets must not be garbage-collected in a later HTTP
    # worker thread. Process their native destruction on the creating UI thread.
    app.processEvents();window.output.deleteLater();window.deleteLater()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()

def test_streamer_never_calls_local_overlay_present(manager,qt,monkeypatch):
    window=make_window(manager);calls=[]
    monkeypatch.setattr(OverlayWindow,'present_region',lambda self,s,*args:calls.append(s.get('translation')))
    try:
        window.change_ui_mode(1)
        state=window.runtime.snapshot();state.update(running=True,epoch=1,regions={'r':region()})
        window.tick()
        assert 'Magyar' not in calls
    finally:dispose(window)

def bare_runtime(manager):
    runtime=object.__new__(DesktopRuntime);runtime.settings=manager;runtime.lock=threading.RLock()
    runtime.state=dict(running=True,regions={},monitors=[],windows=[]);runtime.epoch=1;runtime.routing_generation=0
    runtime.route_mode='streamer';runtime.route_latency=2000;runtime.stream_jobs=OrderedDict();runtime.jobs={}
    runtime.frames={};runtime.processing=set();runtime.visible_cover_ids=set();runtime.capture_extras={};runtime.window_capture=None
    runtime.diagnostics=dict(expired_jobs=0,expired_results=0,overload_jobs=0,route_drops=0,jobs_replaced=0)
    return runtime

def add_event(runtime,key,event_id,start,end=None):
    state=runtime.state['regions'].setdefault(key,dict(region(),events=deque(maxlen=64)))
    state['generation']=event_id
    event=dict(event_id=event_id,epoch=1,routing_generation=runtime.routing_generation,capture_ts=start,end_ts=end,translation='')
    state['events'].append(event)
    return event

def enqueue(runtime,key,event_id,start):
    c=dict(runtime.settings.get(),_routing_generation=runtime.routing_generation)
    runtime.enqueue_job(key,('owned'+str(event_id),start,c,1,event_id))

def test_older_interval_queued_before_new_caption_stays_useful(manager,monkeypatch):
    now=[.8];monkeypatch.setattr(runtime_module,'timestamp',lambda:now[0]);runtime=bare_runtime(manager)
    for key in ('1','2','3'):
        add_event(runtime,key,1,0.,.5);enqueue(runtime,key,1,0.)
        add_event(runtime,key,2,.5,1.);enqueue(runtime,key,2,.5)
    assert len(runtime.stream_jobs)==6
    first=[runtime.pop_job() for _ in range(3)]
    assert {item[0] for item in first}=={'1','2','3'} and all(item[1][-1]==1 for item in first)
    for key,_ in first:runtime.processing.discard(key)
    now[0]=2.501
    second=[runtime.pop_job() for _ in range(3)]
    assert all(item[1][-1]==2 for item in second)
    assert not runtime.useful(1,'1',1) and runtime.useful(1,'1',2)

def test_expired_unstarted_work_never_calls_provider(manager,monkeypatch):
    monkeypatch.setattr(runtime_module,'timestamp',lambda:3.1);runtime=bare_runtime(manager)
    add_event(runtime,'1',1,0.,.5);enqueue(runtime,'1',1,0.)
    assert runtime.pop_job() is None and runtime.diagnostics['expired_jobs']==1

def test_route_generation_invalidates_without_source_restart(manager,monkeypatch):
    runtime=bare_runtime(manager);monkeypatch.setattr(runtime_module,'timestamp',lambda:.1)
    add_event(runtime,'1',1,0.);enqueue(runtime,'1',1,0.)
    epoch=runtime.epoch;token=runtime.routing_generation
    assert runtime.useful(epoch,'1',1,token)
    runtime.switch_route('user',2000)
    assert runtime.epoch==epoch and runtime.routing_generation==token+1
    assert not runtime.useful(epoch,'1',1,token) and not runtime.stream_jobs and not runtime.state['regions']['1']['translation']
    assert not runtime.state['regions']['1']['events']
    runtime.switch_route('streamer',500)
    assert not runtime.useful(epoch,'1',1,token)

def test_source_loss_invalidates_pending_intervals_and_old_completions(manager,monkeypatch):
    runtime=bare_runtime(manager);monkeypatch.setattr(runtime_module,'timestamp',lambda:0.)
    add_event(runtime,'r',1,0.);enqueue(runtime,'r',1,0.)
    previous=runtime.epoch;runtime.source_lost(runtime.state['regions']['r'])
    assert not runtime.useful(previous,'r',1) and not runtime.stream_jobs
    assert not runtime.state['regions']['r']['events'] and not runtime.state['regions']['r']['translation']

def test_queue_bounds_and_explicit_overload_accounting(manager,monkeypatch):
    monkeypatch.setattr(runtime_module,'timestamp',lambda:0.);runtime=bare_runtime(manager)
    for key in ('1','2','3','4'):
        for n in range(70):add_event(runtime,key,n,n/100);enqueue(runtime,key,n,n/100)
    assert len(runtime.stream_jobs)<=192 and all(sum(k[0]==key for k in runtime.stream_jobs)<=64 for key in ('1','2','3','4'))
    assert runtime.diagnostics['overload_jobs']>0

@pytest.mark.parametrize('latency',[0,500,2000,5000])
@pytest.mark.parametrize('duration',[.25,.5,1.,1.5])
def test_source_intervals_early_late_and_reversed_responses(latency,duration):
    now=[0.];q=SubtitleQueue(lambda:now[0]);delay=latency/1000
    for key in ('1','2','3'):
        # B arrives before A. Neither generation nor response order cancels A.
        q.submit_event(key,dict(event_id=2,capture_ts=duration,end_ts=2*duration,translation='B',epoch=1,routing_generation=1),latency)
        q.submit_event(key,dict(event_id=1,capture_ts=0.,end_ts=duration,translation='A',epoch=1,routing_generation=1),latency)
    if latency:
        now[0]=delay-.001;q.drain(latency);assert all(not p['translation'] for p in q.visible.values())
    now[0]=delay;q.drain(latency);assert all(p['translation']=='A' for p in q.visible.values())
    now[0]=delay+duration;q.drain(latency);assert all(p['translation']=='B' for p in q.visible.values())
    q.submit_event('1',dict(event_id=1,capture_ts=0.,end_ts=duration,translation='stale A',epoch=1,routing_generation=1),latency)
    q.drain(latency);assert q.visible['1']['translation']=='B' and q.expired==1
    now[0]=delay+2*duration;q.drain(latency);assert all(not p['translation'] for p in q.visible.values())

def test_late_completion_only_for_remaining_interval_and_no_double_delay():
    now=[2.2];q=SubtitleQueue(lambda:now[0])
    q.submit_event('r',dict(event_id=1,capture_ts=0.,end_ts=.5,translation='A'),2000)
    q.drain(2000);assert q.visible['r']['translation']=='A'
    now[0]=2.5;q.drain(2000);assert not q.visible['r']['translation']
    assert sum(render_delay_parts(2000))==2000

def test_expiry_counts_only_missed_results_once_not_normally_finished_captions():
    now=[0.];q=SubtitleQueue(lambda:now[0]);event=dict(event_id=1,capture_ts=0.,end_ts=.5,translation='A')
    q.submit_event('r',event,2000);now[0]=2.6
    for _ in range(5):q.submit_event('r',event,2000)
    assert q.expired==0
    for _ in range(5):q.submit_event('other',event,2000)
    assert q.expired==1

def test_stale_source_and_route_context_rejected_and_prepare_is_bounded():
    now=[0.];q=SubtitleQueue(lambda:now[0])
    for n in range(90):q.submit_event('r',dict(event_id=n,capture_ts=n/10,end_ts=(n+1)/10,translation=str(n),epoch=2,routing_generation=3),5000)
    assert len(q.events['r'])==64 and q.timeline_drops==26
    assert len(q.ready_to_prepare(5000))<=2
    assert not q.submit_event('r',dict(event_id=999,capture_ts=0.,translation='old route',epoch=2,routing_generation=2),5000)
    assert not q.submit_event('r',dict(event_id=999,capture_ts=0.,translation='old source',epoch=1,routing_generation=4),5000)
    assert q.stale==2

@pytest.mark.parametrize('scale',[1.,1.25,1.5])
def test_historical_roi_follows_physical_source_origin_and_resize(scale):
    source=(-1366,120,1000*scale,600*scale);roi=dict(x=.1,y=.7,w=.8,h=.2)
    rect=pixel_rect(roi,source);current=(200,40,2000*scale,1200*scale)
    rebased=rebase_event(dict(rect=rect,source_bounds=source),current)
    assert rebased['rect']==pytest.approx(pixel_rect(roi,current),abs=1)
    assert not overlaps((current[0]+current[2]+64,0,641,117),current)

def test_veto_survives_guard_restore_and_old_present_callback(manager,qt):
    overlay=OverlayWindow()
    try:
        overlay.set_presentation_allowed(False,2)
        overlay.capture_hidden(False)
        overlay.present_region(region(),(20,40,400,100),manager.get()['overlay'],'hu')
        overlay.paintEvent(None)
        assert not overlay.isVisible() and not overlay.text and overlay.options is None
        overlay.set_presentation_allowed(True,3)
        overlay.present_region(region(),(20,40,400,100),manager.get()['overlay'],'hu')
        assert overlay.isVisible() and overlay.text=='Magyar'
    finally:overlay.hide();overlay.deleteLater()

def test_user_return_resets_layer_alpha_while_still_hidden(qt,monkeypatch):
    overlay=OverlayWindow();calls=[]
    try:
        overlay.hidden_for_capture=True;overlay.set_presentation_allowed(False,1)
        overlay.capture_hidden(False)
        monkeypatch.setattr(overlay,'capture_hidden',lambda hidden:calls.append((hidden,overlay.isVisible())))
        overlay.set_presentation_allowed(True,2)
        assert calls==[(False,False)] and not overlay.text and overlay.options is None
    finally:overlay.hide();overlay.deleteLater()

def test_mode_switch_delay_reset_source_loss_and_user_output_never_emits(manager,qt,monkeypatch):
    window=make_window(manager);window.timer.stop();window.output_timer.stop()
    try:
        for attempt in range(3):
            window.change_ui_mode(1)
            state=window.runtime.snapshot();state.update(running=True,epoch=1,regions={'r':region()})
            window.tick();assert not any(o.isVisible() for o in window.overlays.values())
            window.change_latency(500*(attempt+1))
            assert not window.stream_queue.events and window.stream_delay_warning
            window.obs_delay_confirmed(500*(attempt+1));assert not window.stream_delay_warning
            state.update(running=False,regions={});window.flush_output();assert not window.output.items
            window.change_ui_mode(0);window.flush_output()
            assert not window.stream_queue.events and not window.output.isVisible()
    finally:dispose(window)

def test_one_region_loss_clears_its_surface_at_output_tick(manager,qt):
    window=make_window(manager);window.timer.stop();window.output_timer.stop()
    try:
        window.change_ui_mode(1);window.change_latency(0)
        state=window.runtime.snapshot();state.update(running=True,epoch=1,regions={'a':region(stamp=time.perf_counter()-1),'b':region(stamp=time.perf_counter()-1)})
        state['regions']['b']['rect']=(20,200,400,100)
        window.tick();assert set(window.output.items)=={'a','b'}
        state['regions']['a']['online']=False;window.flush_output()
        assert set(window.output.items)=={'b'}
        image=window.output.render_image()
        assert all(image.pixelColor(x,y).alpha()==0 for x in range(image.width()) for y in range(100))
    finally:dispose(window)

def test_monitor_obs_preflight_is_manual_and_makes_no_connection(manager,qt,monkeypatch):
    from dragonlens.obs_ready import ObsReadyDialog
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:None)
    window=make_window(manager);manager.update({'capture_mode':'monitor'})
    calls=[]
    def forbidden(*args):calls.append(1);pytest.fail('Monitor preflight connected')
    dialog=ObsReadyDialog(window,client_factory=forbidden,running=forbidden)
    try:
        dialog.preflight()
        assert not calls and not dialog.run_button.isEnabled()
        assert 'Monitor' in dialog.status.text() or 'monitor' in dialog.status.text()
    finally:dialog.reject();dialog.deleteLater();dispose(window)

def test_real_workers_drop_old_route_result_and_user_resumes_from_fresh_input(manager,monkeypatch):
    from PIL import Image
    from dragonlens.ocr import OCRResult
    from dragonlens.translate import GoogleBackend
    monkeypatch.setattr(DesktopRuntime,'capture_loop',lambda runtime:runtime.stopping.wait())
    entered=threading.Event();release=threading.Event();created=[];requests=[]
    phrases=['First original sentence.','Second original sentence.','Third original sentence.']
    class OCR:
        name='owned live source'
        def read_result(self,image):return OCRResult(phrases[image.getpixel((0,0))[0]])
        def close(self):pass
    def factory(_):created.append(1);return OCR()
    monkeypatch.setattr(runtime_module,'create_backend',factory)
    def translate(self,text):
        requests.append(text)
        if text==phrases[0]:entered.set();assert release.wait(3)
        return 'HU '+text
    monkeypatch.setattr(GoogleBackend,'translate',translate)
    manager.update({'google_notice_seen':True,'capture_mode':'monitor'})
    runtime=DesktopRuntime(manager);runtime.start()
    runtime.state['regions']['r']=dict(runtime.region_state('r','fixture','1',True),rect=(0,0,640,80))
    def feed(index):
        for _ in range(4):
            runtime.publish(runtime.frames,'source',([('r',Image.new('RGB',(640,80),(index,0,0)))],time.perf_counter(),manager.get(),runtime.epoch))
            time.sleep(.04)
    def wait(predicate):
        end=time.perf_counter()+3
        while not predicate() and time.perf_counter()<end:time.sleep(.005)
        assert predicate()
    try:
        feed(0);assert entered.wait(2);epoch=runtime.epoch
        manager.update({'ui':{'mode':'streamer'}});runtime.switch_route('streamer',2000)
        feed(1);release.set()
        wait(lambda:runtime.snapshot()['regions']['r']['translation']=='HU '+phrases[1])
        assert all(e['translation']!='HU '+phrases[0] for e in runtime.snapshot()['regions']['r']['events'])
        manager.update({'ui':{'mode':'user'}});runtime.switch_route('user',2000)
        assert not runtime.snapshot()['regions']['r']['translation']
        feed(2);wait(lambda:runtime.snapshot()['regions']['r']['translation']=='HU '+phrases[2])
        assert runtime.epoch==epoch and len(created)==1 and requests==phrases
        runtime.stop();assert not runtime.snapshot()['regions'] and not runtime.stream_jobs
    finally:release.set();runtime.shutdown()
