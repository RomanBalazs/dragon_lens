import json
import pytest
from dragonlens.languages import LANGUAGES,detect_ui_language,translator_code,ocr_tag,tesseract_code,available_for
from dragonlens.i18n import I18n
from dragonlens.paths import LOCALES


@pytest.mark.parametrize('identifier,expected',[(1038,'hu'),(1033,'en'),(1041,'ja'),(2052,'zh'),(1025,'ar'),(1035,'en')])
def test_windows_ui_detection(identifier,expected):
    assert detect_ui_language(lambda:identifier)==expected


@pytest.mark.parametrize('code',list(LANGUAGES))
def test_all_eleven_locales_load_and_core_labels_are_translated(code):
    tr=I18n(code)
    assert tr('start')!='start' and tr('general')!='general'
    assert tr.code==code
    assert ocr_tag(code) and tesseract_code(code)
    # OBS setup help is deliberately HU/EN only; all earlier UI translations
    # must still have exactly the same complete set of keys in every locale.
    help_keys={key for key in tr.english if key.startswith('help.obs.')}
    assert set(tr.values)-help_keys==set(tr.english)-help_keys
    if code in ('hu','en'):
        assert help_keys<=set(tr.values)
    else:
        assert help_keys.isdisjoint(tr.values)
        assert all(tr(key)==tr.english[key] for key in help_keys)


def test_hungarian_fixed_first_and_exactly_eleven_json_files():
    assert list(LANGUAGES)[0]=='hu' and len(LANGUAGES)==11
    assert {p.stem for p in LOCALES.glob('*.json')}==set(LANGUAGES)


def test_fallback_to_english_for_missing_key(tmp_path):
    (tmp_path/'en.json').write_text(json.dumps({'missing':'English fallback'}),encoding='utf-8')
    (tmp_path/'hu.json').write_text('{}',encoding='utf-8')
    assert I18n('hu',tmp_path)('missing')=='English fallback'


def test_translation_and_ocr_mapping_are_separate():
    assert translator_code('zh')=='zh-CN'
    assert ocr_tag('zh')=='zh-Hans-CN'
    assert translator_code('pt','deepl')=='PT-BR'
    assert translator_code('pt')=='pt'
    assert tesseract_code('hu')=='hun'
    assert available_for('en',[('en-GB','English')])=='en-GB'
    assert available_for('ja',[('en-US','English')]) is None
