from contextlib import contextmanager
import threading
from types import SimpleNamespace
import pytest
from PySide6.QtWidgets import QApplication,QLineEdit
from dragonlens import http_sessions,credentials,dialogs
from dragonlens.google_public import PublicGoogle,Ticket
from dragonlens.translate import TranslationService
from dragonlens.glossary import Glossary
from test_compact_ui import make_window


@pytest.fixture
def timed_http(monkeypatch):
    clock=[0.]; calls=[]; state={'broken_batch':False}
    class Reply:
        status_code=200
        def __init__(self,text): self.text=text
        def raise_for_status(self): pass
        def json(self): return [[[self.text]]]
    class Session:
        def get(self,url,**kw):
            clock[0]+=.125; text=kw.get('params',{}).get('q','translated')
            calls.append(text)
            if state['broken_batch'] and '[test-separator]' in text: text='unsplit'
            return Reply(text)
        post=get
    @contextmanager
    def lease(provider): yield Session()
    monkeypatch.setattr(http_sessions,'lease',lease)
    monkeypatch.setattr(http_sessions.time,'perf_counter',lambda:clock[0])
    return clock,calls,state


@pytest.mark.parametrize('broken',[False,True])
def test_google_batch_worker_reports_actual_http_to_each_job(timed_http,broken):
    clock,calls,state=timed_http; state['broken_batch']=broken
    c=dict(source='en',target='hu')
    with http_sessions.measure() as first: a=Ticket('First',c,lambda:True)
    with http_sessions.measure() as second: b=Ticket('Second',c,lambda:True)
    driver=PublicGoogle(clock=lambda:clock[0],wait=lambda n:clock.__setitem__(0,clock[0]+n))
    worker=threading.Thread(target=driver.paced_group,args=([a,b],'\n[test-separator]\n'))
    worker.start(); worker.join(3); assert not worker.is_alive()
    assert a.done.is_set() and b.done.is_set() and (a.result,b.result)==('First','Second')
    assert len(calls)==(3 if broken else 1)
    assert first['http_ms']==pytest.approx(250 if broken else 125)
    assert second['http_ms']==pytest.approx(250 if broken else 125)
    assert http_sessions.metric_sinks()==()


def test_cache_hit_has_zero_http_and_does_not_reuse_old_timer(timed_http,tmp_path):
    service=TranslationService(tmp_path/'cache.sqlite3')
    class Backend:
        def translate(self,text):
            http_sessions.post('deepl','https://example.test/fixture')
            return 'Fordítás'
    c=dict(backend='deepl',source='en',target='hu')
    with http_sessions.measure() as first: assert service.translate('Owned fixture',c,Glossary(content=''),Backend())[1] is False
    with http_sessions.measure() as second: assert service.translate('Owned fixture',c,Glossary(content=''),Backend())[1] is True
    assert first['http_ms']==125 and second['http_ms']==0
    service.close()


def test_failed_http_is_timed_and_timer_resets(monkeypatch,timed_http):
    clock,_,_=timed_http
    class Session:
        def get(self,*a,**kw): clock[0]+=.2; raise TimeoutError('owned fixture')
    @contextmanager
    def lease(provider): yield Session()
    monkeypatch.setattr(http_sessions,'lease',lease)
    with http_sessions.measure() as metrics:
        with pytest.raises(TimeoutError): http_sessions.get('google','https://example.test/fixture')
    assert metrics['http_ms']==pytest.approx(200) and http_sessions.metric_sinks()==()


def test_auto_active_provider_follows_real_router_failover(manager,monkeypatch):
    from dragonlens import translation_router as module
    from dragonlens.translation_errors import TranslationError
    monkeypatch.setattr(module,'available',lambda name,p:name in ('google','deepl'))
    class Service:
        def translate(self,text,c,glossary):
            if c['backend']=='google': raise TranslationError('google','public','http_error',500)
            return 'Fordítás',False
    c=manager.get(); c.update(translate_backend='auto',allow_paid_auto=True)
    router=module.TranslationRouter(Service())
    with pytest.raises(TranslationError): router.translate('Owned fixture',c,None)
    assert router.active_provider(c)=='google'
    with http_sessions.measure() as metrics: assert router.translate('Owned fixture',c,None)==('Fordítás',False)
    assert router.active_provider(c)=='deepl' and metrics['provider']=='deepl'
    assert router.active_provider(dict(c,translate_backend='google')) is None


@pytest.mark.parametrize('selected',['google','auto','deepl'])
def test_saving_deepl_keeps_selected_provider_and_shows_hint(manager,monkeypatch,selected):
    app=QApplication.instance() or QApplication([]); vault={}
    monkeypatch.setattr(credentials,'read_key',lambda target:vault.get(target,''))
    monkeypatch.setattr(dialogs,'read_key',lambda target:vault.get(target,''))
    monkeypatch.setattr(dialogs,'save_key',lambda value,target:vault.__setitem__(target,value))
    manager.update({'translate_backend':selected,'translate_provider_explicit':True,'allow_paid_auto':False})
    window=make_window(manager); window.runtime.clear_cache_event=threading.Event(); window.show(); app.processEvents()
    dialog=dialogs.SettingsDialog(manager,window.tr,window.runtime,window)
    try:
        assert window.deepl_hint.isHidden()
        field=QLineEdit('owned-unit-fixture')
        dialog.save_secret('deepl',field)
        assert manager.get()['translate_backend']==selected and window.provider.currentData()==selected
        assert field.text()=='' and not window.deepl_hint.isHidden()
        assert window.deepl_hint.text()==window.tr('deepl_saved_hint')
        assert 'owned-unit-fixture' not in manager.path.read_text(encoding='utf-8')
        manager.update({'allow_paid_auto':True}); window.refresh_labels()
        assert window.deepl_hint.isHidden() and manager.get()['translate_backend']==selected
    finally:
        dialog.hide(); window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide(); window.output.hide()


def test_auto_status_and_details_show_current_provider_and_split_timings(manager,monkeypatch):
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(credentials,'read_key',lambda _: '')
    manager.update({'translate_backend':'auto','translate_provider_explicit':True})
    window=make_window(manager); window.show(); app.processEvents()
    try:
        state=window.runtime.snapshot(); window.runtime.router.active_provider=lambda c:'google'
        state.update(running=True,status='running')
        state['regions']={'fixture':dict(id='1',monitor='test',online=True,rect=(10,10,300,100),generation=1,
            translation='Fordítás',ocr_text='Source',frame_count=2,ocr_engine='fixture',latency_ms=900,
            timings=dict(capture=10,ocr=20,stability=200,translation=600,http=125,render=10),lines=((5,5,290,90),))}
        window.tick()
        assert 'Auto → Google (publikus)' in window.status.text()
        details=window.cards['fixture'][3].text()
        assert 'HTTP-idő: 125.0 ms' in details and 'Stabilitás-várakozás: 200.0 ms' in details and 'Teljes idő: 900 ms' in details
        window.runtime.router.active_provider=lambda c:'deepl'; window.tick()
        assert 'Auto → DeepL' in window.status.text()
    finally:
        window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide(); window.output.hide()
        for overlay in window.overlays.values(): overlay.hide()
