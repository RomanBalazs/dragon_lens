"""Independent physical/client/raster/OBS mapping regressions; no live OBS."""
from copy import deepcopy
import pytest
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor,QImage,QPainter
from PySide6.QtCore import QRectF,QCoreApplication,QEvent
from dragonlens import obs_ready as obs,output_window as output_module
from dragonlens.output_window import OutputWindow
from test_obs_ready import FakeOBS,GAME,OUTPUT,plan

_app=None
@pytest.fixture
def qt():
    global _app
    _app=QApplication.instance() or QApplication([])
    return _app

def test_full_raster_preserves_square_and_centres_four_three_source(manager,qt,monkeypatch):
    monkeypatch.setattr(output_module,'draw_subtitle',lambda p,*args:p.fillRect(QRectF(10,10,40,40),QColor('#FF00FF')))
    output=OutputWindow();source=(-1400,80,1280,960)
    item=dict(rect=(-1270,780,500,120),translation='owned',language='hu',options=manager.get()['overlay'])
    try:
        output.present({'a':item},[item['rect']],source,'1080p');image=output.render_image().convertToFormat(QImage.Format.Format_RGBA8888)
        pixels=np.frombuffer(image.bits(),np.uint8).reshape(1080,1920,4);yy,xx=np.where(pixels[:,:,3]>0)
        # 4:3 content occupies x=240..1680 at scale1.125 in1920x1080.
        assert (xx.min(),yy.min())==pytest.approx((397.5,798.75),abs=1)
        assert (xx.max()-xx.min()+1,yy.max()-yy.min()+1)==pytest.approx((45,45),abs=1)
    finally:output.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)

def test_overlay_composes_inverse_nested_transform_once():
    p=plan();p.update(output_rect=(100,200,400,100),subtitle_rect=(100,200,400,100),output_size='regions',
        game_transform=dict(positionX=50.,positionY=60.,scaleX=1.2,scaleY=1.2,alignment=5,boundsType='OBS_BOUNDS_NONE',cropLeft=80,cropTop=40,cropRight=80,cropBottom=40),
        nested_transform=dict(positionX=10.,positionY=20.,scaleX=2.,scaleY=2.,alignment=5,boundsType='OBS_BOUNDS_NONE'))
    target=obs.CaptureTarget(202,22,'owned.exe','owned',(2200,-100,400,100))
    rect,crop=obs.overlay_transform(p,GAME,target)
    assert rect==pytest.approx((32,116,240,60))
    assert crop==dict(cropLeft=0,cropTop=0,cropRight=0,cropBottom=0)

def test_crop_clips_roi_before_nested_mapping():
    p=plan();p.update(output_rect=(10,10,120,100),subtitle_rect=(10,10,120,100),output_size='regions',
        game_transform=dict(positionX=50.,positionY=60.,scaleX=1.2,scaleY=1.2,alignment=5,boundsType='OBS_BOUNDS_NONE',cropLeft=80,cropTop=40),
        nested_transform=dict(positionX=10.,positionY=20.,scaleX=2.,scaleY=2.,alignment=5,boundsType='OBS_BOUNDS_NONE'))
    target=obs.CaptureTarget(202,22,'owned.exe','owned',(2200,-100,120,100))
    rect,crop=obs.overlay_transform(p,GAME,target)
    assert rect==pytest.approx((20,20,30,42))
    assert crop==dict(cropLeft=70,cropTop=30,cropRight=0,cropBottom=0)

@pytest.mark.parametrize('transform',[dict(rotation=7.),dict(scaleX=2.,scaleY=1.)])
def test_unsupported_user_transform_requires_review(transform):
    p=plan();p['game_transform']=dict(dict(positionX=0.,positionY=0.,scaleX=1.,scaleY=1.,alignment=5,boundsType='OBS_BOUNDS_NONE'),**transform)
    with pytest.raises(obs.ObsError):obs.overlay_transform(p,GAME,OUTPUT)

class GeometryOBS(FakeOBS):
    def __init__(self,zero=False):super().__init__();self.items={};self.transforms={};self.zero=zero
    def request(self,kind,**data):
        if kind=='SetSceneItemTransform':
            # OBS validates supplied bounds dimensions even with BOUNDS_NONE.
            t=data['sceneItemTransform']
            if any(t.get(key,1)<=0 for key in ('boundsWidth','boundsHeight')):
                raise obs.ObsError(key='error_rejected',kind=kind,code=402)
        if kind=='GetSceneItemTransform':
            self.calls.append((kind,deepcopy(data)));key=(data['sceneName'],data['sceneItemId']);name=self.items[key]
            size=(0,0) if self.zero and name==obs.GAME_INPUT else (1280,720) if name==obs.GAME_INPUT else (1280,144) if name==obs.OUTPUT_INPUT else (1920,1080)
            return dict(sceneItemTransform=dict(self.transforms.get(key,{}),sourceWidth=size[0],sourceHeight=size[1]))
        result=super().request(kind,**data)
        if kind in ('CreateInput','CreateSceneItem'):self.items[(data['sceneName'],result['sceneItemId'])]=data.get('inputName',data.get('sourceName'))
        if kind=='SetSceneItemTransform':self.transforms[(data['sceneName'],data['sceneItemId'])]=deepcopy(data['sceneItemTransform'])
        return result

def test_setup_uses_explicit_uniform_scales_and_neutral_nested_transform():
    client=GeometryOBS();session=obs.SetupSession(client);session.execute(plan(),GAME,OUTPUT)
    transforms=list(client.transforms.values())
    assert all(t['boundsType']=='OBS_BOUNDS_NONE' and t['scaleX']==t['scaleY'] for t in transforms)
    nested=client.transforms[(obs.GAME_SCENE,3)]
    assert nested['scaleX']==1 and nested['positionX']==nested['positionY']==0
    assert any(k=='GetSceneItemTransform' for k,_ in client.calls)

def test_zero_capture_dimensions_fail_and_restore_selection():
    client=GeometryOBS(zero=True);session=obs.SetupSession(client)
    with pytest.raises(obs.ObsError):session.execute(plan(),GAME,OUTPUT)
    assert (client.collection,client.scene)==('Original','Original Scene')

def test_output_size_mismatch_rejected_before_new_collection():
    client=GeometryOBS();session=obs.SetupSession(client)
    stale=obs.CaptureTarget(202,22,'owned.exe','owned',(2200,0,640,100))
    with pytest.raises(obs.ObsError):session.execute(plan(),GAME,stale)
    assert client.names==['Original']

def test_successful_requests_with_stale_transform_are_rejected():
    class Stale(GeometryOBS):
        def request(self,kind,**data):
            result=super().request(kind,**data)
            if kind=='GetSceneItemTransform' and data['sceneName']==obs.OVERLAY_SCENE:
                result['sceneItemTransform']['positionX']+=15
            return result
    client=Stale();session=obs.SetupSession(client)
    with pytest.raises(obs.ObsError,match='stale transform'):session.execute(plan(),GAME,OUTPUT)
    assert (client.collection,client.scene)==('Original','Original Scene')

CASES=[((1280,720),(1920,1080),1.,1,'regions',False),((1920,1080),(1280,720),1.25,2,'1080p',False),
 ((2560,1440),(1920,1080),1.5,3,'regions',False),((1280,960),(1280,720),1.,2,'1080p',False),
 ((3440,1440),(1920,1080),1.25,3,'1080p',False),((1280,720),(1280,720),1.5,3,'1080p',False),
 ((1920,1080),(1920,1080),1.,3,'regions',False),((2560,1440),(1280,720),1.25,1,'1080p',False),
 ((1280,960),(1920,1080),1.5,3,'regions',False),((3440,1440),(1280,720),1.,1,'regions',False),
 ((1280,720),(1920,1080),1.25,2,'regions',False),((1920,1080),(1280,720),1.5,1,'regions',False),
 ((2560,1440),(1920,1080),1.,2,'1080p',False),((1280,960),(1920,1080),1.25,3,'1080p',False),
 ((3440,1440),(1280,720),1.5,2,'1080p',False),((1280,960),(1280,720),1.5,3,'1080p',True)]

@pytest.mark.parametrize('source_size,canvas,dpi,count,mode,combined',CASES)
def test_composited_marker_positions_pairwise(source_size,canvas,dpi,count,mode,combined,manager,qt,monkeypatch):
    sw,sh=[round(v*dpi) for v in source_size];cw,ch=canvas;origin=(-2600,75)
    rel=[(round(sw*x),round(sh*y),round(sw*w),round(sh*h)) for x,y,w,h in ((.11,.21,.25,.1),(.58,.45,.3,.12),(.23,.79,.42,.14))][:count]
    global_rois=[(origin[0]+x,origin[1]+y,w,h) for x,y,w,h in rel]
    left=min(r[0]for r in rel);top=min(r[1]for r in rel);right=max(r[0]+r[2]for r in rel);bottom=max(r[1]+r[3]for r in rel)
    colours=['#FF0000','#00FF00','#0000FF']
    monkeypatch.setattr(output_module,'draw_subtitle',lambda painter,rect,text,*args:painter.fillRect(QRectF(12*dpi,12*dpi,20*dpi,20*dpi),QColor(colours[int(text)])))
    output=OutputWindow()
    try:
        items={str(i):dict(rect=r,translation=str(i),language='hu',options=manager.get()['overlay'])for i,r in enumerate(global_rois)}
        output.present(items,global_rois,(*origin,sw,sh),mode);raster=output.render_image()
        game=obs.CaptureTarget(1,1,'owned','owned',(*origin,sw,sh));target=obs.CaptureTarget(2,1,'owned','owned',(9000,-100,*output.canvas_size))
        p=dict(width=cw,height=ch,output_rect=(0,0,sw,sh)if mode=='1080p'else(left,top,right-left,bottom-top),
            subtitle_rect=(left,top,right-left,bottom-top),output_size=mode)
        crop_l,crop_t=(round(sw*.08),round(sh*.05)) if combined else(0,0)
        crop_r,crop_b=(round(sw*.04),round(sh*.02)) if combined else(0,0)
        vw,vh=sw-crop_l-crop_r,sh-crop_t-crop_b
        # Independent reference: choose limiting axis by cross-products, then
        # place in physical base-canvas coordinates. No implementation helper.
        expected_scale=ch/vh if cw*vh>=ch*vw else cw/vw
        ox,oy=(cw-vw*expected_scale)/2,(ch-vh*expected_scale)/2
        if combined:
            p['game_transform']=dict(positionX=ox,positionY=oy,scaleX=expected_scale,scaleY=expected_scale,alignment=5,boundsType='OBS_BOUNDS_NONE',cropLeft=crop_l,cropTop=crop_t,cropRight=crop_r,cropBottom=crop_b)
            p['nested_transform']=dict(positionX=31.,positionY=-17.,scaleX=1.25,scaleY=1.25,alignment=5,boundsType='OBS_BOUNDS_NONE')
        rect,crop=obs.overlay_transform(p,game,target);rw=raster.width()-crop['cropLeft']-crop['cropRight'];rh=raster.height()-crop['cropTop']-crop['cropBottom']
        assert rect[2]/rw==pytest.approx(rect[3]/rh,rel=.01)
        composite=QImage(cw,ch,QImage.Format.Format_RGBA8888);composite.fill(0);painter=QPainter(composite)
        if combined:painter.translate(31,-17);painter.scale(1.25,1.25)
        painter.drawImage(QRectF(*rect),raster,QRectF(crop['cropLeft'],crop['cropTop'],rw,rh));painter.end()
        pixels=np.frombuffer(composite.bits(),np.uint8).reshape(ch,cw,4)
        for i,(x,y,w,h) in enumerate(rel):
            mask=(pixels[:,:,i]>220)&(pixels[:,:,3]>220)
            yy,xx=np.where(mask);assert len(xx)>0
            expected=(ox+(x+12*dpi-crop_l)*expected_scale,oy+(y+12*dpi-crop_t)*expected_scale)
            assert (xx.min(),yy.min())==pytest.approx(expected,abs=2)
            # A square remains square; one pixel raster rounding is reported,
            # not interpreted as independent-axis font stretching.
            assert abs((xx.max()-xx.min())-(yy.max()-yy.min()))<=1
    finally:output.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)

def test_zero_source_clears_without_timer_exception(manager,qt):
    output=OutputWindow();item=dict(rect=(0,0,320,80),translation='owned',options=manager.get()['overlay'],language='hu')
    try:
        output.present({'a':item},[item['rect']],(0,0,640,480),'1080p')
        output.present({'a':item},[item['rect']],(0,0,0,0),'1080p')
        assert not output.items and output.render_image().pixelColor(0,0).alpha()==0
    finally:output.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
