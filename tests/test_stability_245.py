"""Offline caption identity, blank hysteresis, frozen layout and timeline tests."""
import copy
import numpy as np
import pytest
from PIL import Image,ImageDraw
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QPainter
from PySide6.QtWidgets import QApplication
from dragonlens.stabilizer import CaptionTracker
from dragonlens.region_analysis import CaptionGeometry,subtitle_model,effective_style,representative_lines,glyph_pattern,glyph_threshold
from dragonlens.overlay import draw_subtitle
from dragonlens.settings import DEFAULTS
from dragonlens.streamer import SubtitleQueue

TEXT='Maya: We should use gate 101 now.'
def accepted(text=TEXT):
    tracker=CaptionTracker(2)
    assert tracker.feed(text,1.,1.) is None
    assert tracker.feed(text,1.05,1.05)==('accept',text,1.)
    return tracker

@pytest.mark.parametrize('variant',[TEXT+' ',TEXT.rstrip('.')+'...',TEXT.replace('should','shou1d'),
    'Maya: We should use gate','should use gate 101 now.'])
def test_transient_jitter_never_ends_or_replaces_confirmed_identity(variant):
    tracker=accepted()
    assert tracker.feed(variant,1.1,1.1) is None
    assert tracker.feed(TEXT,1.2,1.2) is None
    assert tracker.accepted==TEXT

@pytest.mark.parametrize('new',[TEXT.replace('101','102'),TEXT.replace('Maya:','John:'),'Do not open gate 101.',
    'Go!','No!','We must leave this place.'])
def test_real_replacement_uses_fast_path_without_readability_hold(new):
    tracker=accepted();assert tracker.feed(new,1.1,1.1) is None
    assert tracker.feed(new,1.15,1.15)==('accept',new,1.1)

def test_similar_but_persistent_meaningful_change_is_not_permanently_fuzzy_merged():
    tracker=accepted('We lost the route to the city.')
    new='We last the route to the city.'
    for stamp in (1.2,1.3,1.4):assert tracker.feed(new,stamp,stamp) is None
    assert tracker.feed(new,1.51,1.51)==('accept',new,1.2)

def test_progressive_text_and_initial_partial_then_full_are_accepted():
    tracker=CaptionTracker(2)
    assert tracker.feed('Maya: We should',0.,0.) is None
    assert tracker.feed(TEXT,.1,.1) is None
    assert tracker.feed(TEXT,.15,.15)==('accept',TEXT,.1)
    extended=TEXT+' Follow the river.'
    for stamp in (.2,.3,.4):assert tracker.feed(extended,stamp,stamp) is None
    assert tracker.feed(extended,.51,.51)==('accept',extended,.2)

def test_partial_missing_negated_second_line_is_not_a_new_negation():
    full=TEXT+' Do not open the door.';tracker=accepted(full)
    for stamp in (1.2,1.3,1.4):assert tracker.feed(TEXT,stamp,stamp) is None
    assert tracker.feed(full,1.5,1.5) is None and tracker.accepted==full

def test_visible_unread_glyphs_hold_a_partial_but_progressive_change_can_still_commit():
    tracker=accepted()
    partial='Maya: We should use gate'
    for stamp in (1.2,1.4,1.6,1.8):assert tracker.feed(partial,stamp,stamp,partial_supported=True) is None
    for stamp in (2.,2.1,2.2):assert tracker.feed(partial,stamp,stamp) is None
    assert tracker.feed(partial,2.31,2.31)==('accept',partial,2.)

@pytest.mark.parametrize('background,foreground',[((100,100,100),(114,114,114)),((220,220,220),(40,40,40)),((40,100,50),(100,70,50))])
def test_glyph_evidence_preserves_low_contrast_dark_and_coloured_strokes(background,foreground):
    import cv2
    from PIL import ImageFont
    from pathlib import Path
    image=Image.new('RGB',(500,80),background);draw=ImageDraw.Draw(image)
    font=ImageFont.truetype(str(Path(__file__).resolve().parents[1]/'dragonlens/assets/Inter.ttf'),30)
    draw.text((30,15),'Keep gate 101 closed.',font=font,fill=foreground)
    lines=[(28,15,400,40)];threshold=glyph_threshold(image,lines);reference=glyph_pattern(image,lines,threshold)
    assert reference.sum()>=12
    observed=cv2.dilate(glyph_pattern(image,threshold=threshold),np.ones((3,3),np.uint8))
    assert (reference*observed).sum()/reference.sum()>=.65
    blank=Image.new('RGB',image.size,background)
    assert not glyph_pattern(blank,threshold=threshold).any()

@pytest.mark.parametrize('empty_samples',[1,2])
def test_short_empty_samples_do_not_clear(empty_samples):
    tracker=accepted()
    for i in range(empty_samples):assert tracker.feed('',1.1+i*.1,1.1+i*.1) is None
    assert tracker.feed(TEXT,1.3,1.3) is None and tracker.accepted==TEXT

def test_actual_blank_clears_within350ms_and_keeps_first_source_boundary():
    tracker=accepted()
    for stamp in (1.2,1.3):assert tracker.feed('',stamp,stamp) is None
    assert tracker.feed('',1.4,1.4)==('end','',1.2)
    assert tracker.accepted==''
    assert tracker.feed(TEXT,1.6,1.6) is None
    assert tracker.feed(TEXT,1.65,1.65)==('accept',TEXT,1.6)

def test_weak_empty_and_ocr_exception_are_not_confirmed_absence():
    tracker=accepted()
    for stamp in (1.2,1.4,1.6):assert tracker.feed('',stamp,stamp,glyphs_present=True) is None
    tracker.feed('',1.7,1.7);tracker.interrupt()
    assert tracker.feed('',1.9,1.9) is None
    assert tracker.feed(TEXT,2.,2.) is None and tracker.accepted==TEXT

def test_blank_grace_includes_ocr_processing_time_instead_of_adding_it():
    tracker=accepted()
    assert tracker.feed('',1.2,1.26) is None
    assert tracker.feed('',1.3,1.36) is None
    assert tracker.feed('',1.4,1.46)==('end','',1.2)

def test_reused_failed_ocr_sample_cannot_corrobate_end_or_variant():
    tracker=accepted();tracker.feed('',1.2,1.2)
    for stamp in (1.3,1.4,1.5,1.6):assert tracker.feed('',stamp,stamp,fresh=False) is None
    assert tracker.accepted==TEXT
    tracker.feed(TEXT,1.7,1.7)
    for stamp in (1.8,2.,2.2,2.4):assert tracker.feed(TEXT.replace('should','shou1d'),stamp,stamp,fresh=False) is None

def test_representative_geometry_freezes_anchor_and_ignores_partial_boxes():
    initial=representative_lines([[(98,40,500,32)],[(102,42,500,32)]])
    latch=CaptionGeometry(initial,(960,180),{'_glyph_height':32,'font_size_px':20})
    anchor=latch.lines[0].rect
    for i in range(30):
        latch.observe([(100+(i%5)-2,41+(i%3)-1,500,32)],(960,180),i*.1)
        assert latch.lines[0].rect==anchor
    latch.observe([(102,42,240,20)],(960,180),4.)
    assert latch.lines[0].rect==anchor and latch.geometry_revision==0
    x,y,w,h=latch.lines[0].cover_rect
    assert x<=98 and y<=40 and x+w>=602 and y+h>=74

def test_true_motion_commits_once_and_removes_old_mask():
    latch=CaptionGeometry([(100,40,500,32)],(960,180))
    for stamp in (0.,.1,.2,.3):latch.observe([(140,60,500,32)],(960,180),stamp)
    assert latch.geometry_revision==1 and latch.lines[0].rect==(140,60,500,32)
    assert latch.lines[0].cover_rect==(140,60,500,32)

def test_auto_style_is_frozen_with_one_refinement_and_resize_is_immediate():
    latch=CaptionGeometry([(100,40,500,32)],(960,180))
    latch.observe([(100,40,500,32)],(960,180),.1,{'_glyph_height':32,'font_size_px':20})
    latch.observe([(100,40,500,32)],(960,180),.2,{'_glyph_height':44,'font_size_px':30})
    assert latch.style['_glyph_height']==32 and latch.style_revision==1
    latch.observe([(200,80,1000,64)],(1920,360),.3)
    assert latch.lines[0].rect==(200,80,1000,64) and latch.style['_glyph_height']==64

@pytest.mark.parametrize('dpi',[1.,1.25,1.5])
@pytest.mark.parametrize('decoration',[0.,1.])
def test_common_renderer_anchor_mask_and_transparent_exterior(dpi,decoration):
    qt=QApplication.instance() or QApplication([])
    scale=lambda r:tuple(v*dpi for v in r)
    latch=CaptionGeometry([scale((100,40,500,64)),scale((120,120,480,40))],(960*dpi,180*dpi))
    style=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=24,background_opacity=decoration,outline_width_px=1)
    def draw():
        rect,options=subtitle_model((0,0,round(960*dpi),round(180*dpi)),latch.lines,style)
        image=QImage(round(960*dpi),round(180*dpi),QImage.Format.Format_RGBA8888);image.fill(Qt.GlobalColor.transparent)
        painter=QPainter(image);painter.translate(*rect[:2]);draw_subtitle(painter,QRectF(0,0,*rect[2:]),'Árvíztűrő próba\nŐrizd a kaput!',options,'hu');painter.end()
        raw=np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.width(),4).copy()
        return raw
    before=draw()
    for i in range(10):latch.observe([scale((100+i%3-1,40,500,64)),scale((120,120+i%3-1,480,40))],latch.size,i*.1)
    after=draw()
    ink=lambda a:(a[:,:,:3].min(axis=2)>200)&(a[:,:,3]>150)
    assert np.array_equal(ink(before),ink(after))
    assert not after[0,:,3].any() and not after[:,-1,3].any()
    assert after[round(45*dpi),round(101*dpi),3]==255

@pytest.mark.parametrize('latency',[0,2000])
def test_committed_blank_replays_at_first_boundary_and_reversed_results_stay_ordered(latency):
    now=[1.];queue=SubtitleQueue(lambda:now[0])
    for key in ('1','2','3'):
        queue.submit_event(key,dict(event_id=1,capture_ts=1.,end_ts=2.,translation='régi'),latency)
        queue.submit_event(key,dict(event_id=2,capture_ts=2.,end_ts=2.6,translation='új'),latency)
        queue.submit_event(key,dict(event_id=3,capture_ts=2.6,end_ts=None,translation=''),latency)
    now[0]=2.1+latency/1000;queue.drain(latency)
    assert all(v['translation']=='új' for v in queue.visible.values())
    queue.submit_event('1',dict(event_id=1,capture_ts=1.,end_ts=2.,translation='késői'),latency);queue.drain(latency)
    assert queue.visible['1']['translation']=='új'
    now[0]=2.6+latency/1000;queue.drain(latency);assert all(not v['translation'] for v in queue.visible.values())
    queue.reset();assert not queue.visible and not queue.events
