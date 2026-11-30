"""Shaped multilingual subtitles on a native, click-through HWND."""
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QColor,QFont,QPainter,QPainterPath,QPen,QTextLayout,QTextOption
from PySide6.QtWidgets import QWidget
import time
import re
from .windows import position_overlay,set_click_through

SAMPLES={'hu':'A következő kaland itt kezdődik.','en':'Your next adventure starts here.',
         'zh':'下一场冒险从这里开始。','es':'Tu próxima aventura empieza aquí.',
         'fr':'Votre prochaine aventure commence ici.','de':'Dein nächstes Abenteuer beginnt hier.',
         'pt':'Sua próxima aventura começa aqui.','ru':'Твоё следующее приключение начинается здесь.',
         'ja':'次の冒険はここから始まる。','ar':'مغامرتك القادمة تبدأ هنا.','hi':'आपका अगला रोमांच यहाँ शुरू होता है।'}


def subtitle_font(options,language):
    font=QFont(options['font_family'])
    fallbacks={'zh':['Microsoft YaHei UI','Microsoft YaHei','SimSun'],
               'ja':['Yu Gothic UI','Yu Gothic','Meiryo'],
               'ar':['Noto Sans Arabic','Segoe UI','Tahoma','Arial'],'hi':['Noto Sans Devanagari','Nirmala UI','Mangal']}
    font.setFamilies([options['font_family']]+fallbacks.get(language,[])+['Segoe UI','Arial'])
    font.setPixelSize(options['font_size_px'])
    font.setWeight(QFont.Weight(options['font_weight']))
    font.setItalic(options.get('italic',False))
    return font


def speaker_text(source,text):
    """Preserve an already accepted textual prefix; no speaker OCR or API call."""
    prefix=re.match(r'^([^:\n]{1,30}):\s+',source or '')
    if not prefix or not any(ch.isalpha() for ch in prefix[1]) or not text:return text
    translated=re.match(r'^([^:\n]{1,30}):\s*',text)
    if translated:
        # Respect translated/glossary prefixes. Only collapse exact duplicates.
        name=translated[1];rest=text[translated.end():]
        duplicate=re.compile(r'^'+re.escape(name)+r':\s*',re.IGNORECASE)
        while duplicate.match(rest):rest=duplicate.sub('',rest,count=1)
        if not rest.strip() and (source or '')[prefix.end():].strip():return ''
        return name+': '+rest
    name=prefix[1].strip()
    already=re.match(re.escape(name)+r'(?=\s|$)\s*',text,re.IGNORECASE)
    rest=text[already.end():] if already else text
    if not rest.strip() and (source or '')[prefix.end():].strip():return ''
    return name+': '+rest


def _shaped_layout(text,font,text_options,boxes,tight,available,align,radius):
    layout=QTextLayout(text.replace('\r\n','\n').replace('\n','\u2028'),font);layout.setTextOption(text_options)
    layout.beginLayout();height=0.;groups={};group_heights={}
    while True:
        line=layout.createLine()
        if not line.isValid():break
        if tight:
            index=min(layout.lineCount()-1,len(boxes)-1)
            line.setLineWidth(max(1.,boxes[index].width()))
            line.setPosition(QPointF(0,group_heights.get(index,0.)))
            group_heights[index]=group_heights.get(index,0.)+line.height()
            groups.setdefault(index,[]).append(line)
        else:
            line.setLineWidth(available)
            x=0 if align=='left' else max(0,available-line.naturalTextWidth())*(1 if align=='right' else .5)
            line.setPosition(QPointF(x,height))
        height+=line.height()
    layout.endLayout();inks={}
    if tight:
        for index,lines in groups.items():
            ink=QRectF()
            for line in lines:
                for run in line.glyphRuns():
                    raw=run.rawFont()
                    for glyph,position in zip(run.glyphIndexes(),run.positions()):ink=ink.united(raw.boundingRect(glyph).translated(position))
            # QRawFont's fractional bounds do not include the final pixel-grid
            # antialias footprint. Reserve one physical pixel before fitting
            # and aligning, so clipping cannot shave an accent or outline.
            inks[index]=ink.adjusted(-1.,-1.,1.,1.)
    too_large=any(ink.width()+2*radius>boxes[index].width() or ink.height()+2*radius>boxes[index].height() for index,ink in inks.items()) if tight else False
    return layout,height,groups,inks,too_large


def draw_subtitle(painter,rectangle,text,options,language):
    if not text:return False
    text=speaker_text(options.get('_source_text',''),text)
    if not text:return False
    painter.save(); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    tight=options.get('_tight_cover',False)
    padding=0. if tight else min(20.,rectangle.width()*.04)
    available=max(1.,rectangle.width()-2*padding)
    font=subtitle_font(options,language)
    radius=options['outline_width_px'] if options.get('outline_enabled',True) else 0
    boxes=[QRectF(*box) for box in options.get('_layout_boxes',options.get('_removal_boxes',options.get('_cover_boxes',())))] if tight else []
    if tight and not boxes: boxes=[rectangle]
    text_options=QTextOption()
    text_options.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    text_options.setTextDirection(Qt.LayoutDirection.RightToLeft if language=='ar' else Qt.LayoutDirection.LayoutDirectionAuto)
    original_boxes=boxes
    flow=QRectF(*options['_layout_flow_box']) if tight and options.get('_layout_flow_box') else None
    while True:
        boxes=original_boxes
        layout,height,groups,inks,too_large=_shaped_layout(text,font,text_options,boxes,tight,available,options['align'],radius)
        if not tight:too_large=height>rectangle.height()-2*padding
        if too_large and flow and boxes!=[flow]:
            # Use the validated ORIGINAL caption envelope before reducing size.
            # Removal/decor masks remain per-source-line and do not grow with text.
            boxes=[flow]
            layout,height,groups,inks,too_large=_shaped_layout(text,font,text_options,boxes,True,available,options['align'],radius)
        if not too_large:break
        if font.pixelSize()<=8:
            painter.restore();return False # Preserve original instead of a clipped opaque replacement.
        font.setPixelSize(max(8,font.pixelSize()-2))
    # Fit the shaped glyphs before painting: resizing text must never repaint a cover.
    background=QColor(options['background_color']); background.setAlphaF(options['background_opacity'])
    if options.get('_cover_boxes') is not None:
        if options.get('background_enabled',True):
            for box in options['_cover_boxes']: painter.fillRect(QRectF(*box),background)
        removal=QColor(options['background_color']);removal.setAlpha(255)
        if options.get('cover_enabled',True) and '_removal_boxes' in options:
            for box in options['_removal_boxes']:painter.fillRect(QRectF(*box),removal)
    y=max(padding,{'top':padding,'center':(rectangle.height()-height)/2,'bottom':rectangle.height()-height-padding}[options['vertical_align']])
    if not options['cover_enabled'] and options.get('background_enabled',True):
        pass # Each shaped line gets its own bounded decoration below.
    if not tight and options.get('background_enabled',True):
        for index in range(layout.lineCount()):
            line=layout.lineAt(index);position=line.position()
            painter.fillRect(QRectF(rectangle.x()+padding+position.x()-4,rectangle.y()+y+position.y()-2,
                line.naturalTextWidth()+8,line.height()+4),background)
    painter.setClipRect(rectangle)
    if tight:
        clip=QPainterPath(); clip.setFillRule(Qt.FillRule.WindingFill)
        for box in boxes: clip.addRect(box)
        painter.setClipPath(clip,Qt.ClipOperation.IntersectClip)
        for index,lines in groups.items():
            delta=boxes[index].center()-inks[index].center()
            if '_removal_boxes' in options:
                if options['align']=='left':delta.setX(boxes[index].left()+radius-inks[index].left())
                elif options['align']=='right':delta.setX(boxes[index].right()-radius-inks[index].right())
            for line in lines: line.setPosition(line.position()+delta)
    origin=QPointF() if tight else QPointF(rectangle.x()+padding,rectangle.y()+y)
    # Paint the stroke behind the shaped glyphs, then the opaque text fill.
    # QTextCharFormat textOutline paints into the glyph and erodes white stems.
    if radius:
        painter.setPen(QColor(options['outline_color']))
        for dx in range(-radius,radius+1):
            for dy in range(-radius,radius+1):
                if dx*dx+dy*dy<=radius*radius+1: layout.draw(painter,origin+QPointF(dx,dy))
    painter.setPen(QColor(options['text_color']))
    layout.draw(painter,origin)
    painter.restore()
    return True


class OverlayWindow(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|
                         Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowTitle('DragonLens Overlay')
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.text=''; self.options=None; self.language='hu'; self.last_rect=None
        self.hidden_for_capture=False
        self.render_callback=None; self.render_token=None; self.render_started=0.; self.last_render_stamp=None
        self.presentation_allowed=True; self.routing_generation=0;self._layer_reset=False
        self.last_fit_succeeded=False

    def set_presentation_allowed(self,allowed,generation):
        if self.presentation_allowed==allowed and self.routing_generation==generation:return
        if not allowed and self.hidden_for_capture:self._layer_reset=True
        self.presentation_allowed=allowed;self.routing_generation=generation
        self.text='';self.options=None;self.render_callback=None;self.render_started=0.;self.last_render_stamp=None
        self.hide()
        if allowed and self._layer_reset:
            self.capture_hidden(False);self._layer_reset=False

    def capture_hidden(self,hide):
        if not self.presentation_allowed:
            if self.hidden_for_capture:self._layer_reset=True
            self.hidden_for_capture=False;self.hide();return
        import ctypes
        from .windows import _user32
        hwnd=int(self.winId()); api=_user32()
        api.SetLayeredWindowAttributes.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_ubyte,ctypes.c_uint]
        self.hidden_for_capture=hide
        if hide:
            if not api.SetLayeredWindowAttributes(hwnd,0,0,2): raise ctypes.WinError()
        else:
            api.SetLayeredWindowAttributes(hwnd,0,255,2)
            # Qt uses UpdateLayeredWindow: LWA must be reset before the next Qt paint.
            style=api.GetWindowLongPtrW(hwnd,-20)
            api.SetWindowLongPtrW(hwnd,-20,style & ~0x80000)
            api.SetWindowLongPtrW(hwnd,-20,style | 0x80000)
            self.update(); self.repaint()

    def present_region(self,state,rectangle,options,language):
        if not self.presentation_allowed:self.hide();return
        if not state.get('translation') or rectangle is None:
            self.hide(); return
        self.text=state['translation']; self.options=dict(options,_source_text=state.get('accepted_text',state.get('source_text',''))); self.language=language
        self.render_token=state.get('generation')
        stamp=state.get('render_started',0.)
        if stamp!=self.last_render_stamp: self.render_started=stamp
        if not self.isVisible():
            self.show(); set_click_through(int(self.winId()))
        if rectangle!=self.last_rect:
            position_overlay(int(self.winId()),rectangle); self.last_rect=rectangle
        if not self.hidden_for_capture: self.update()

    def present(self,state,settings):
        if not self.presentation_allowed:self.hide();return
        if not state['running'] or not state['connected'] or not state['translation'] or not state['rect']:
            self.hide(); return
        x,y,w,h=state['rect']; r=settings['profiles'][settings['platform_profile']]['region']; o=settings['overlay']
        rectangle=(round(x+w*r['x'])+o['offset_x_px'],round(y+h*r['y'])+o['offset_y_px'],round(w*r['w']),round(h*r['h']))
        self.text=state['translation']; self.options=o; self.language=settings['target_language']
        if not self.isVisible():
            self.show(); set_click_through(int(self.winId()))
        if rectangle!=self.last_rect:
            position_overlay(int(self.winId()),rectangle); self.last_rect=rectangle
        self.update()

    def paintEvent(self,event):
        if self.presentation_allowed and self.options and not self.hidden_for_capture:
            options=dict(self.options); ratio=self.devicePixelRatioF()
            painter=QPainter(self); rectangle=QRectF(self.rect())
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(rectangle,Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            if options.get('_tight_cover'):
                painter.scale(1/ratio,1/ratio)
                if self.last_rect: rectangle=QRectF(0,0,*self.last_rect[2:])
                else: rectangle=QRectF(0,0,self.width()*ratio,self.height()*ratio)
            self.last_fit_succeeded=draw_subtitle(painter,rectangle,self.text,options,self.language); painter.end()
            if self.render_callback and self.render_started:
                if self.last_fit_succeeded:self.render_callback(self.render_token,self.render_started)
                self.last_render_stamp=self.render_started; self.render_started=0.


class SubtitlePreview(QWidget):
    def __init__(self):
        super().__init__(); self.setMinimumSize(360,230)
        self.options=None; self.language='hu'
    def draw_preview(self,painter):
        from .region_analysis import subtitle_model
        rect,options=subtitle_model((0,0,self.width(),self.height()),
            [(24,max(8,self.height()/2-24),max(1,self.width()-48),48)],self.options)
        if rect:
            painter.save();painter.translate(rect[0],rect[1])
            draw_subtitle(painter,QRectF(0,0,*rect[2:]),SAMPLES[self.language],options,self.language)
            painter.restore()
    def paintEvent(self,event):
        painter=QPainter(self); painter.fillRect(self.rect(),QColor('#05080D'))
        painter.setPen(QPen(QColor(30,123,255,20)))
        for x in range(0,self.width(),36): painter.drawLine(x,0,x,self.height())
        for y in range(0,self.height(),36): painter.drawLine(0,y,self.width(),y)
        if self.options:self.draw_preview(painter)
