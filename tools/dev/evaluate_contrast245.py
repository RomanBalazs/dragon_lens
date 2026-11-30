"""Offline A/B only: select a small preprocessing candidate, never live API."""
from pathlib import Path
import sys,json,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import cv2,numpy as np
from PIL import Image,ImageOps
from probe_background245 import frame_image
from evaluate_band245 import band
from dragonlens.ocr import WindowsOCR
from dragonlens.settings import DEFAULTS
out=ROOT/'.tools/native-verification/2.4.5';data=json.loads((out/'native-background-samples.json').read_text())['rows']
ocr=WindowsOCR({'source':'en','preprocess':DEFAULTS['preprocess']});rows=[]
try:
    for sample in data:
        if sample['frame'] not in (4,8,16,30,35,42,58,71,76):continue
        image,eid,expected,boxes=frame_image(sample['frame'],sample['back']);bounds=band(image);crop=image.crop(bounds) if bounds else image
        gray=np.asarray(crop.convert('L'));smooth=cv2.GaussianBlur(gray,(3,3),0)
        kernel=np.ones((21,21),np.uint8)
        signal=np.maximum(cv2.morphologyEx(smooth,cv2.MORPH_TOPHAT,kernel),cv2.morphologyEx(smooth,cv2.MORPH_BLACKHAT,kernel))
        choices={'invert_band':ImageOps.invert(crop),
            'adaptive_band':Image.fromarray(cv2.adaptiveThreshold(smooth,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY,31,12)),
            'hat_band':Image.fromarray(np.where(signal>35,0,255).astype('uint8'))}
        for name,candidate in choices.items():
            began=time.perf_counter();result=ocr.read_result(candidate)
            rows.append(dict(back=sample['back'],frame=sample['frame'],method=name,
                exact=' '.join(result.text.split())==' '.join(expected.split()),blank=bool(expected and not result.text),text=result.text,ms=(time.perf_counter()-began)*1000))
            time.sleep(.075)
finally:ocr.close()
(out/'contrast-candidate.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
for back in ('none','translucent','opaque'):
    for name in ('invert_band','adaptive_band','hat_band'):
        group=[r for r in rows if r['back']==back and r['method']==name]
        print(back,name,len(group),'exact',sum(r['exact'] for r in group),'blank',sum(r['blank'] for r in group),flush=True)
