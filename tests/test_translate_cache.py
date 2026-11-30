import pytest
from dragonlens.glossary import Glossary
from dragonlens.translate import TranslationService


class FakeBackend:
    def __init__(self):
        self.calls = []

    def translate(self, text):
        self.calls.append(text)
        return 'Szia John!'


CFG = dict(backend='google', source='en', target='hu', timeout_sec=3)


def test_persistent_cache_and_pre_post_glossary(tmp_path):
    path = tmp_path / 'cache.db'
    service = TranslationService(path)
    backend = FakeBackend()
    glossary = Glossary(content='pre|Chief|John\npost|John|Főnök')
    assert service.translate('Hi Chief!', CFG, glossary, backend) == ('Szia Főnök!', False)
    assert service.translate('Hi Chief!', CFG, glossary, backend) == ('Szia Főnök!', True)
    assert backend.calls == ['Hi John!']
    service.close()
    service = TranslationService(path)
    assert service.translate('Hi Chief!', CFG, glossary, backend)[1] is True
    assert len(backend.calls) == 1
    service.close()


def test_cache_is_scoped_to_language_backend_and_glossary(tmp_path):
    service = TranslationService(tmp_path / 'cache.db')
    backend = FakeBackend()
    glossary = Glossary(content='')
    for cfg, g in [(CFG, glossary), ({**CFG, 'target':'de'}, glossary),
                   ({**CFG, 'backend':'deepl'}, glossary), (CFG, Glossary(content='post|John|Jane'))]:
        assert service.translate('Hi', cfg, g, backend)[1] is False
    assert len(backend.calls) == 4
    service.close()


def test_failures_are_not_cached(tmp_path):
    service = TranslationService(tmp_path / 'cache.db')
    class Broken:
        def translate(self, text):
            raise TimeoutError()
    with pytest.raises(TimeoutError):
        service.translate('Hi', CFG, Glossary(content=''), Broken())
    assert service.translate('Hi', CFG, Glossary(content=''), FakeBackend())[1] is False
    service.close()


def test_legacy_google_cache_key_survives_unrelated_provider_settings(tmp_path):
    import hashlib,json
    service=TranslationService(tmp_path/'cache.db'); glossary=Glossary(content='')
    key=hashlib.sha256(json.dumps(['google','en','hu',glossary.fingerprint,'Hello'],ensure_ascii=False).encode()).hexdigest()
    service.db.execute('INSERT INTO translations VALUES (?,?)',(key,'Szia')); service.db.commit()
    result=service.translate('Hello',{**CFG,'providers':{'llm_model':'different'}},glossary,FakeBackend())
    assert result==('Szia',True); service.close()


def test_llm_cache_separates_endpoint_and_model(tmp_path):
    service=TranslationService(tmp_path/'cache.db'); glossary=Glossary(content=''); backend=FakeBackend()
    cfg={**CFG,'backend':'llm','providers':{'llm_url':'https://example.com/v1','llm_model':'one','llm_preset':'openai'}}
    assert service.translate('Hello',cfg,glossary,backend)[1] is False
    assert service.translate('Hello',cfg,glossary,backend)[1] is True
    cfg['providers']['llm_model']='two'
    assert service.translate('Hello',cfg,glossary,backend)[1] is False
    cfg['providers']['llm_url']='https://other.example.com/v1'
    assert service.translate('Hello',cfg,glossary,backend)[1] is False
    assert len(backend.calls)==3; service.close()


