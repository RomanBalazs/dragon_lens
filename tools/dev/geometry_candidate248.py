"""Staged pure OBS mapping candidate; installed only after native A/B runs."""
import math
from dragonlens.obs_ready import ObsError
from dragonlens.streamer import raster_mapping

def geometry_error(reason):
    return ObsError('OBS geometry: '+reason+'. Cancel and review a new setup plan.')

def neutral_transform(x=0.,y=0.,scale=1.):
    return dict(positionX=x,positionY=y,scaleX=scale,scaleY=scale,rotation=0.,alignment=5,
        boundsType='OBS_BOUNDS_NONE',boundsAlignment=5,boundsWidth=0.,boundsHeight=0.,
        cropLeft=0,cropTop=0,cropRight=0,cropBottom=0)

def fit_game_transform(plan,game):
    w,h=game.rect[2:]
    try:scale,x,y=raster_mapping((w,h),(plan['width'],plan['height']))
    except (ValueError,ZeroDivisionError):raise geometry_error('nonpositive game/canvas dimensions') from None
    return neutral_transform(x,y,scale)

def _mapping(transform,size):
    """Source-client pixel -> parent canvas; uniform fit/crop/alignment once."""
    w,h=size;t=transform
    def number(key,default=0):
        value=t.get(key,default)
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise geometry_error('invalid '+key)
        return value
    if min(w,h)<=0:raise geometry_error('zero source dimensions')
    if abs(number('rotation')%360)>1e-6:raise geometry_error('rotated transform requires review')
    sx,sy=number('scaleX',1),number('scaleY',1)
    if min(sx,sy)<=0 or abs(sx-sy)>max(sx,sy)*1e-6:raise geometry_error('nonuniform/flipped transform requires review')
    l,top,r,b=(number('crop'+k) for k in ('Left','Top','Right','Bottom'))
    if min(l,top,r,b)<0 or w-l-r<=0 or h-top-b<=0:raise geometry_error('invalid source crop')
    vw,vh=w-l-r,h-top-b
    def anchor(bits,low,high):
        if bits&low and bits&high:raise geometry_error('invalid alignment')
        return 0. if bits&low else 1. if bits&high else .5
    align=int(number('alignment',5));ax,ay=anchor(align,1,2),anchor(align,4,8)
    px,py=number('positionX'),number('positionY');mode=t.get('boundsType','OBS_BOUNDS_NONE')
    if mode=='OBS_BOUNDS_NONE':scale=sx;x=px-ax*vw*scale;y=py-ay*vh*scale
    elif mode in ('OBS_BOUNDS_SCALE_INNER','OBS_BOUNDS_STRETCH'):
        bw,bh=number('boundsWidth'),number('boundsHeight')
        if min(bw,bh)<=0:raise geometry_error('zero bounds')
        if mode=='OBS_BOUNDS_STRETCH' and abs(bw/vw-bh/vh)>max(bw/vw,bh/vh)*1e-6:raise geometry_error('stretched bounds require review')
        scale=min(bw/vw,bh/vh);ba=int(number('boundsAlignment',0))
        x=px-ax*bw+anchor(ba,1,2)*(bw-vw*scale);y=py-ay*bh+anchor(ba,4,8)*(bh-vh*scale)
    else:raise geometry_error('unsupported bounds mode requires review')
    return scale,x-l*scale,y-top*scale,(l,top,vw,vh)

def overlay_transform(plan,game,output):
    """Raster -> game-client -> base canvas -> inverse nested-scene transform."""
    sw,sh=game.rect[2:];ow,oh=output.rect[2:]
    full=plan.get('output_size')=='1080p';origin=(0,0,sw,sh) if full else plan['output_rect']
    expected=(1920,1080) if full else tuple(origin[2:])
    if tuple((ow,oh))!=tuple(expected):raise geometry_error('output raster size does not match reviewed ROI/canvas')
    game_transform=plan.get('game_transform') or fit_game_transform(plan,game)
    gs,gx,gy,visible=_mapping(game_transform,(sw,sh))
    nested=plan.get('nested_transform') or neutral_transform()
    if any(nested.get('crop'+k,0) for k in ('Left','Top','Right','Bottom')):raise geometry_error('nested crop requires review')
    ns,nx,ny,_=_mapping(nested,(plan['width'],plan['height']))
    x,y,w,h=plan.get('subtitle_rect',plan['output_rect']);vl,vt,vw,vh=visible
    left,top=max(x,vl),max(y,vt);right,bottom=min(x+w,vl+vw),min(y+h,vt+vh)
    if right<=left or bottom<=top:raise geometry_error('subtitle lies outside visible game crop')
    bx,by,bw,bh=origin;rs,padx,pady=raster_mapping((bw,bh),(ow,oh))
    cl=max(0,min(ow,round(padx+(left-bx)*rs)));ct=max(0,min(oh,round(pady+(top-by)*rs)))
    cr=max(0,min(ow,ow-round(padx+(right-bx)*rs)));cb=max(0,min(oh,oh-round(pady+(bottom-by)*rs)))
    if ow-cl-cr<=0 or oh-ct-cb<=0:raise geometry_error('cropped output has no pixels')
    scale=gs/ns/rs
    px=(gx+gs*(bx+(cl-padx)/rs)-nx)/ns;py=(gy+gs*(by+(ct-pady)/rs)-ny)/ns
    return (px,py,(ow-cl-cr)*scale,(oh-ct-cb)*scale),dict(cropLeft=cl,cropTop=ct,cropRight=cr,cropBottom=cb)
