"""Bounded empty-read recovery without OCR engines, HTTP or user pixels."""
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from dragonlens import ocr as module
from dragonlens.ocr import OCRResult,AutoOCR,foreground_recovery

def glyph_image():
    image=Image.new('RGB',(640,90),(80,110,145));font=ImageFont.truetype(str(Path(__file__).resolve().parents[1]/'dragonlens/assets/Inter.ttf'),30)
    ImageDraw.Draw(image).text((20,20),'Maya: Do not open gate 101.',font=font,fill=(75,220,255),stroke_width=1,stroke_fill=(5,8,13))
    return image

def backend(monkeypatch,primary):
    monkeypatch.setattr(module,'WindowsOCR',lambda _:primary)
    return AutoOCR({'source':'en','preprocess':{}})

def test_rgb_and_antialias_preserved_instead_of_binarizing_coloured_speaker_punctuation():
    image=glyph_image();candidate=foreground_recovery(image)
    assert candidate is not None and candidate.size==image.size
    original=np.asarray(image);clean=np.asarray(candidate)
    seed=original.max(axis=2)>235
    assert np.array_equal(original[seed],clean[seed])
    assert not clean[0,0].any() and len(np.unique(clean.reshape(-1,3),axis=0))>10

def test_empty_or_large_bright_scenery_does_not_trigger_recovery():
    for colour in ('black','white',(220,220,220)):
        assert foreground_recovery(Image.new('RGB',(640,90),colour)) is None
    noise=Image.new('RGB',(640,90));draw=ImageDraw.Draw(noise)
    for x in range(0,640,10):draw.point((x,40),fill='white')
    assert foreground_recovery(noise) is None

def test_positive_primary_text_never_does_a_second_pass(monkeypatch):
    class Primary:
        name='Windows OCR'
        def __init__(self):self.calls=0
        def read_result(self,image):self.calls+=1;return OCRResult('No!')
    primary=Primary();driver=backend(monkeypatch,primary)
    monkeypatch.setattr(module,'foreground_recovery',lambda _:(_ for _ in ()).throw(AssertionError('Extra pass')))
    for _ in range(12):assert driver.read_result(glyph_image()).text=='No!'
    assert primary.calls==12

def test_recovery_has_two_read_budget_per_rolling_half_second(monkeypatch):
    image=glyph_image();now=[0.];calls=[]
    class Primary:
        name='Windows OCR'
        def read_result(self,crop):
            calls.append(crop is image);return OCRResult('' if crop is image else 'Maya: Do not open gate 101.')
    driver=backend(monkeypatch,Primary());monkeypatch.setattr(module,'monotonic',lambda:now[0])
    assert driver.read_result(image).text
    now[0]=.1;assert driver.read_result(image).text
    now[0]=.2;assert not driver.read_result(image).text
    now[0]=.499;assert not driver.read_result(image).text
    assert len(calls)==6
    now[0]=.5;assert driver.read_result(image).text
    assert len(calls)==8

def test_failed_optional_recovery_keeps_valid_primary_observation(monkeypatch):
    image=glyph_image()
    class Primary:
        name='Windows OCR'
        def read_result(self,crop):
            if crop is image:return OCRResult('')
            raise RuntimeError('owned optional recovery error')
    driver=backend(monkeypatch,Primary())
    assert driver.read_result(image)==OCRResult('') and driver.fallback is None
