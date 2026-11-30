"""Unshipped foreground candidate, owned deterministic RGB only."""
from pathlib import Path
import sys,json,time
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
import numpy as np
import cv2
from PIL import Image
from probe_background245 import frame_image
from dragonlens.ocr import WindowsOCR
from dragonlens.settings import DEFAULTS
qa=ROOT/'.tools/native-verification/2.4.7';rows=[]
ocr=WindowsOCR({'source':'en','preprocess':DEFAULTS['preprocess']})
try:
    for back in ('none','translucent','opaque'):
        for frame in (4,8,16,30,35,42,58,64,71,76):
            image,eid,text,boxes=frame_image(frame,back);a=np.asarray(image)
            # Diagnostic threshold deliberately not shipped: test whether strong
            # foreground separation can recover this known failure corpus.
            mask=a.max(axis=2)>235
            halo=cv2.dilate(mask.astype('uint8'),np.ones((3,3),np.uint8)).astype(bool)
            candidates={'binary':Image.fromarray(np.where(mask,255,0).astype('uint8')).convert('RGB'),
                'colour_halo':Image.fromarray(np.where(halo[:,:,None],a,0).astype('uint8')),
                'gray_halo':Image.fromarray(np.where(halo,a.max(axis=2),0).astype('uint8')).convert('RGB')}
            for method,candidate in candidates.items():
                began=time.perf_counter();result=ocr.read_result(candidate)
                rows.append(dict(back=back,frame=frame,method=method,exact=' '.join(result.text.split())==' '.join(text.split()),
                    false_blank=bool(text and not result.text),text=result.text,ms=(time.perf_counter()-began)*1000))
                time.sleep(.075)
finally:ocr.close()
(qa/'foreground-candidate.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
for back in ('none','translucent','opaque'):
    for method in ('binary','colour_halo','gray_halo'):
        r=[x for x in rows if x['back']==back and x['method']==method];print(back,method,'exact',sum(x['exact'] for x in r),'/',len(r),'blank',sum(x['false_blank'] for x in r),flush=True)
