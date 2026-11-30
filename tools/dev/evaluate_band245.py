"""Bounded offline candidate evaluation on owned, already captured RGB frames."""
from pathlib import Path
import sys,json,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import cv2,numpy as np
from probe_background245 import frame_image
from dragonlens.ocr import WindowsOCR
from dragonlens.settings import DEFAULTS

def band(image):
    gray=np.asarray(image.convert('L'));h,w=gray.shape
    edge=(np.abs(cv2.Laplacian(gray,cv2.CV_32F))>110).astype('uint8')
    count,labels,stats,centres=cv2.connectedComponentsWithStats(edge,8)
    chars=[]
    for x,y,cw,ch,area in stats[1:]:
        if 7<=ch<=min(90,h*.55) and 2<=cw<=ch*3 and area>=ch*.8 and area<cw*ch*.95:
            chars.append((int(x),int(y),int(cw),int(ch)))
    groups=[]
    for rect in sorted(chars,key=lambda r:r[1]+r[3]/2):
        x,y,cw,ch=rect;centre=y+ch/2
        group=next((g for g in groups if abs(centre-np.median([r[1]+r[3]/2 for r in g]))<=max(5,ch*.4)),None)
        if group is None:groups.append([rect])
        else:group.append(rect)
    candidates=[]
    for group in groups:
        if len(group)<2:continue
        heights=[r[3] for r in group]
        if np.median(heights)<10 or max(heights)>np.median(heights)*2.2:continue
        l=min(r[0] for r in group);r=max(r[0]+r[2] for r in group)
        if r-l<15 or len(group)/max(1,r-l)<.012:continue
        candidates.append(group)
    if not candidates:return None
    primary=max(candidates,key=lambda g:sum(r[3] for r in g))
    typical=np.median([r[3] for r in primary]);credible=[]
    for group in candidates:
        if np.median([r[3] for r in group])>=typical*.65:credible.extend(group)
    if not credible:return None
    top=max(0,min(r[1] for r in credible)-10);bottom=min(h,max(r[1]+r[3] for r in credible)+10)
    left=max(0,min(r[0] for r in credible)-20);right=min(w,max(r[0]+r[2] for r in credible)+20)
    if bottom-top>h*.85 or bottom-top<16:return None
    return (left,top,right,bottom)

if __name__=='__main__':
    out=ROOT/'.tools/native-verification/2.4.5';raw=json.loads((out/'native-background-samples.json').read_text())['rows']
    ocr=WindowsOCR({'source':'en','preprocess':DEFAULTS['preprocess']});results=[]
    try:
        for row in raw:
            if row['frame'] not in (4,8,12,16,20,30,35,42,50,58,64,71,76):continue
            image,eid,text,boxes=frame_image(row['frame'],row['back']);rectangle=band(image)
            began=time.perf_counter();result=ocr.read_result(image.crop(rectangle) if rectangle else image)
            results.append(dict(back=row['back'],frame=row['frame'],band=rectangle,raw_exact=row['exact'],raw_blank=row['false_blank'],
                focused_exact=' '.join(result.text.split())==' '.join(text.split()),focused_blank=bool(text and not result.text),
                text=result.text,ms=(time.perf_counter()-began)*1000))
            time.sleep(.075)
    finally:ocr.close()
    (out/'band-candidate.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    for back in ('none','translucent','opaque'):
        rows=[r for r in results if r['back']==back]
        print(back,len(rows),'raw',sum(r['raw_exact'] for r in rows),'focused',sum(r['focused_exact'] for r in rows),
            'raw blank',sum(r['raw_blank'] for r in rows),'focused blank',sum(r['focused_blank'] for r in rows),flush=True)
