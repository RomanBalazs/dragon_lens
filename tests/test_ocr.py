from pathlib import Path
import shutil
import pytest
from dragonlens.ocr import TesseractOCR, crop_region, tesseract_path


def test_saved_image_is_recognized_with_real_tesseract(manager, tmp_path):
    if not (Path(tesseract_path()).is_file() or shutil.which(tesseract_path())):
        pytest.skip('Optional native Tesseract integration test: motor not installed')
    from PIL import ImageDraw,ImageFont
    image = __import__('PIL.Image',fromlist=['Image']).new('RGB',(1000,160),'black')
    ImageDraw.Draw(image).text((30,40),'We need to find a way out of here.',font=ImageFont.truetype('arial.ttf',32),fill='white')
    fixture = tmp_path / 'saved-subtitle.png'
    image.save(fixture)
    from PIL import Image
    config={'lang':'eng','psm':6,'timeout_sec':5,'preprocess':manager.get()['preprocess']}
    with Image.open(fixture) as restored:
        text=TesseractOCR(config).read(restored)
    assert text=='We need to find a way out of here.'
