import json
from pathlib import Path
import pytest
from dragonlens.settings import Settings


@pytest.mark.parametrize('patch',[
    {'source_language':'xx'},{'ui_language':'xx'},{'translate_backend':'obs'},
    {'profiles':{'other':{'region':{'x':.9,'w':.5}}}},
    {'profiles':{'xbox':{'title_pattern':'['}}},
    {'overlay':{'font_size_px':float('nan')}},{'overlay':{'cover_enabled':'yes'}},
    {'api_key':'forbidden'},{'obs':{'password':'forbidden'}},{'deepl_key_ref':'plaintext-secret'}, # pragma: allowlist secret -- rejection fixtures
])
def test_rejects_invalid_config_without_changing_disk(manager,patch):
    original=manager.path.read_bytes()
    with pytest.raises((ValueError,__import__('re').error)): manager.update(patch)
    assert manager.path.read_bytes()==original


def test_profile_regions_independent_and_language_choice_persists(manager):
    old=manager.get()['profiles']['xbox']['region']
    manager.update({'ui_language':'ja','profiles':{'playstation':{'region':{'x':.1,'y':.7,'w':.8,'h':.25}}}})
    manager.save()
    loaded=Settings(manager.home)
    assert loaded.get()['ui_language']=='ja'
    assert loaded.get()['profiles']['xbox']['region']==old
    assert loaded.get()['profiles']['playstation']['region']['x']==.1
    assert loaded.path.parent==manager.home/'user_data'


def test_glossary_is_per_language_pair(manager):
    english=manager.glossary_path()
    english.write_text('pre|Chief|John',encoding='utf-8')
    manager.update({'source_language':'hu','target_language':'ja'})
    assert manager.glossary_path().name=='glossary.hu-ja.txt'
    assert english.read_text(encoding='utf-8')=='pre|Chief|John'


def test_invalid_settings_preserved_and_defaults_recover(manager):
    manager.path.write_text('{broken',encoding='utf-8')
    loaded=Settings(manager.home)
    assert loaded.get()['target_language']=='hu'
    assert list(loaded.folder.glob('settings.invalid-*.json'))


def test_legacy_import_ignores_connection_and_secrets(tmp_path):
    (tmp_path/'config.yaml').write_text('obs:\n  password: do-not-import\nocr:\n  region: {x: 0.1, y: 0.7, w: 0.8, h: 0.2}\n',encoding='utf-8')
    settings=Settings(tmp_path)
    assert settings.get()['legacy_imported']
    assert settings.get()['profiles']['xbox']['region']['x']==.1
    assert 'do-not-import' not in settings.path.read_text(encoding='utf-8')


@pytest.mark.parametrize('monitors',[[],{'m':{'name':'Bad','device':'X','rect':[0,0,100,100],'regions':[{}]}}])
def test_malformed_monitor_json_is_preserved_instead_of_crashing(manager,monitors):
    c=manager.get(); c['monitors']=monitors; manager.path.write_text(json.dumps(c),encoding='utf-8')
    recovered=Settings(manager.home)
    assert recovered.error=='invalid_settings' and list(recovered.folder.glob('settings.invalid-*.json'))
