import logging,re,threading,time
import pytest,requests
from dragonlens import google_public as module
from dragonlens.google_public import PublicGoogle,Ticket,Superseded,DEFAULT_ENDPOINT,chunks
from dragonlens.translation_errors import TranslationError
from dragonlens.translation_router import TranslationRouter
from dragonlens.glossary import Glossary
from dragonlens.translate import TranslationService

CFG={'backend':'google','source':'en','target':'hu'}

class Clock:
    def __init__(self): self.now=0.
    def __call__(self): return self.now
    def wait(self,n): self.now+=n

class Response:
    status_code=200
    def __init__(self,text='Szia'): self.text=text
    def raise_for_status(self): pass
    def json(self): return [[[self.text,None]]]

def test_one_endpoint_one_call_and_fragments(monkeypatch):
    calls=[]
    class Fragments(Response):
        def json(self): return [[['Szia ',None],['világ!',None]]]
    def get(*args,**kw): calls.append((args,kw)); return Fragments()
    monkeypatch.setattr(module.http_sessions,'get',get)
    driver=PublicGoogle()
    assert driver.translate('Hello world',CFG)=='Szia világ!'
    assert len(calls)==1 and calls[0][0]==('google',DEFAULT_ENDPOINT)
    assert calls[0][1]['timeout']==(3,5) and calls[0][1]['allow_redirects'] is False

def test_single_session_for_public_google(monkeypatch):
    from dragonlens import http_sessions as http
    sessions=[]
    class Session:
        def __init__(self): sessions.append(self)
        def get(self,*a,**kw): return self
    monkeypatch.setattr(http,'_pools',{}); monkeypatch.setattr(http.requests,'Session',Session)
    assert http.get('google','https://test.invalid') is http.get('google','https://test.invalid')
    assert len(sessions)==1

@pytest.mark.parametrize('status',[429,403])
def test_backoff_each_http_failure_and_no_calls_while_blocked(monkeypatch,status):
    clock=Clock(); driver=PublicGoogle(clock,clock.wait); calls=[]
    def get(*a,**kw):
        calls.append(clock()); response=requests.Response(); response.status_code=status
        raise requests.HTTPError('private-source-must-never-be-logged',response=response)
    monkeypatch.setattr(module.http_sessions,'get',get)
    for index,delay in enumerate((60,300,900)):
        with pytest.raises(TranslationError) as failure: driver.translate('private subtitle',CFG)
        assert failure.value.status==status and driver.status()['remaining']==pytest.approx(delay)
        for _ in range(5):
            with pytest.raises(TranslationError): driver.translate('another subtitle',CFG)
        assert len(calls)==index+1
        clock.now+=delay

@pytest.mark.parametrize('broken',[False,True])
def test_batch_split_exact_or_falls_back_to_individual(monkeypatch,broken):
    clock=Clock(); driver=PublicGoogle(clock,clock.wait); calls=[]; marker='\n[DL_fixture]\n'
    def get(*a,**kw):
        text=kw['params']['q']; calls.append((clock(),text))
        if marker in text: return Response('collapsed' if broken else 'Egy'+marker+'Kettő')
        return Response({'One':'Egy','Two':'Kettő'}[text])
    monkeypatch.setattr(module.http_sessions,'get',get)
    group=[Ticket(t,CFG,lambda:True) for t in ('One','Two')]
    driver.paced_group(group,marker)
    assert [t.result for t in group]==['Egy','Kettő'] and all(t.done.is_set() for t in group)
    assert len(calls)==(3 if broken else 1)
    assert all(b[0]-a[0]>=1-1e-6 for a,b in zip(calls,calls[1:]))

def test_parallel_submissions_batch_and_serial_pacing(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    clock=Clock(); release=threading.Event()
    calls=[]; active=[0,0]; lock=threading.Lock()
    def get(*a,**kw):
        with lock: active[0]+=1; active[1]=max(active); calls.append((clock(),kw['params']['q']))
        with lock: active[0]-=1
        return Response(kw['params']['q'])
    monkeypatch.setattr(module.http_sessions,'get',get)
    def wait(seconds):
        if seconds==.08: assert release.wait(3),'Batch release not signalled'
        clock.wait(seconds)
    driver=PublicGoogle(clock,wait,coalesce=.08)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(driver.translate,t,CFG) for t in ('A','B','C')]
        try:
            with driver.condition: assert driver.condition.wait_for(lambda:len(driver.pending)==3,timeout=3)
        finally: release.set()
        outputs=[job.result(timeout=3) for job in jobs]
    assert sorted(outputs)==['A','B','C'] and len(calls)==1
    assert driver.translate('D',CFG)=='D'
    assert calls[1][0]-calls[0][0]>=1-1e-6 and active[1]==1

def test_chunk_limit_and_preservation(monkeypatch):
    clock=Clock(); driver=PublicGoogle(clock,clock.wait); calls=[]
    def get(*a,**kw): calls.append(kw['params']['q']); return Response('HU')
    monkeypatch.setattr(module.http_sessions,'get',get)
    source=('subtitle '*1100)+'end'
    assert ''.join(chunks(source))==source
    assert driver.translate(source,CFG)=='HU HU HU'
    assert len(calls)==3 and max(map(len,calls))<=4000

def test_superseded_during_rate_wait_never_goes_to_network(monkeypatch):
    clock=Clock(); driver=PublicGoogle(clock,clock.wait); driver.next_start=1.; calls=[]
    monkeypatch.setattr(module.http_sessions,'get',lambda *a,**kw:calls.append(kw))
    ticket=Ticket('old',CFG,lambda:clock()<.5)
    driver.paced_group([ticket],'marker')
    assert isinstance(ticket.error,Superseded) and calls==[]


def test_new_region_generation_drops_old_pending_ticket_before_send(monkeypatch):
    clock=Clock(); driver=PublicGoogle(clock,clock.wait); generation=[1]; sent=[]
    old=Ticket('Old subtitle',CFG,lambda:generation[0]==1)
    generation[0]=2
    new=Ticket('Current subtitle',CFG,lambda:generation[0]==2)
    monkeypatch.setattr(module.http_sessions,'get',lambda *a,**kw:sent.append(kw['params']['q']) or Response('Aktuális'))
    driver.paced_group([old,new],'\n[DL_fixture]\n')
    assert isinstance(old.error,Superseded) and old.done.is_set()
    assert sent==['Current subtitle'] and new.result=='Aktuális' and new.done.is_set()


@pytest.mark.parametrize('status',[403,429])
def test_router_and_public_backoff_share_failures_without_switch(manager,monkeypatch,status,caplog):
    from dragonlens import translation_router as router_module
    clock=Clock(); driver=PublicGoogle(clock,clock.wait); sent=[]
    def get(*args,**kwargs):
        sent.append(clock()); response=requests.Response(); response.status_code=status
        raise requests.HTTPError('PRIVATE RESPONSE',response=response)
    monkeypatch.setattr(module.http_sessions,'get',get)
    monkeypatch.setattr(router_module,'public_google',driver)
    monkeypatch.setattr(router_module,'available',lambda *args:True)
    class Service:
        def translate(self,text,c,g): return driver.translate(text,c)
    router=TranslationRouter(Service(),clock); config=manager.get()
    for i,delay in enumerate((60,300,900)):
        with pytest.raises(TranslationError): router.translate('PRIVATE SUBTITLE',config,None)
        assert len(sent)==i+1 and router.status()['remaining']==pytest.approx(delay)
        count=len(sent)
        for _ in range(3):
            with pytest.raises(TranslationError): router.translate('OTHER PRIVATE SUBTITLE',config,None)
        assert len(sent)-count==0 and router.active=='google' and router.status()['failures']==i+1
        assert router.repeats==i+1
        clock.now+=delay
    assert len(caplog.records)==3 and 'repeated 3 times' in caplog.text
    assert 'PRIVATE' not in caplog.text


def test_failure_dedup_counter_and_one_minute_emission(manager,monkeypatch,caplog):
    from dragonlens import translation_router as router_module
    clock=Clock()
    monkeypatch.setattr(router_module,'available',lambda *args:True)
    class Service:
        def translate(self,*args): raise TranslationError('google','public','provider_error',500)
    router=TranslationRouter(Service(),clock)
    for _ in range(2):
        with pytest.raises(TranslationError): router.translate('NEVER LOG THIS',manager.get(),None)
    assert router.repeats==2 and len(caplog.records)==1 and router.active=='google'
    clock.now=60
    with pytest.raises(TranslationError): router.translate('NEVER LOG THIS',manager.get(),None)
    assert router.repeats==3 and len(caplog.records)==2 and 'repeated 3 times' in caplog.text
    assert 'NEVER LOG THIS' not in caplog.text

def test_superseded_in_flight_not_cached_or_returned(tmp_path):
    service=TranslationService(tmp_path/'cache.sqlite3'); valid=[True]
    class Backend:
        def translate(self,text): valid[0]=False; return 'Old translation'
    with pytest.raises(Superseded): service.translate('old',{**CFG,'is_current':lambda:valid[0]},Glossary(content=''),Backend())
    assert service.db.execute('SELECT COUNT(*) FROM translations').fetchone()[0]==0
    service.close()

@pytest.mark.parametrize('status',[429,403,500])
def test_manual_two_errors_message_state_no_switch_and_safe_log(manager,monkeypatch,caplog,status):
    from dragonlens import translation_router as router_module
    monkeypatch.setattr(router_module,'available',lambda *a:True)
    calls=[]
    class Service:
        def translate(self,text,c,g): calls.append(c['backend']); raise TranslationError('google','public','rate_limit',status)
    router=TranslationRouter(Service()); c=manager.get()
    with caplog.at_level(logging.INFO):
        for _ in range(2):
            with pytest.raises(TranslationError): router.translate('DO NOT LOG THIS',c,None)
    assert calls==['google','google'] and router.active=='google' and router.candidate(c,'google') is None
    assert router.status()['failures']>=2 and len(caplog.records)==1
    assert 'DO NOT LOG THIS' not in caplog.text

def test_auto_is_explicit_and_paid_switch_is_required(manager,monkeypatch):
    from dragonlens import translation_router as router_module
    monkeypatch.setattr(router_module,'available',lambda *a:True)
    calls=[]
    class Service:
        def translate(self,text,c,g):
            calls.append(c['backend'])
            if c['backend'] in ('google','google_cloud'): raise TranslationError(c['backend'],'test','timeout')
            return 'HU',False
    router=TranslationRouter(Service()); c=manager.get(); c['translate_backend']='auto'
    for _ in range(4):
        with pytest.raises(TranslationError): router.translate('Hello',c,None)
    assert set(calls)<={'google_cloud','google'}
    c['allow_paid_auto']=True; router.reset(); calls.clear()
    for _ in range(3):
        try: router.translate('Hello',c,None)
        except TranslationError: pass
    assert 'deepl' in calls

def test_stored_unselected_llm_key_never_calls_openai(manager,monkeypatch,tmp_path):
    from dragonlens import credentials
    monkeypatch.setattr(credentials,'read_key',lambda target:'unit-fixture' if 'LLM.' in target else None)
    from dragonlens.providers import default_provider
    assert default_provider(manager.get())=='google'
    calls=[]
    monkeypatch.setattr(module.http_sessions,'post',lambda *a,**kw:pytest.fail('Unexpected paid network request'))
    monkeypatch.setattr(module.http_sessions,'get',lambda *a,**kw:calls.append(a) or Response())
    driver=PublicGoogle(); monkeypatch.setattr(module,'public_google',driver)
    service=TranslationService(tmp_path/'cache.sqlite3'); router=TranslationRouter(service)
    assert router.translate('Owned test',manager.get(),Glossary(content=''))==('Szia',False)
    assert len(calls)==1 and calls[0][0]=='google'; service.close()

def test_cloud_key_is_only_automatic_keyed_default(manager,monkeypatch):
    from dragonlens import credentials
    from dragonlens.providers import default_provider,badge
    monkeypatch.setattr(credentials,'read_key',lambda target:'fixture' if target.endswith('GoogleCloud') else None)
    assert default_provider(manager.get())=='google_cloud'
    assert badge('google_cloud',manager.get()['providers'])==('official','key_required')

@pytest.mark.parametrize('error,reason',[(requests.Timeout('private'),'timeout'),(requests.ConnectionError('private'),'network')])
def test_timeout_and_network_separate_without_raw_error(monkeypatch,error,reason):
    def get(*a,**kw): raise error
    monkeypatch.setattr(module.http_sessions,'get',get)
    driver=PublicGoogle()
    with pytest.raises(TranslationError) as caught: driver.translate('secret source',CFG)
    assert caught.value.reason==reason and 'private' not in str(caught.value)
    assert driver.status()['remaining']==0

def test_endpoint_rejects_credentials_and_keys(manager):
    for endpoint in ('http://example.com','https://user:pass@example.com','https://example.com?key=fixture'):  # pragma: allowlist secret -- invalid dummy URL fixture
        with pytest.raises(ValueError): manager.update({'google_public_endpoint':endpoint})
    assert manager.get()['allow_paid_auto'] is False

def test_legacy_implicit_paid_choice_is_migrated_but_explicit_is_kept(manager):
    from dragonlens.settings import Settings
    manager.update({'translate_backend':'llm','translate_provider_explicit':False})
    manager.save()
    assert Settings(manager.home).get()['translate_backend']=='google'
    manager.update({'translate_backend':'llm','translate_provider_explicit':True})
    manager.save()
    assert Settings(manager.home).get()['translate_backend']=='llm'

@pytest.mark.parametrize('status',[200,403,429,500])
def test_settings_test_reports_success_or_safe_http_failure(manager,monkeypatch,status):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication,QWidget
    from PySide6.QtTest import QTest
    from dragonlens.dialogs import SettingsDialog
    from dragonlens.i18n import I18n
    from dragonlens import provider_http,credentials,dialogs
    app=QApplication.instance() or QApplication([])
    monkeypatch.setattr(credentials,'read_key',lambda target:'unit-fixture')
    monkeypatch.setattr(provider_http,'read_key',lambda target:'unit-fixture')
    monkeypatch.setattr(dialogs,'read_key',lambda target:'unit-fixture')
    def post(*a,**kw):
        if status!=200:
            response=requests.Response(); response.status_code=status
            raise requests.HTTPError('raw-private-response',response=response)
        class Result(Response):
            def json(self): return {'choices':[{'message':{'content':'Szia'}}]}
        return Result()
    monkeypatch.setattr(provider_http.http_sessions,'post',post)
    owner=QWidget(); owner.tail=SimpleNamespace(snapshot=lambda:[]); owner.refresh_labels=lambda:None
    owner.check_updates=lambda:None
    owner.error_text=lambda e:e.safe_message
    dialog=SettingsDialog(manager,I18n('hu'),SimpleNamespace(clear_cache_event=threading.Event()),owner)
    dialog.test_provider('llm')
    until=time.monotonic()+3
    while not dialog.message.text() and time.monotonic()<until: QTest.qWait(20)
    assert str(status) in dialog.message.text() and 'raw-private-response' not in dialog.message.text()
    assert all(b.isEnabled() for b in dialog.test_buttons)
    dialog.close(); owner.close()
