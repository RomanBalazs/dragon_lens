"""Independent UI, translation and installed Windows OCR language mappings."""
import ctypes
import locale
import os

LANGUAGES = {
    'hu': ('Magyar', 'hu', 'hu-HU', 'hun'),
    'en': ('English', 'en', 'en-US', 'eng'),
    'zh': ('中文（简体）', 'zh-CN', 'zh-Hans-CN', 'chi_sim'),
    'es': ('Español', 'es', 'es-ES', 'spa'),
    'fr': ('Français', 'fr', 'fr-FR', 'fra'),
    'de': ('Deutsch', 'de', 'de-DE', 'deu'),
    'pt': ('Português (Brasil)', 'pt', 'pt-BR', 'por'),
    'ru': ('Русский', 'ru', 'ru-RU', 'rus'),
    'ja': ('日本語', 'ja', 'ja-JP', 'jpn'),
    'ar': ('العربية', 'ar', 'ar-SA', 'ara'),
    'hi': ('हिन्दी', 'hi', 'hi-IN', 'hin'),
}


def base_language(tag):
    return str(tag).replace('_','-').split('-')[0].lower()


def detect_ui_language(get_language_id=None):
    try:
        identifier = get_language_id() if get_language_id else ctypes.windll.kernel32.GetUserDefaultUILanguage()
        code = base_language(locale.windows_locale.get(identifier, 'en-US'))
        return code if code in LANGUAGES else 'en'
    except (AttributeError, OSError):
        return 'en'


def translator_code(code, backend='google'):
    value = LANGUAGES.get(base_language(code), ('',code,code,''))[1]
    # DeepL expects ZH and PT-BR; Google uses zh-CN and pt.
    if backend == 'deepl':
        return {'zh-CN':'ZH', 'pt':'PT-BR'}.get(value, value.upper())
    return value


def ocr_tag(code):
    return LANGUAGES.get(base_language(code),('','',code,''))[2]


def tesseract_code(code):
    return LANGUAGES.get(base_language(code), ('','','',code))[3]


def installed_ocr_languages():
    if os.name != 'nt':
        return []
    try:
        from winrt.windows.media.ocr import OcrEngine
        return [(language.language_tag, language.native_name) for language in OcrEngine.available_recognizer_languages]
    except (ImportError, OSError, RuntimeError):
        return []


def available_for(code, installed):
    # Windows may resolve en-GB for an en-US request; select the installed tag.
    candidates = [tag for tag, _ in installed if base_language(tag) == code]
    preferred = ocr_tag(code)
    return preferred if preferred in candidates else (candidates[0] if candidates else None)

def source_languages(installed):
    """The UI has eleven translations; OCR sources can expand without changing that set."""
    values=[(code,entry[0]) for code,entry in LANGUAGES.items()]
    known=set(LANGUAGES)
    for tag,name in installed:
        code=base_language(tag)
        if code not in known: values.append((code,name)); known.add(code)
    return values
