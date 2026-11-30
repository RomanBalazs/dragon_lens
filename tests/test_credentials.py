from dragonlens.translate import DeepLBackend
from dragonlens import credentials,translate


def test_deepl_reads_vault_and_never_puts_secret_in_url(monkeypatch):
    monkeypatch.setattr(credentials,'read_key',lambda target:'test-credential:fx')
    captured={}
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'translations':[{'text':'Olá'}]}
    def post(url,**kwargs): captured.update(url=url,**kwargs); return Response()
    monkeypatch.setattr(translate.http_sessions,'post',lambda provider,url,**kw:post(url,**kw))
    assert DeepLBackend({'source':'en','target':'pt','timeout_sec':8}).translate('Hello')=='Olá'
    assert captured['url']=='https://api-free.deepl.com/v2/translate'
    assert captured['data']['target_lang']=='PT-BR'
    assert captured['headers']['Authorization']=='DeepL-Auth-Key test-credential:fx'
