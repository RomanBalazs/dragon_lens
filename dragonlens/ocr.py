from __future__ import annotations
from pathlib import Path
import os
import shutil
import sys
import threading
from time import monotonic
import zipfile
from typing import Protocol
from dataclasses import dataclass
from PIL import Image, ImageEnhance, ImageOps
import pytesseract
from .languages import available_for, installed_ocr_languages, tesseract_code

_native_lock = threading.Lock()

@dataclass(frozen=True)
class OCRLine:
    text: str
    rect: tuple[float,float,float,float]

@dataclass(frozen=True)
class OCRResult:
    text: str
    lines: tuple[OCRLine,...] = ()

def original_box(box,original_size,prepared_size,rendered_size):
    """Undo Windows max-size scaling, the 12 px preprocessing border and OCR scaling."""
    x,y,w,h=box; ow,oh=original_size; pw,ph=prepared_size; rw,rh=rendered_size
    left=max(0.,(x*pw/rw-12)*ow/(pw-24)); top=max(0.,(y*ph/rh-12)*oh/(ph-24))
    right=min(ow,((x+w)*pw/rw-12)*ow/(pw-24)); bottom=min(oh,((y+h)*ph/rh-12)*oh/(ph-24))
    return left,top,max(0.,right-left),max(0.,bottom-top)


class OCRBackend(Protocol):
    def read(self, image: Image.Image) -> str: ...


def crop_region(image, region):
    w, h = image.size
    x, y = int(w * region['x']), int(h * region['y'])
    return image.crop((x, y, min(w, max(x + 1, round(w * (region['x'] + region['w'])))),
                       min(h, max(y + 1, round(h * (region['y'] + region['h']))))))


def preprocess(image, settings):
    if settings['grayscale']:
        image = ImageOps.grayscale(image)
    image = ImageEnhance.Contrast(image).enhance(settings['contrast'])
    scale = settings['scale']
    image = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.Resampling.LANCZOS)
    return ImageOps.expand(image, border=12, fill='black')


def foreground_recovery(image):
    """Keep strong bright/coloured glyphs AND their original antialiased edge.

    Only for an empty primary read. Reject large bright scenery and isolated
    speckles; dark/low-contrast glyphs keep the unmodified primary path.
    Coordinates and original RGB stroke pixels remain unchanged.
    """
    import cv2
    import numpy as np
    pixels=np.asarray(image.convert('RGB'));seed=(pixels.max(axis=2)>235).astype('uint8')
    occupancy=float(seed.mean())
    if not .0002<=occupancy<=.20:return None
    _,_,stats,_=cv2.connectedComponentsWithStats(seed,8)
    glyphs=[s for s in stats[1:] if 8<=s[3]<=min(80,image.height*.6) and 1<=s[2]<=s[3]*2.5 and s[4]>=8]
    if not 2<=len(glyphs)<=160:return None
    aligned=any(abs((a[1]+a[3]/2)-(b[1]+b[3]/2))<=max(a[3],b[3])*.45 and
        abs(a[0]-b[0])<=max(a[3],b[3])*8 for i,a in enumerate(glyphs) for b in glyphs[i+1:])
    if not aligned:return None
    halo=cv2.dilate(seed,np.ones((3,3),np.uint8)).astype(bool)
    return Image.fromarray(np.where(halo[:,:,None],pixels,0).astype('uint8'))


def tesseract_path():
    configured = os.environ.get('TESSERACT_CMD')
    if configured:
        return configured
    bundle = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
    archive = bundle / 'ocr-runtime.zip'
    if archive.is_file():
        with _native_lock:
            target = bundle / 'tesseract'
            if not (target / '.ready').is_file():
                target.mkdir(parents=True, exist_ok=True)
                # This archive is created locally by our build, with fixed members.
                with zipfile.ZipFile(archive) as package:
                    package.extractall(target)
                (target / '.ready').touch()
    candidates = [bundle / 'tesseract' / 'tesseract.exe',
                  Path(__file__).resolve().parent.parent / '.tools' / 'tesseract' / 'tesseract.exe']
    return next((str(p) for p in candidates if p.exists()), shutil.which('tesseract') or 'tesseract')


def native_data_path(path):
    # pytesseract preserves quotes in Windows config arguments; use the Windows
    # short path when available so spaces and accented folder names remain safe.
    if os.name == 'nt':
        import ctypes
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer)):
            return buffer.value
    return str(path)


class TesseractOCR:
    name='Tesseract'
    def __init__(self, config):
        self.config = config
        pytesseract.pytesseract.tesseract_cmd = tesseract_path()

    def read(self, image):
        cmd = Path(pytesseract.pytesseract.tesseract_cmd)
        data = cmd.parent / 'tessdata'
        options = f'--psm {int(self.config["psm"])}'
        if data.exists():
            os.environ['TESSDATA_PREFIX'] = native_data_path(data)
        return pytesseract.image_to_string(preprocess(image, self.config['preprocess']),
                                           lang=self.config['lang'], config=options,
                                           timeout=self.config['timeout_sec']).strip()

    def read_result(self,image):
        processed=preprocess(image,self.config['preprocess'])
        data_dir=Path(pytesseract.pytesseract.tesseract_cmd).parent/'tessdata'
        if data_dir.exists(): os.environ['TESSDATA_PREFIX']=native_data_path(data_dir)
        data=pytesseract.image_to_data(processed,lang=self.config['lang'],config=f'--psm {self.config["psm"]}',
              timeout=self.config['timeout_sec'],output_type=pytesseract.Output.DICT)
        groups={}
        for i,text in enumerate(data['text']):
            if not text.strip() or float(data['conf'][i])<0: continue
            key=tuple(data[k][i] for k in ('block_num','par_num','line_num'))
            groups.setdefault(key,[]).append((text,data['left'][i],data['top'][i],data['width'][i],data['height'][i]))
        lines=[]
        for words in groups.values():
            x=min(w[1] for w in words); y=min(w[2] for w in words)
            right=max(w[1]+w[3] for w in words); bottom=max(w[2]+w[4] for w in words)
            lines.append(OCRLine(' '.join(w[0] for w in words),original_box((x,y,right-x,bottom-y),image.size,processed.size,processed.size)))
        return OCRResult('\n'.join(l.text for l in lines),tuple(lines))


class EasyOCR:
    def __init__(self, config):
        try:
            import easyocr
        except ImportError:
            raise RuntimeError('EasyOCR nincs telepítve; az EXE a Tesseract motort tartalmazza') from None
        self.reader = easyocr.Reader(['en'], gpu=False)
        self.config = config

    def read(self, image):
        import numpy as np
        return ' '.join(self.reader.readtext(np.array(preprocess(image, self.config['preprocess'])), detail=0))


class WindowsOCR:
    name='Windows OCR'

    def __init__(self,config):
        import asyncio
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        self.loop=asyncio.new_event_loop()
        self.config=config
        tag=available_for(config['source'],installed_ocr_languages())
        if not tag: raise RuntimeError('OCR language pack is not installed')
        self.engine=OcrEngine.try_create_from_language(Language(tag))
        if self.engine is None: raise RuntimeError('Windows OCR is unavailable')
        self.maximum=OcrEngine.max_image_dimension

    async def recognize(self,image):
        from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat,BitmapAlphaMode
        from winrt.windows.storage.streams import Buffer
        original_size=image.size
        image=preprocess(image,self.config['preprocess']).convert('RGBA'); prepared_size=image.size
        if max(image.size)>self.maximum: image.thumbnail((self.maximum,self.maximum),Image.Resampling.LANCZOS)
        pixels=image.tobytes('raw','BGRA')
        buffer=Buffer(len(pixels)); buffer.length=len(pixels)
        memoryview(buffer)[:]=pixels
        bitmap=SoftwareBitmap(BitmapPixelFormat.BGRA8,image.width,image.height,BitmapAlphaMode.IGNORE)
        try:
            bitmap.copy_from_buffer(buffer)
            result=await self.engine.recognize_async(bitmap)
            lines=[]
            for line in result.lines:
                boxes=[word.bounding_rect for word in line.words]
                if not boxes: continue
                x=min(b.x for b in boxes); y=min(b.y for b in boxes)
                right=max(b.x+b.width for b in boxes); bottom=max(b.y+b.height for b in boxes)
                lines.append(OCRLine(line.text,original_box((x,y,right-x,bottom-y),original_size,prepared_size,image.size)))
            return OCRResult('\n'.join(line.text for line in lines),tuple(lines))
        finally: bitmap.close()

    def read(self,image):
        return self.read_result(image).text

    def read_result(self,image): return self.loop.run_until_complete(self.recognize(image))

    def close(self): self.loop.close()


class AutoOCR:
    def __init__(self,config):
        import logging
        self.config=config; self.fallback=None;self.recovery_times=[]
        try: self.primary=WindowsOCR(config)
        except (ImportError,OSError,RuntimeError):
            logging.getLogger(__name__).warning('Windows OCR unavailable; testing Tesseract fallback')
            self.primary=None
        self.name='Windows OCR' if self.primary else 'Tesseract'

    def read(self,image):
        if self.primary:
            try:
                text=self.primary.read(image); self.name=self.primary.name; return text
            except (OSError,RuntimeError): pass
        if self.fallback is None:
            self.fallback=TesseractOCR({'lang':tesseract_code(self.config['source']),'psm':6,
                                       'timeout_sec':5,'preprocess':self.config['preprocess']})
        self.name='Tesseract (fallback)'
        return self.fallback.read(image)

    def close(self):
        if self.primary: self.primary.close()

    def read_result(self,image):
        if self.primary:
            try:
                result=self.primary.read_result(image); self.name=self.primary.name
            except (OSError,RuntimeError): pass
            else:
                if result.text.strip():return result
                now=monotonic()
                self.recovery_times=[stamp for stamp in self.recovery_times if now-stamp<.5]
                # Two corroborating recovery reads can establish a caption;
                # thereafter at most two extra reads per rolling500ms window.
                if len(self.recovery_times)<2:
                    candidate=foreground_recovery(image)
                    if candidate is not None:
                        self.recovery_times.append(now)
                        try:recovered=self.primary.read_result(candidate)
                        except (OSError,RuntimeError):return result
                        if recovered.text.strip():return recovered
                return result
        if self.fallback is None:
            self.fallback=TesseractOCR({'lang':tesseract_code(self.config['source']),'psm':6,'timeout_sec':5,'preprocess':self.config['preprocess']})
        self.name='Tesseract (fallback)'; return self.fallback.read_result(image)


def create_backend(config):
    if config['backend']=='windows': return AutoOCR(config)
    return TesseractOCR({'lang':tesseract_code(config['source']),'psm':6,
                         'timeout_sec':5,'preprocess':config['preprocess']})
