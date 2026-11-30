import json
from .languages import LANGUAGES, detect_ui_language
from .paths import LOCALES


class I18n:
    def __init__(self, code='auto', folder=None):
        self.folder = folder or LOCALES
        self.english = json.loads((self.folder/'en.json').read_text(encoding='utf-8'))
        self.set_language(code)

    def set_language(self, code):
        self.code = detect_ui_language() if code == 'auto' else code
        if self.code not in LANGUAGES:
            self.code = 'en'
        self.values = json.loads((self.folder/f'{self.code}.json').read_text(encoding='utf-8'))

    def __call__(self, key, **kwargs):
        return self.values.get(key, self.english.get(key, key)).format(**kwargs)
