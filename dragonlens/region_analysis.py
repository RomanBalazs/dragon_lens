"""Frame change detection, line geometry and session-only game style estimation."""
import hashlib,time
from collections import Counter
from dataclasses import dataclass
import cv2
import numpy as np

def crop_hash(image):
    # Reject low-contrast scenery motion, retaining bright and dark glyph edges.
    # A periodic full OCR in the caller catches changes below this threshold.
    gray=np.asarray(image.convert('L'))
    edges=np.abs(cv2.Laplacian(gray,cv2.CV_32F))>60
    features=((gray>160)|edges).astype('uint8')*255
    small=cv2.resize(features,(192,48),interpolation=cv2.INTER_AREA)
    return hashlib.blake2b((small//32).tobytes(),digest_size=12).digest()

def line_rect(line,width,height,coverage=True):
    rect=getattr(line,'cover_rect',None) if coverage else None
    rect=rect or (line.rect if hasattr(line,'rect') else line)
    reference=getattr(line,'reference_size',None)
    if reference:
        sx,sy=width/reference[0],height/reference[1]
        return rect[0]*sx,rect[1]*sy,rect[2]*sx,rect[3]*sy
    return rect

def cover_geometry(region_rect,lines,margin=4,coverage=True):
    # Coordinate chain: original_box undoes OCR resize/scale and its 12 px border
    # once, leaving crop-local physical pixels. region_rect already includes the
    # physical client-to-screen origin (window frame/DPI included by ClientToScreen).
    # Add that origin once; return physical screen bounds and physical local boxes.
    # SetWindowPos uses those bounds; the overlay painter cancels Qt's DPR once,
    # so glyphs, the four-pixel cover margin and cover boxes share physical pixels.
    x,y,w,h=region_rect; boxes=[]
    for line in lines:
        bx,by,bw,bh=line_rect(line,w,h,coverage)
        left=max(0,int(np.floor(bx))-margin); top=max(0,int(np.floor(by))-margin)
        right=min(w,int(np.ceil(bx+bw))+margin); bottom=min(h,int(np.ceil(by+bh))+margin)
        if right>left and bottom>top: boxes.append((x+left,y+top,right-left,bottom-top))
    if not boxes: return None,[]
    left=min(b[0] for b in boxes); top=min(b[1] for b in boxes)
    right=max(b[0]+b[2] for b in boxes); bottom=max(b[1]+b[3] for b in boxes)
    return (left,top,right-left,bottom-top),[(b[0]-left,b[1]-top,b[2],b[3]) for b in boxes]


def subtitle_model(region_rect,lines,options):
    """One physical-pixel geometry contract for local, preview and OBS adapters.

    Original glyph removal is opaque +4 px; the independently translucent
    decoration extends another four pixels. Search bounds never become a slab.
    """
    options=dict(options)
    if options['mode']!='cover': return region_rect,options
    rect,decoration=cover_geometry(region_rect,lines,8)
    if rect is None:return None,options
    original,boxes=cover_geometry(region_rect,lines,4)
    dx=original[0]-rect[0];dy=original[1]-rect[1]
    options.update(_tight_cover=True,_cover_boxes=decoration,
        _removal_boxes=[(x+dx,y+dy,w,h) for x,y,w,h in boxes])
    anchor,layout=cover_geometry(region_rect,lines,4,coverage=False)
    options['_layout_boxes']=caption_rows([(x+anchor[0]-rect[0],y+anchor[1]-rect[1],w,h) for x,y,w,h in layout])
    options['_layout_flow_box']=_bounds(options['_layout_boxes'])
    if options.get('_auto_style') and options.get('_source_size'):
        options['font_size_px']=max(8,min(120,round(options['font_size_px']*region_rect[3]/options['_source_size'][1])))
    return rect,options

def lab(rgb):
    return cv2.cvtColor(np.asarray(rgb,dtype=np.float32).reshape(1,-1,3)/255,cv2.COLOR_RGB2Lab).reshape(-1,3)

def hexcolor(rgb): return '#'+''.join(f'{int(np.clip(round(v),0,255)):02X}' for v in rgb)

def estimate_style(image,lines,ratio=.8):
    if not lines: return None
    pixels=np.asarray(image.convert('RGB')); height,width=pixels.shape[:2]; samples=[]; backgrounds=[]; heights=[]; bold=[]; outlines=[]
    for line in lines:
        x,y,w,h=line.rect if hasattr(line,'rect') else line
        l=max(0,int(x)); t=max(0,int(y)); r=min(width,int(np.ceil(x+w))); b=min(height,int(np.ceil(y+h)))
        if r-l<3 or b-t<3: continue
        padded=pixels[max(0,t-3):min(height,b+3),max(0,l-3):min(width,r+3)]
        border=np.concatenate((padded[:2].reshape(-1,3),padded[-2:].reshape(-1,3),padded[:, :2].reshape(-1,3),padded[:,-2:].reshape(-1,3)))
        bg=np.median(border,axis=0); backgrounds.append(bg); patch=pixels[t:b,l:r]; flat=patch.reshape(-1,3)
        delta=np.linalg.norm(lab(flat)-lab(bg)[0],axis=1).reshape(patch.shape[:2])
        mask=(delta>=25).astype('uint8'); candidates=flat[mask.reshape(-1)>0]
        if not .015<=float(mask.mean())<=.60:continue # Broad scenery is not credible glyph evidence.
        if len(candidates)<4: continue
        quantized=(candidates//8)*8
        mode=Counter(map(tuple,quantized.tolist())).most_common(1)[0][0]
        matching=np.max(np.abs(candidates.astype(float)-np.asarray(mode)-3.5),axis=1)<9
        fg=np.median(candidates[matching],axis=0) if matching.any() else np.median(candidates,axis=0)
        samples.append(fg); heights.append(h)
        fgmask=(np.linalg.norm(lab(flat)-lab(fg)[0],axis=1).reshape(mask.shape)<12).astype('uint8')
        distances=cv2.distanceTransform(fgmask,cv2.DIST_L2,3)
        bold.append(2*float(np.percentile(distances[distances>0],75))/max(1,h)>.095 if (distances>0).any() else False)
        ring=(cv2.dilate(fgmask,np.ones((3,3),np.uint8))-fgmask)>0
        ringpix=patch[ring]
        if len(ringpix)>4:
            colors=(ringpix//8)*8; mode=Counter(map(tuple,colors.tolist())).most_common(1)[0][0]
            color=np.median(ringpix[np.all(colors==mode,axis=1)],axis=0)
            if np.linalg.norm(lab(color)[0]-lab(bg)[0])>=12 and np.linalg.norm(lab(color)[0]-lab(fg)[0])>=12: outlines.append(color)
    if not samples: return None
    return {'background_color':hexcolor(np.median(backgrounds,axis=0)),'text_color':hexcolor(np.median(samples,axis=0)),
       '_glyph_height':float(np.median(heights)),'_confidence':min(1.,len(samples)/max(1,len(lines))),
       'font_size_px':max(12,min(120,round(float(np.median(heights))*ratio))),
       'font_weight':700 if sum(bold)>=len(bold)/2 else 400,'outline_enabled':bool(outlines),
       'outline_color':hexcolor(np.median(outlines,axis=0)) if outlines else '#000000',
       'outline_width_px':1 if outlines else 0,'align':'center','vertical_align':'center'}

class StyleStability:
    def __init__(self): self.candidate=None; self.count=0; self.applied=None; self.last=-1e9
    def feed(self,style,now=None):
        now=time.monotonic() if now is None else now
        if style==self.candidate: self.count+=1
        else: self.candidate=style; self.count=1
        if style and self.count>=3 and now-self.last>=1:
            self.applied=dict(style); self.last=now
        return self.applied

def effective_style(config,inferred):
    result=dict(config['overlay'])
    if config['game_style_enabled'] and not config['style_manual_override'] and inferred and inferred.get('_confidence',1)>=.5:
        result.update(inferred)
        result['_auto_style']=True
        if '_glyph_height' in inferred: result['font_size_px']=max(8,min(120,round(inferred['_glyph_height']*config['style_size_ratio'])))
    return result


@dataclass(frozen=True)
class CaptionLine:
    rect:tuple
    cover_rect:tuple
    reference_size:tuple

def glyph_threshold(image,lines):
    pixels=np.asarray(image.convert('RGB'));contrasts=[]
    for line in lines:
        x,y,w,h=line_rect(line,image.width,image.height)
        patch=pixels[max(0,int(y)):min(image.height,int(y+h)+1),max(0,int(x)):min(image.width,int(x+w)+1)]
        if patch.size:contrasts.append(float(np.max(np.percentile(patch.reshape(-1,3),95,axis=0)-np.percentile(patch.reshape(-1,3),5,axis=0))))
    return max(4.,min(100.,float(np.median(contrasts))*1.5)) if contrasts else 100.

def glyph_pattern(image,lines=None,threshold=100):
    pixels=np.asarray(image.convert('RGB'))
    strength=np.maximum.reduce([np.abs(cv2.Laplacian(pixels[:,:,channel],cv2.CV_32F)) for channel in range(3)])
    edges=(strength>threshold).astype('uint8')*255
    if lines is not None:
        mask=np.zeros(pixels.shape[:2],np.uint8)
        for line in lines:
            x,y,w,h=line_rect(line,image.width,image.height)
            l,t=max(0,int(x)-2),max(0,int(y)-2);r,b=min(image.width,int(x+w)+3),min(image.height,int(y+h)+3)
            if r>l and b>t:mask[t:b,l:r]=1
        edges*=mask
    return (cv2.resize(edges,(320,64),interpolation=cv2.INTER_AREA)>40).astype('uint8')

def unread_glyphs_present(image,reference,observed,lines):
    """Positive pixel evidence for a clipped OCR line, not an OCR confidence."""
    covered=np.zeros((image.height,image.width),np.uint8)
    for line in lines:
        x,y,w,h=line_rect(line,image.width,image.height)
        l,t=max(0,int(x)-4),max(0,int(y)-4);r,b=min(image.width,int(x+w)+5),min(image.height,int(y+h)+5)
        if r>l and b>t:covered[t:b,l:r]=1
    outside=reference*(cv2.resize(covered,(320,64),interpolation=cv2.INTER_NEAREST)==0)
    return bool(outside.sum()>=max(12,reference.sum()*.15) and (outside*observed).sum()/max(1,int(outside.sum()))>=.8)

def _union(a,b):
    l,t=min(a[0],b[0]),min(a[1],b[1]);r=max(a[0]+a[2],b[0]+b[2]);bottom=max(a[1]+a[3],b[1]+b[3])
    return (l,t,r-l,bottom-t)

def _bounds(boxes):
    result=boxes[0]
    for box in boxes[1:]:result=_union(result,box)
    return result

def caption_rows(boxes):
    """Join OCR fragments on the same physical row, including coloured prefixes."""
    rows=[]
    for box in sorted(boxes,key=lambda b:(b[1]+b[3]/2,b[0])):
        target=next((i for i,row in enumerate(rows)
            if min(row[1]+row[3],box[1]+box[3])-max(row[1],box[1])>=.55*min(row[3],box[3])
            and abs(row[1]+row[3]/2-box[1]-box[3]/2)<=.7*max(row[3],box[3])),None)
        if target is None:rows.append(tuple(box))
        else:rows[target]=_union(rows[target],box)
    return tuple(rows)

def representative_lines(samples):
    samples=[tuple(tuple(line.rect if hasattr(line,'rect') else line) for line in lines) for lines in samples if lines]
    if not samples:return ()
    count=len(samples[-1]);samples=[lines for lines in samples if len(lines)==count][-5:]
    return tuple(tuple(float(np.median([lines[j][i] for lines in samples])) for i in range(4)) for j in range(count))

class CaptionGeometry:
    """Freeze layout/style for an identity; coverage may grow independently."""
    def __init__(self,lines,size,style=None):
        self.size=tuple(size);self.layout=tuple(tuple(line.rect if hasattr(line,'rect') else line) for line in lines)
        self.home=self.layout;self.cover=self.layout;self.style=dict(style,_source_size=self.size) if style else None
        self.geometry_revision=0;self.style_revision=int(bool(style));self.refined=bool(style)
        self.motion=None;self.motion_since=None;self.motion_samples=[]
    @property
    def lines(self):return tuple(CaptionLine(rect,cover,self.size) for rect,cover in zip(self.layout,self.cover))
    def observe(self,lines,size,now,style=None,source_height=1080):
        if tuple(size)!=self.size:
            sx,sy=size[0]/self.size[0],size[1]/self.size[1]
            scale=lambda boxes:tuple((x*sx,y*sy,w*sx,h*sy) for x,y,w,h in boxes)
            self.layout=scale(self.layout);self.home=scale(self.home);self.cover=scale(self.cover)
            if self.style:
                self.style=dict(self.style,_source_size=tuple(size))
                for key in ('font_size_px','_glyph_height'):
                    if key in self.style:self.style[key]*=sy
                if 'font_size_px' in self.style:self.style['font_size_px']=max(8,min(120,round(self.style['font_size_px'])))
                self.style_revision+=1
            self.size=tuple(size);self.geometry_revision+=1;self.motion=None
        if not self.refined and style:
            self.style=dict(style,_source_size=self.size);self.style_revision+=1;self.refined=True
        boxes=tuple(tuple(line.rect if hasattr(line,'rect') else line) for line in lines)
        if not boxes:return
        if len(boxes)!=len(self.layout):
            # The caller has already required the SAME accepted wording. OCR may
            # split a speaker prefix or join it back to the dialogue. Validate
            # physical rows before growing coverage; never accept an unread row,
            # change the frozen text anchor, or turn the search ROI into a mask.
            old_rows=caption_rows(self.home);new_rows=caption_rows(boxes)
            if len(old_rows)!=len(new_rows):return
            if any(not .75<=b[2]/max(1,a[2])<=1.3 or not .65<=b[3]/max(1,a[3])<=1.5
                or abs(a[0]-b[0])>max(16,a[2]*.20) or abs(a[1]-b[1])>max(24,a[3]*2)
                for a,b in zip(old_rows,new_rows)):return
            cover=list(self.cover)
            for row,new in zip(old_rows,new_rows):
                members=[i for i,box in enumerate(self.home) if min(box[1]+box[3],row[1]+row[3])-max(box[1],row[1])>=.55*min(box[3],row[3])]
                if not members:return
                index=max(members,key=lambda i:self.home[i][2])
                cover[index]=_union(cover[index],new)
            self.cover=tuple(cover);return
        # A clipped word or merged giant OCR box cannot shrink or stretch layout.
        if any(not .75<=b[2]/max(1,a[2])<=1.3 or not .65<=b[3]/max(1,a[3])<=1.5 for a,b in zip(self.layout,boxes)):return
        deadband=max(2.,4.*source_height/1080)
        distance=max(abs(a[i]-b[i]) for a,b in zip(self.layout,boxes) for i in (0,1,2,3))
        if distance<=deadband:
            self.motion=None;self.motion_samples=[]
            self.home=tuple(_union(a,b) for a,b in zip(self.home,boxes));self.cover=self.home
            return
        if any(abs(a[0]-b[0])>max(16,a[2]*.20) or abs(a[1]-b[1])>max(24,a[3]*2) for a,b in zip(self.layout,boxes)):return
        self.cover=tuple(_union(a,b) for a,b in zip(self.home,boxes))
        if self.motion is None or max(abs(a[i]-b[i]) for a,b in zip(self.motion,boxes) for i in (0,1,2,3))>deadband:
            self.motion=boxes;self.motion_since=now;self.motion_samples=[]
        self.motion_samples.append(boxes);self.motion_samples=self.motion_samples[-5:]
        if len(self.motion_samples)>=3 and now-self.motion_since>=.25:
            representative=tuple(tuple(float(np.median([sample[j][i] for sample in self.motion_samples])) for i in range(4)) for j in range(len(boxes)))
            self.layout=self.home=self.cover=representative;self.geometry_revision+=1;self.motion=None;self.motion_samples=[]
