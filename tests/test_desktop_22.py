import threading,time
from types import SimpleNamespace
import numpy as np
import pytest
from PIL import Image,ImageDraw
from dragonlens.ocr import OCRLine,original_box
from dragonlens.region_analysis import cover_geometry,crop_hash,estimate_style,lab,StyleStability,effective_style

@pytest.fixture
def qt():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_default_window_mode_and_separate_saved_region_lists(manager):
    from dragonlens.windows import Window
    from dragonlens.monitors import Monitor
    assert manager.get()['capture_mode']=='window' and manager.get()['poll_interval_sec']==.2
    manager.remember_monitors([Monitor('m','M','M',(0,0,1000,500))]); manager.add_region('m')
    sid=manager.select_window(Window(12,'A','a.exe',1,(0,0,900,600)))
    manager.add_source_region(); manager.change_source_region('1',{'y':.4,'h':.3})
    assert manager.get()['window_sources'][sid]['regions'][0]['y']==.4
    assert manager.get()['monitors']['m']['regions'][0]['y']==.8
    from dragonlens.settings import Settings
    manager.save()
    assert Settings(manager.home).get()['window_sources'][sid]['regions']


def test_client_crop_and_resize_use_client_coordinates():
    from dragonlens.window_capture import client_crop
    from dragonlens.monitors import pixel_rect
    image=Image.new('RGB',(820,660),'red'); ImageDraw.Draw(image).rectangle((10,40,809,639),fill='blue')
    cropped=client_crop(image,(110,140,800,600),(100,100,820,660))
    assert cropped.size==(800,600) and cropped.getpixel((0,0))==(0,0,255)
    assert pixel_rect(dict(x=0,y=.8,w=1,h=.2),(110,140,800,600))==(110,620,800,120)


def test_reconnection_never_selects_an_unrelated_window_of_the_same_browser():
    from dragonlens.windows import Window,selected_window
    record={'title':'Selected game','process':'brave.exe'}
    unrelated=Window(9,'Unrelated private window','brave.exe',1,(0,0,900,600))
    assert selected_window(record,[unrelated]) is None


def test_cover_decoration_opacity_adjustable_and_game_style_reset(manager,qt):
    from dragonlens.dialogs import StyleDialog
    from dragonlens.i18n import I18n
    dialog=StyleDialog(manager,I18n('hu'))
    assert dialog.opacity.value()==100 and dialog.opacity.isEnabled()
    dialog.change(background_opacity=.25)
    assert manager.get()['overlay']['background_opacity']==.25
    dialog.change(text_color='#FFAA00')
    assert manager.get()['style_manual_override']
    dialog.restore_game_style()
    assert not manager.get()['style_manual_override'] and manager.get()['game_style_enabled']


def test_windows_ocr_boxes_undo_preprocessing_border_and_scale():
    assert original_box((32,52,200,40),(500,100),(1024,224),(1024,224))==pytest.approx((10,20,100,20))


def test_cover_is_line_bound_plus_four_not_entire_region():
    rect,boxes=cover_geometry((100,200,1000,200),(OCRLine('A',(20,40,100,25)),))
    assert rect==(116,236,108,33) and boxes==[(0,0,108,33)]
    assert cover_geometry((0,0,100,100),())==(None,[])


def test_game_style_color_size_stability_and_manual_override(manager):
    image=Image.new('RGB',(240,90),(12,20,32)); draw=ImageDraw.Draw(image)
    for x in range(20,180,20): draw.rectangle((x,20,x+5,49),fill=(240,220,80))
    lines=(OCRLine('test',(20,20,170,30)),)
    style=estimate_style(image,lines,.8)
    actual=tuple(int(style['text_color'][i:i+2],16) for i in (1,3,5))
    assert np.linalg.norm(lab(actual)[0]-lab((240,220,80))[0])<=10
    assert style['font_size_px']==pytest.approx(24,rel=.1)
    stable=StyleStability(); assert stable.feed(style,0) is None; assert stable.feed(style,.2) is None
    assert stable.feed(style,.4)==style
    other={**style,'text_color':'#00FF00'}
    for t in (.6,.8,1.): assert stable.feed(other,t)==style
    assert stable.feed(other,1.5)==other
    c=manager.get(); assert effective_style(c,style)['text_color']==style['text_color']
    c['style_manual_override']=True; assert effective_style(c,style)['text_color']==c['overlay']['text_color']


def test_n1_is_experimental_and_sampling_is_bounded(manager):
    with pytest.raises(ValueError): manager.update({'stability_frames':1})
    manager.update({'experimental_single_frame':True,'stability_frames':1})
    with pytest.raises(ValueError): manager.update({'poll_interval_sec':1.1})


def test_mode_switch_requires_stopped_pipeline_and_closed_editor(manager):
    from dragonlens.desktop_ui import MainWindow
    from dragonlens.i18n import I18n
    class Box:
        def blockSignals(self,value): pass
        def findData(self,value): return 0
        def setCurrentIndex(self,value): pass
    running=[True]
    owner=SimpleNamespace(settings=manager,runtime=SimpleNamespace(snapshot=lambda:{'running':running[0]}),
                          editor_open=False,capture_mode=Box(),tr=I18n('hu'))
    MainWindow.change_capture_mode(owner,'monitor'); assert manager.get()['capture_mode']=='window'
    running[0]=False; owner.editor_open=True
    MainWindow.change_capture_mode(owner,'monitor'); assert manager.get()['capture_mode']=='window'
    owner.editor_open=False; MainWindow.change_capture_mode(owner,'monitor')
    assert manager.get()['capture_mode']=='monitor' and 'Monitor' in owner.mode_notice


@pytest.mark.parametrize('provider,size',[('test-provider',3),('google',1)])
def test_persistent_http_session_reused_without_concurrent_sharing(monkeypatch,provider,size):
    from dragonlens import http_sessions as http
    instances=[]
    class Session:
        def __init__(self): self.calls=[]; instances.append(self)
        def get(self,url,**kw): self.calls.append(url); return self
    monkeypatch.setattr(http.requests,'Session',Session)
    monkeypatch.setattr(http,'_pools',{})
    # Keyed providers deliberately use three exclusive leases; public Google
    # deliberately has just one persistent session. Sequential use reuses it.
    first=http.get(provider,'https://example.test/one')
    second=http.get(provider,'https://example.test/two')
    assert first is second and len(first.calls)==2 and len(instances)==size
    from contextlib import ExitStack
    with ExitStack() as stack:
        leased=[stack.enter_context(http.lease(provider)) for _ in range(size)]
        assert len({id(s) for s in leased})==size
        assert http._pools[provider].empty()
    assert http._pools[provider].qsize()==size


def test_keyed_default_does_not_override_explicit_google_choice(manager,monkeypatch):
    from dragonlens import providers
    monkeypatch.setattr(providers,'available',lambda name,p:name=='deepl')
    assert providers.default_provider(manager.get())=='google'
    monkeypatch.setattr(providers,'available',lambda name,p:name=='google_cloud')
    assert providers.default_provider(manager.get())=='google_cloud'
    manager.update({'translate_backend':'google','translate_provider_explicit':True})
    assert providers.default_provider(manager.get())=='google'


def test_provider_has_at_most_three_simultaneous_requests(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from dragonlens.translate import TranslationService
    from dragonlens.glossary import Glossary
    service=TranslationService(tmp_path/'limit.sqlite3'); lock=threading.Lock(); active=0; peak=0
    entered=threading.Event(); release=threading.Event()
    class Backend:
        def translate(self,text):
            nonlocal active,peak
            with lock: active+=1; peak=max(peak,active)
            entered.set(); assert release.wait(3),'Backend release was not signalled'
            with lock: active-=1
            return 'HU '+text
    cfg=dict(backend='deepl',source='en',target='hu',timeout_sec=3)
    try:
        with ThreadPoolExecutor(max_workers=7) as pool:
            jobs=[pool.submit(service.translate,str(i),cfg,Glossary(content=''),Backend()) for i in range(7)]
            try: assert entered.wait(3),'No request entered the provider'
            finally: release.set()
            assert [job.result(timeout=3)[0] for job in jobs]==['HU '+str(i) for i in range(7)]
        assert 1<=peak<=3
    finally: service.close()


def test_network_requests_run_concurrently_and_identical_text_is_single_flight(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from dragonlens.translate import TranslationService
    from dragonlens.glossary import Glossary
    service=TranslationService(tmp_path/'cache.sqlite3'); barrier=threading.Barrier(3); calls=[]
    class Backend:
        def translate(self,text): calls.append(text); barrier.wait(timeout=2); return 'HU '+text
    cfg=dict(backend='deepl',source='en',target='hu',timeout_sec=3)
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs=[pool.submit(service.translate,t,cfg,Glossary(content=''),Backend()) for t in ('A','B','C')]
            assert [job.result(timeout=3)[0] for job in jobs]==['HU A','HU B','HU C']
        assert not barrier.broken and len(calls)==3
        count=[]; entered=threading.Event(); release=threading.Event()
        waiting=threading.Condition(); arrivals=[]
        class TrackedWait:
            def __init__(self,event): self.event=event
            def wait(self,*args):
                with waiting: arrivals.append(1); waiting.notify_all()
                return self.event.wait(*args)
        class Shared:
            def translate(self,text):
                count.append(text)
                # Observe both duplicate callers actually waiting for this job.
                with service.lock:
                    key=next(iter(service.inflight)); service.inflight[key]=TrackedWait(service.inflight[key])
                entered.set(); assert release.wait(3),'Single-flight release not signalled'
                return 'Szia'
        with ThreadPoolExecutor(max_workers=3) as pool:
            first=pool.submit(service.translate,'Same',cfg,Glossary(content=''),Shared())
            assert entered.wait(3)
            duplicates=[pool.submit(service.translate,'Same',cfg,Glossary(content=''),Shared()) for _ in range(2)]
            try:
                with waiting: assert waiting.wait_for(lambda:len(arrivals)==2,timeout=3),'Duplicates did not join the in-flight request'
            finally: release.set()
            assert [job.result(timeout=3)[0] for job in [first,*duplicates]]==['Szia']*3
        assert count==['Same']
    finally: service.close()


@pytest.mark.native_timing
def test_window_mode_never_enters_dxgi_guard(manager,monkeypatch):
    """Native runtime scheduler timing with deterministic capture/OCR adapters."""
    from dragonlens import monitor_runtime as m
    from dragonlens.windows import Window
    window=Window(99,'Test','test.exe',4,(0,0,1000,600)); manager.select_window(window); manager.add_source_region()
    monkeypatch.setattr(m,'enumerate_windows',lambda:[window]); monkeypatch.setattr(m,'enumerate_monitors',lambda:[])
    monkeypatch.setattr(m,'client_rect',lambda hwnd:(10,30,1000,600))
    class Capture:
        def __init__(self,hwnd,interval): self.hwnd=hwnd; self.closed=False; self.interval=interval
        def start(self): pass
        def latest(self): return Image.new('RGB',(1000,600),'black'),1,time.monotonic()
        def close(self): self.closed=True
    reads=[]
    class OCR:
        name='fake'
        def read(self,image): reads.append(time.perf_counter()); return 'Known English'
    monkeypatch.setattr(m,'WindowCapture',Capture); monkeypatch.setattr(m,'create_backend',lambda c:OCR())
    monkeypatch.setattr(m.TranslationService,'translate',lambda self,text,*a:('Ismert magyar',False))
    runtime=m.DesktopRuntime(manager)
    class Guard:
        def capture(self,*a): raise AssertionError('DXGI guard used in window mode')
    runtime.guard=Guard(); runtime.visible_cover_ids={'fake'}; runtime.start()
    try:
        until=time.monotonic()+4
        while time.monotonic()<until:
            state=runtime.snapshot()
            if any(s['translation'] for s in state['regions'].values()): break
            time.sleep(.02)
        assert any(s['translation'] for s in runtime.snapshot()['regions'].values())
        time.sleep(.4)
        assert 2<=len(reads)<=3 # Bounded periodic OCR now catches low-contrast changes.
        assert all(b-a>=.24 for a,b in zip(reads,reads[1:]))
        assert all(set(s['timings'])=={'capture','ocr','stability','translation','http','render'} for s in runtime.snapshot()['regions'].values())
    finally: runtime.shutdown()
