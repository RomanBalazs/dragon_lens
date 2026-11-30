import pytest
from PIL import Image
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage,QPainter,QFontDatabase
from PySide6.QtWidgets import QApplication
from dragonlens.ocr import WindowsOCR
from dragonlens.languages import installed_ocr_languages,available_for
from dragonlens.overlay import draw_subtitle
from dragonlens.paths import ASSETS


def test_rendered_white_subtitle_with_blue_outline_remains_readable(manager):
    language='en'; text='We need to find a way out of here.'; expected='find a way out of here'
    app=QApplication.instance() or QApplication([])
    for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
    if not available_for(language,installed_ocr_languages()): pytest.skip('Windows OCR language pack is not available')
    options=manager.get()['overlay']
    image=QImage(1200,180,QImage.Format.Format_RGBA8888); image.fill(__import__('PySide6.QtGui',fromlist=['QColor']).QColor('black'))
    painter=QPainter(image)
    draw_subtitle(painter,QRectF(0,0,1200,180),text,options,language)
    painter.end()
    bitmap=Image.frombytes('RGBA',(image.width(),image.height()),bytes(image.bits())).convert('RGB')
    engine=WindowsOCR({'source':language,'preprocess':{'grayscale':True,'contrast':2.,'scale':2}})
    try: recognized=engine.read(bitmap)
    finally: engine.close()
    assert expected in recognized,recognized
