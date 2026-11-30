import pytest
import requests
from dragonlens import provider_http
from dragonlens.translation_errors import TranslationError


@pytest.mark.parametrize('backend,expected',[('google_cloud','Bonjour'),('microsoft','Bonjour'),('llm','Bonjour')])
def test_official_protocols_keep_credentials_in_headers(manager,monkeypatch,backend,expected):
    monkeypatch.setattr(provider_http,'read_key',lambda target:'dummy-unit-fixture')
    captured={}
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {'google_cloud':{'data':{'translations':[{'translatedText':'Bonjour'}]}},
                    'microsoft':[{'translations':[{'text':'Bonjour'}]}],
                    'llm':{'choices':[{'message':{'content':'Bonjour'}}]}}[backend]
    def post(url,**kw): captured.update(url=url,**kw); return Response()
    monkeypatch.setattr(provider_http.http_sessions,'post',lambda provider,url,**kw:post(url,**kw))
    p=manager.get()['providers']; p['azure_region']='westeurope'
    cfg={'backend':backend,'source':'en','target':'fr','timeout_sec':8,'providers':p}
    assert provider_http.OfficialBackend(cfg).translate('Hello')==expected
    assert 'dummy-unit-fixture' not in captured['url']
    assert 'dummy-unit-fixture' not in str(captured['json'])
    assert captured['timeout']==(3,8)
    if backend=='microsoft': assert captured['headers']['Ocp-Apim-Subscription-Region']=='westeurope'
    if backend=='llm': assert captured['url'].endswith('/chat/completions') and captured['json']['messages'][-1]['content']=='Hello'


@pytest.mark.parametrize('status',[429,403,500])
def test_http_failure_status_survives_without_exception_secret(manager,monkeypatch,status):
    monkeypatch.setattr(provider_http,'read_key',lambda target:'dummy-unit-fixture')
    response=requests.Response(); response.status_code=status
    def post(*args,**kw): raise requests.HTTPError('private-header-value',response=response)
    monkeypatch.setattr(provider_http.http_sessions,'post',lambda provider,url,**kw:post(url,**kw))
    cfg={'backend':'google_cloud','source':'en','target':'hu','timeout_sec':8,'providers':manager.get()['providers']}
    with pytest.raises(TranslationError) as caught: provider_http.OfficialBackend(cfg).translate('Hello')
    assert caught.value.status==status and str(status) in str(caught.value)
    assert 'private-header-value' not in str(caught.value)


def test_ollama_uses_same_llm_protocol_without_authorization(manager,monkeypatch):
    monkeypatch.setattr(provider_http,'read_key',lambda target:None)
    captured={}
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'choices':[{'message':{'content':'Szia'}}]}
    def post(url,**kw): captured.update(url=url,**kw); return Response()
    monkeypatch.setattr(provider_http.http_sessions,'post',lambda provider,url,**kw:post(url,**kw))
    p=manager.get()['providers']; p.update(llm_preset='ollama',llm_url='http://localhost:11434/v1',llm_model='local-test')
    assert provider_http.OfficialBackend({'backend':'llm','source':'en','target':'hu','timeout_sec':8,'providers':p}).translate('Hello')=='Szia'
    assert captured['headers']=={} and captured['json']['model']=='local-test'
