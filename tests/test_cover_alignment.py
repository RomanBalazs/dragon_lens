"""Physical-pixel cover/ink measurements, including the native overlay DPI path."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import copy

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dragonlens.ocr import OCRLine, WindowsOCR, original_box, preprocess
from dragonlens.region_analysis import cover_geometry


def synthetic_subtitle():
    image = Image.new('RGB', (1024, 224), '#111923')
    font = ImageFont.truetype(str(ROOT / 'dragonlens/assets/Inter.ttf'), 36)
    ImageDraw.Draw(image).text((196, 142), 'Stay close. We must leave now.',
                               font=font, fill='white')
    return image


@pytest.mark.parametrize('dpi', [1., 1.25, 1.5])
def test_real_ocr_cover_and_rendered_ink_alignment(dpi):
    env = dict(os.environ, QT_SCALE_FACTOR='1')
    probe = subprocess.run([sys.executable, __file__, '--probe'], cwd=ROOT,
                           env=env, capture_output=True, text=True, timeout=30)
    assert probe.returncode == 0, probe.stderr
    env['QT_SCALE_FACTOR'] = str(dpi / float(probe.stdout.strip()))
    result = subprocess.run([sys.executable, __file__, '--measure'], cwd=ROOT,
                            env=env, capture_output=True, text=True, timeout=40)
    assert result.returncode == 0, result.stdout + result.stderr
    line = next(s for s in result.stdout.splitlines() if s.startswith('MEASUREMENT '))
    measured = json.loads(line.removeprefix('MEASUREMENT '))
    print(line, flush=True)
    assert measured['dpi'] == pytest.approx(dpi)
    assert 'Stay close' in measured['ocr_text']
    assert measured['image_size'] == [1024, 224]
    assert measured['cover_screen'] == measured['expected_cover_screen']
    assert len(measured['cover_paints']) == 1, 'A single OCR line must be covered once'
    assert measured['cover_paints'][0] == pytest.approx([0, 0, *measured['cover_screen'][2:]])
    assert max(map(abs, measured['offset_px'])) <= 2 * dpi, measured
    cx, cy, cw, ch = measured['cover_screen']
    tx, ty, tw, th = measured['text_screen']
    assert cx <= tx < tx + tw <= cx + cw
    assert cy <= ty < ty + th <= cy + ch


@pytest.mark.parametrize('rendered', [(1024, 224), (512, 112), (256, 56)])
def test_preprocessing_border_and_optional_ocr_resize_are_undone_once(rendered):
    sx, sy = rendered[0] / 1024, rendered[1] / 224
    box = (32 * sx, 52 * sy, 200 * sx, 40 * sy)
    assert original_box(box, (500, 100), (1024, 224), rendered) == pytest.approx((10, 20, 100, 20))
    assert preprocess(Image.new('RGB', (500, 100)),
                      dict(grayscale=True, contrast=2., scale=2)).size == (1024, 224)


@pytest.fixture
def qt():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def render_cover(rectangle, text, options, language):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter
    from dragonlens.overlay import draw_subtitle
    raster = QImage(rectangle[2], rectangle[3], QImage.Format.Format_RGBA8888)
    raster.fill(Qt.GlobalColor.transparent)
    fills = []

    class RecordingPainter(QPainter):
        def fillRect(self, rectangle, color):
            fills.append(rectangle.getRect())
            super().fillRect(rectangle, color)

    painter = RecordingPainter(raster)
    draw_subtitle(painter, QRectF(*rectangle), text, options, language)
    painter.end()
    return raster, fills


def test_distinct_ocr_lines_each_get_one_cover_and_gap_stays_transparent(qt):
    from dragonlens.settings import DEFAULTS
    lines = (OCRLine('First line', (20, 30, 180, 28)),
             OCRLine('Second line', (60, 100, 230, 28)))
    screen, boxes = cover_geometry((-300, 240, 1024, 224), lines)
    assert screen == (-284, 266, 278, 106)
    assert boxes == [(0, 0, 188, 36), (40, 70, 238, 36)]
    options = dict(DEFAULTS['overlay'], _tight_cover=True, _cover_boxes=boxes)
    raster, fills = render_cover((0, 0, *screen[2:]),
                                 'Maradj közel, hamarosan továbbindulunk együtt.', options, 'hu')
    assert fills == boxes
    assert raster.pixelColor(1, 1).alpha() == 255
    assert raster.pixelColor(1, 60).alpha() == 0
    assert raster.pixelColor(270, 1).alpha() == 0
    rgba = np.frombuffer(raster.bits(), dtype=np.uint8).reshape(106, 278, 4)
    ink = (rgba[:, :, :3].min(axis=2) >= 180) & (rgba[:, :, 3] > 100)
    covered = np.zeros(ink.shape, dtype=bool)
    for x, y, w, h in boxes:
        covered[y:y+h, x:x+w] = True
        yy, xx = np.where(ink[y:y+h, x:x+w])
        assert len(xx)
        assert abs((xx.min() + xx.max() + 1) / 2 - w / 2) <= 2
        assert abs((yy.min() + yy.max() + 1) / 2 - h / 2) <= 2
    assert not (ink & ~covered).any(), 'Translated glyphs must not spill between OCR-line covers'


@pytest.mark.parametrize('text,language', [
    ('STAY CLOSE', 'en'), ('Árvíztűrő tükörfúrógép, győzz!', 'hu'),
    ('المغامرة تبدأ هنا', 'ar'),
])
def test_tight_cover_centres_shaped_ink_and_does_not_change_style(qt, text, language):
    from PySide6.QtGui import QFontDatabase
    from dragonlens.settings import DEFAULTS
    for font in ('Inter.ttf', 'NotoSansArabic.ttf'):
        QFontDatabase.addApplicationFont(str(ROOT / 'dragonlens/assets' / font))
    options = dict(DEFAULTS['overlay'], _tight_cover=True, _cover_boxes=[(0, 0, 360, 45)],
                   align='left', vertical_align='bottom', italic=True)
    before = copy.deepcopy(options)
    raster, fills = render_cover((0, 0, 360, 45), text, options, language)
    rgba = np.frombuffer(raster.bits(), dtype=np.uint8).reshape(45, 360, 4)
    yy, xx = np.where((rgba[:, :, :3].min(axis=2) >= 180) & (rgba[:, :, 3] > 100))
    assert len(xx)
    assert abs((xx.min() + xx.max() + 1) / 2 - 180) <= 2
    assert abs((yy.min() + yy.max() + 1) / 2 - 22.5) <= 2
    assert fills == [(0, 0, 360, 45)]
    assert options == before


def measure_native_overlay():
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFontDatabase, QImage, QPainter
    from dragonlens import overlay
    from dragonlens.settings import DEFAULTS

    QFontDatabase.addApplicationFont(str(ROOT / 'dragonlens/assets/Inter.ttf'))
    image = synthetic_subtitle()
    backend = WindowsOCR(dict(source='en', preprocess=dict(grayscale=True, contrast=2., scale=2)))
    try:
        result = backend.read_result(image)
    finally:
        backend.close()
    assert len(result.lines) == 1, result
    window = overlay.OverlayWindow()
    dpi = window.devicePixelRatioF()
    # A client origin with title-bar/border offset, plus the ROI's client offset.
    origin = (round((-200 + 9 + 28) * dpi), round((100 + 31 + 360) * dpi))
    region = (*origin, *image.size)
    cover, boxes = cover_geometry(region, result.lines)
    bx, by, bw, bh = result.lines[0].rect
    expected = (origin[0] + math.floor(bx) - 4, origin[1] + math.floor(by) - 4,
                math.ceil(bx + bw) - math.floor(bx) + 8,
                math.ceil(by + bh) - math.floor(by) + 8)
    options = dict(DEFAULTS['overlay'], _tight_cover=True, _cover_boxes=boxes)
    window.present_region(dict(translation='Maradj közel. Most indulnunk kell.'), cover, options, 'hu')
    app.processEvents()
    raster = QImage(cover[2], cover[3], QImage.Format.Format_RGBA8888)
    raster.setDevicePixelRatio(dpi)
    raster.fill(Qt.GlobalColor.transparent)
    fills = []

    class RecordingPainter(QPainter):
        def __init__(self, widget):
            super().__init__(raster)

        def fillRect(self, rectangle, color):
            if color!=Qt.GlobalColor.transparent:
                r = self.deviceTransform().mapRect(QRectF(rectangle))
                fills.append([r.x(), r.y(), r.width(), r.height()])
            super().fillRect(rectangle, color)

    original = overlay.QPainter
    try:
        overlay.QPainter = RecordingPainter
        window.paintEvent(None)
    finally:
        overlay.QPainter = original
        window.hide()
        window.deleteLater()
    pixels = np.frombuffer(raster.bits(), dtype=np.uint8).reshape(raster.height(), raster.bytesPerLine())
    rgba = pixels[:, :raster.width() * 4].reshape(raster.height(), raster.width(), 4)
    yy, xx = np.where((rgba[:, :, :3].min(axis=2) >= 180) & (rgba[:, :, 3] > 100))
    assert len(xx), ('No white translated glyphs rendered', window.rect().getRect(), cover, fills)
    text = (cover[0] + int(xx.min()), cover[1] + int(yy.min()),
            int(xx.max() - xx.min() + 1), int(yy.max() - yy.min() + 1))
    delta = [text[0] + text[2] / 2 - cover[0] - cover[2] / 2,
             text[1] + text[3] / 2 - cover[1] - cover[3] / 2]
    return dict(dpi=dpi, image_size=image.size, ocr_text=result.text,
                ocr_box=result.lines[0].rect, cover_screen=cover,
                expected_cover_screen=expected, text_screen=text,
                offset_px=delta, cover_paints=fills)


if __name__ == '__main__':
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    if '--probe' in sys.argv:
        print(app.primaryScreen().devicePixelRatio())
    elif '--measure' in sys.argv:
        print('MEASUREMENT ' + json.dumps(measure_native_overlay()), flush=True)
