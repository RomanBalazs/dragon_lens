"""Independent source glyph masks versus actual shared Qt subtitle raster."""
import copy
import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QImage,QPainter,QPainterPath,QFont,QFontMetricsF
from dragonlens.ocr import OCRLine
from dragonlens.settings import DEFAULTS
from dragonlens.region_analysis import CaptionGeometry,subtitle_model
from dragonlens import overlay
from test_streamer_246 import qt

def rgba(image):
    image=image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(image.bits(),np.uint8).reshape(image.height(),image.width(),4).copy()

def original(count=2,dx=0):
    image=QImage(960,240,QImage.Format.Format_RGBA8888);image.fill('#111923')
    glyphs=QImage(960,240,QImage.Format.Format_RGBA8888);glyphs.fill(Qt.GlobalColor.transparent)
    font=QFont('Arial');font.setPixelSize(36);font.setWeight(QFont.Weight.Bold);fm=QFontMetricsF(font)
    painter=QPainter(image);mask=QPainter(glyphs);painter.setRenderHint(QPainter.RenderHint.Antialiasing);mask.setRenderHint(QPainter.RenderHint.Antialiasing)
    lines=[];separate=[]
    for i,text in enumerate(('Keep the gate closed.','We will return before sunrise.','Do not leave your friends behind.')[:count]):
        x=90+dx;y=60+i*58;full=('MAYA: ' if i==0 else '')+text
        path=QPainterPath();path.addText(QPointF(x,y),font,full);mask.fillPath(path,Qt.GlobalColor.white);lines.append(OCRLine(full,path.boundingRect().getRect()))
        if i==0:
            prefix=QPainterPath();prefix.addText(QPointF(x,y),font,'MAYA:');painter.fillPath(prefix,Qt.GlobalColor.cyan)
            separate.append(OCRLine('MAYA:',prefix.boundingRect().getRect()));x+=fm.horizontalAdvance('MAYA: ')
        body=QPainterPath();body.addText(QPointF(x,y),font,text);painter.fillPath(body,Qt.GlobalColor.white)
        separate.append(OCRLine(text,body.boundingRect().getRect()))
    painter.end();mask.end()
    return image,rgba(glyphs)[:,:,3]>0,tuple(lines),tuple(separate)

def render(lines,text,monkeypatch=None,**patch):
    options=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=36,font_weight=700,outline_width_px=2,background_opacity=0.)
    options.update(patch);rect,options=subtitle_model((0,0,960,240),lines,options)
    layouts=[]
    if monkeypatch:
        factory=overlay.QTextLayout
        def observe(*args):
            layout=factory(*args);layouts.append(layout);return layout
        monkeypatch.setattr(overlay,'QTextLayout',observe)
    image=QImage(960,240,QImage.Format.Format_RGBA8888);image.fill(Qt.GlobalColor.transparent)
    painter=QPainter(image);painter.translate(*rect[:2]);overlay.draw_subtitle(painter,QRectF(0,0,*rect[2:]),text,options,'hu');painter.end()
    return image,layouts,rect,options

def test_same_occurrence_regrouping_cannot_expose_original_glyphs(qt):
    _,_,_,initial=original(2);_,glyphs,merged,_=original(2,dx=7)
    geometry=CaptionGeometry(initial,(960,240));anchor=tuple(line.rect for line in geometry.lines)
    for stamp in (0.,.1,.2,.3):geometry.observe(merged,(960,240),stamp)
    image,_,_,_=render(geometry.lines,'MAYA: Őrizd a kaput!')
    assert not np.any(glyphs&(rgba(image)[:,:,3]!=255))
    assert tuple(line.rect for line in geometry.lines)==anchor  # grouping is not layout motion

def test_natural_wrap_uses_safe_caption_envelope_before_shrinking(qt,monkeypatch):
    _,_,lines,_=original(2)
    text='MAYA: Tartsátok zárva a kaput! Napkelte előtt visszatérünk. Ne hagyjátok hátra a barátaitokat!'
    _,layouts,_,_=render(lines,text,monkeypatch)
    assert layouts[-1].font().pixelSize()>=26 # independently demonstrated permitted fit; baseline22

def test_existing_speaker_prefix_is_preserved_without_a_new_translation(qt,monkeypatch):
    _,_,lines,_=original(2)
    _,layouts,_,_=render(lines,'Őrizd a kaput!',monkeypatch,_source_text='MAYA: Keep the gate closed.')
    assert layouts[-1].text()=='MAYA: Őrizd a kaput!'

def test_unfittable_text_preserves_original_instead_of_opaque_truncated_replacement(qt):
    _,_,lines,_=original(1)
    image,_,_,_=render(lines,'Árvíztűrő tükörfúrógép. '*100)
    assert not rgba(image)[:,:,3].any()


@pytest.mark.parametrize('count',[1,2,3])
@pytest.mark.parametrize('align',['left','center','right'])
def test_complete_original_masks_and_unclipped_accented_output(qt,count,align):
    # Independent original path masks, different positions and both short/long HU.
    # Disabling painter clipping must not reveal otherwise truncated target ink.
    _,glyphs,lines,separate=original(count,dx=43)
    class UnclippedPainter(QPainter):
        def setClipRect(self,*args):pass
        def setClipPath(self,*args):pass
    for opacity in (0.,.25,.5,1.):
        for text in ('MAYA: Őrizd a kaput!', 'MAYA: Őrizzétek a kaput! Napkelte előtt visszatérünk.'):
            for accepted in (lines,separate):
                image,_,rect,options=render(accepted,text,align=align,background_opacity=opacity)
                pixels=rgba(image)
                assert not np.any(glyphs&(pixels[:,:,3]!=255))
                assert (pixels[:,:,:3].min(axis=2)>180).any(), 'Replacement must actually contain text'
                uncut=QImage(960,240,QImage.Format.Format_RGBA8888);uncut.fill(Qt.GlobalColor.transparent)
                p=UnclippedPainter(uncut);p.translate(*rect[:2])
                assert overlay.draw_subtitle(p,QRectF(0,0,*rect[2:]),text,options,'hu');p.end()
                assert np.array_equal(pixels,rgba(uncut)), 'Clipping must not hide target glyphs or outline'
                # All unrelated pixels outside the original-caption bounded envelope stay clear.
                x,y,w,h=rect;outside=np.ones(pixels.shape[:2],bool)
                outside[y:y+h,x:x+w]=False
                assert not pixels[:,:,3][outside].any()
                repeat=render(accepted,text,align=align,background_opacity=opacity)[0]
                assert np.array_equal(pixels,rgba(repeat))


def test_missing_ocr_row_is_not_hidden_as_if_translated(qt):
    _,glyphs,lines,_=original(3)
    image,_,_,_=render(lines[:2],'MAYA: Őrizd a kaput!')
    pixels=rgba(image)
    # A first-observation omitted third line has no validated bounds: retain it.
    missing=glyphs.copy();missing[:140]=False
    assert missing.any() and not pixels[:,:,3][missing].any()
    assert np.any(glyphs&(pixels[:,:,3]!=255)) # explicitly NOT a complete replacement claim


@pytest.mark.parametrize('count',[1,2,3])
def test_manual_and_game_ratio_font_semantics_when_room_permits(qt,monkeypatch,count):
    from dragonlens.region_analysis import effective_style
    _,_,lines,_=original(count)
    config=copy.deepcopy(DEFAULTS);config['style_manual_override']=True
    config['overlay'].update(font_family='Arial',font_size_px=24)
    style=effective_style(config,{'_glyph_height':36.,'_confidence':.9})
    _,layouts,_,_=render(lines,'Őr!',monkeypatch,**style)
    assert layouts[-1].font().pixelSize()==24
    # At ratio 1.0 with room, rendered target glyph height should be >=85%.
    config.update(style_manual_override=False,game_style_enabled=True,style_size_ratio=1.)
    style=effective_style(config,{'_glyph_height':36.,'_confidence':.9})
    image,_,_,_=render(lines,'Őr!',**style)
    assert layouts[-1].font().pixelSize()==36
    white=(rgba(image)[:,:,:3].min(axis=2)>180)&(rgba(image)[:,:,3]>0)
    ys=np.where(white)[0]
    source_height=max(line.rect[3] for line in lines)
    assert ys.max()-ys.min()+1>=source_height*.85


@pytest.mark.parametrize('translated,expected',[
    ('Őrizd a kaput!','MAYA: Őrizd a kaput!'),
    ('MAYA: MAYA: Őrizd a kaput!','MAYA: Őrizd a kaput!'),
    ('Maya Őrizd a kaput!','MAYA: Őrizd a kaput!'),
    ('Mája: Őrizd a kaput!','Mája: Őrizd a kaput!'),
    ('MAYA:',''),('MAYA','')])
def test_speaker_prefix_respects_provider_glossary_and_no_name_only_replacement(translated,expected):
    assert overlay.speaker_text('MAYA: Keep the gate closed.',translated)==expected


def test_output_tile_identity_includes_same_occurrence_source_prefix(qt):
    from dragonlens.output_window import OutputWindow
    from PySide6.QtCore import QCoreApplication,QEvent
    _,_,lines,_=original(2)
    window=OutputWindow()
    item=dict(rect=(0,0,960,240),lines=lines,options=dict(DEFAULTS['overlay'],font_family='Arial',font_size_px=30),
        translation='Őrizd a kaput!',source_text='MAYA: Keep the gate closed.',language='hu')
    try:
        window.present({'one':item},[item['rect']],item['rect'],'regions')
        first=window.render_image();rect,options=window.model(item)
        local=QImage(960,240,QImage.Format.Format_ARGB32_Premultiplied);local.fill(Qt.GlobalColor.transparent)
        p=QPainter(local);p.translate(*rect[:2]);overlay.draw_subtitle(p,QRectF(0,0,*rect[2:]),item['translation'],options,'hu');p.end()
        assert np.array_equal(rgba(first),rgba(local))
        other=dict(item,source_text='JOHN: Keep the gate closed.')
        assert window.tile_key(item)!=window.tile_key(other)
        window.present({'one':other},[item['rect']],item['rect'],'regions')
        assert not np.array_equal(rgba(first),rgba(window.render_image()))
        window.present({},[],None,'regions')
        assert not rgba(window.render_image())[:,:,3].any()
    finally:
        window.hide();window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
