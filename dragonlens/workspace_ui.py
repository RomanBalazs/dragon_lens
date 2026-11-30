"""Native presentation of the existing controllers; no capture, HTTP or workers."""
from PySide6.QtCore import Qt,QSize,QRectF,QUrl,QPointF
from PySide6.QtGui import QPainter,QPen,QColor,QPixmap,QIcon,QDesktopServices,QPolygonF
from PySide6.QtWidgets import (QWidget,QFrame,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,
    QPushButton,QStackedWidget,QScrollArea,QSizePolicy,QAbstractItemView,QBoxLayout,QStyledItemDelegate,QStyleOptionViewItem,QStyle)
from .paths import ASSETS
from .version import VERSION
from .theme import ReadableCheckBox,WARNING_STYLES

from .release_config import WEBSITE,REPOSITORY_URL,RELEASES_URL,PROFILE_URL
PAGES=('home','regions','translation','settings','tools','about')


def source_is_foreground(hwnd):
    """Presentation-only observation on editor entry; never an editor gate."""
    from ctypes import wintypes
    from .windows import _user32
    api=_user32();api.GetForegroundWindow.argtypes=[];api.GetForegroundWindow.restype=wintypes.HWND
    return bool(hwnd and api.GetForegroundWindow()==hwnd)


def brand_pixmap(side,widget):
    return QIcon(str(ASSETS/'dragonlens.ico')).pixmap(QSize(side,side),widget.devicePixelRatioF())


def line_icon(kind):
    """Original small line icons drawn with Qt, independent of font glyphs."""
    pix=QPixmap(28,28);pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor('#4DA3FF'),1.7));p.setBrush(Qt.BrushStyle.NoBrush)
    if kind==0:
        p.drawPolyline([__import__('PySide6.QtCore',fromlist=['QPointF']).QPointF(x,y) for x,y in ((4,13),(14,4),(24,13))]);p.drawRect(7,13,14,11);p.drawRect(12,17,4,7)
    elif kind==1:
        p.drawRoundedRect(4,6,20,16,2,2);p.drawRect(8,16,12,3)
    elif kind==2:
        p.drawRoundedRect(3,5,15,13,3,3);p.drawRoundedRect(12,12,13,12,3,3);p.drawLine(7,10,14,10);p.drawLine(16,17,22,17)
    elif kind==3:
        p.drawEllipse(5,5,18,18);p.drawEllipse(11,11,6,6)
        for a,b,c,d in ((14,1,14,5),(14,23,14,27),(1,14,5,14),(23,14,27,14)):p.drawLine(a,b,c,d)
    elif kind==4:
        p.drawLine(7,23,22,8);p.drawEllipse(3,18,7,7);p.drawArc(15,2,11,11,190*16,260*16)
    elif kind==6:
        p.drawEllipse(4,4,20,20);p.drawLine(9,11,8,5);p.drawLine(19,11,20,5);p.drawArc(8,9,12,12,0,180*16);p.drawLine(10,22,10,26);p.drawLine(18,22,18,26)
    elif kind==7:
        p.setPen(QPen(QColor('#FFB4B4'),1.8));p.setBrush(QColor('#601E2C'))
        p.drawPolygon(QPolygonF([QPointF(14,3),QPointF(26,25),QPointF(2,25)]))
        p.drawLine(14,10,14,17);p.drawPoint(14,21)
    else:
        p.drawEllipse(4,4,20,20);p.drawLine(14,12,14,21);p.drawPoint(14,8)
    p.end();return QIcon(pix)


def label(text,role=None):
    w=QLabel(text);w.setTextFormat(Qt.TextFormat.PlainText);w.setWordWrap(True);w.setMinimumWidth(0)
    w.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
    if role:w.setObjectName(role)
    return w


class RegionDiagram(QWidget):
    def __init__(self,region,aspect=16/9,parent=None):
        super().__init__(parent);self.region=region;self.aspect=aspect;self.setMinimumSize(90,48);self.setMaximumWidth(180)
        self.setAccessibleName('ROI '+region['id'])
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        width=min(max(1,self.width()-8),max(1,self.height()-10)*self.aspect);height=width/self.aspect
        box=QRectF((self.width()-width)/2,(self.height()-height)/2,width,height)
        p.setPen(QPen(QColor('#28466A'),1));p.setBrush(QColor('#070D17'));p.drawRoundedRect(box,3,3)
        r=self.region;p.setPen(QPen(QColor('#4DA3FF'),1));p.setBrush(QColor(30,123,255,65))
        p.drawRect(QRectF(box.x()+r['x']*box.width(),box.y()+r['y']*box.height(),r['w']*box.width(),r['h']*box.height()));p.end()


class RegionDelegate(QStyledItemDelegate):
    def updateEditorGeometry(self,editor,option,index):
        # A check-state role is retained for the existing controller. The native
        # delegate otherwise reserves its own checkbox beside our complete card.
        editor.setGeometry(option.rect)
    def paint(self,painter,option,index):
        clean=QStyleOptionViewItem(option);self.initStyleOption(clean,index)
        clean.features&=~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator;clean.text=''
        clean.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem,clean,painter,clean.widget)


class Workspace(QWidget):
    def __init__(self,owner,page=0):
        super().__init__();self.owner=owner;self.tr=owner.tr;self.page_index=page;self.region_key=None;self.summary_key=None
        self.setObjectName('Workspace');self.root=QVBoxLayout(self);self.root.setContentsMargins(14,10,14,10);self.root.setSpacing(10)
        self.setStyleSheet('''QWidget#Workspace {background:#050A13;}
          QFrame#Sidebar {background:#0B1424;border:1px solid #14305A;border-radius:12px;}
          QPushButton[nav="true"] {text-align:left;background:transparent;border:1px solid transparent;padding:9px;min-height:24px;}
          QPushButton[nav="true"]:checked {background:#102747;border-color:#23538A;color:#69BAFF;}
          QPushButton:focus {border:1px solid #4DA3FF;}
          QLabel#PageTitle {font-size:23px;font-weight:700;color:#E8F1FF;}
          QLabel#Hero {font-family:Orbitron;font-size:28px;font-weight:700;color:#4DA3FF;}
          QLabel#Value {font-size:16px;font-weight:600;}
          QFrame#Footer {border-top:1px solid #14305A;background:transparent;}
          QListWidget {border:0;background:transparent;}
          QListWidget::item {border:0;padding:0px;}
          QListWidget::item:selected {border-color:#4DA3FF;border-radius:10px;background:#102241;}
        ''')
        header=QHBoxLayout();brand=QLabel('DRAGONLENS');brand.setObjectName('BrandTitle');brand.setStyleSheet('font-size:20px');header.addWidget(brand,1)
        header.addWidget(owner.mode_tabs);self.root.addLayout(header)
        body=QHBoxLayout();body.setSpacing(16);self.root.addLayout(body,1)
        self.sidebar=QFrame();self.sidebar.setObjectName('Sidebar');nav=QVBoxLayout(self.sidebar);self.nav_layout=nav;nav.setContentsMargins(10,14,10,14);nav.setSpacing(8)
        self.nav_brand=QLabel();self.nav_brand.setAlignment(Qt.AlignmentFlag.AlignCenter);self.nav_brand.setPixmap(brand_pixmap(84,owner));nav.addWidget(self.nav_brand)
        self.nav_buttons=[]
        for i,name in enumerate(PAGES):
            b=QPushButton(self.tr('workspace.'+name));b.setIcon(line_icon(i));b.setIconSize(QSize(24,24));b.setCheckable(True);b.setProperty('nav',True)
            b.setAccessibleName(self.tr('workspace.'+name));b.setToolTip(b.text());b.clicked.connect(lambda _,i=i:self.navigate(i));nav.addWidget(b);self.nav_buttons.append(b)
        nav.addStretch();self.lab=label('Dragon989 Labs','Kicker');nav.addWidget(self.lab);body.addWidget(self.sidebar)
        self.stack=QStackedWidget();self.stack.setMinimumWidth(0);body.addWidget(self.stack,1);self.pages=[];self.page_layouts=[]
        for name in PAGES:
            scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            panel=QWidget();lay=QVBoxLayout(panel);lay.setContentsMargins(0,0,8,8);lay.setSpacing(14);lay.addWidget(label(self.tr('workspace.'+name),'PageTitle'))
            scroll.setWidget(panel);self.stack.addWidget(scroll);self.pages.append(scroll);self.page_layouts.append(lay)
        # Hidden compatibility controls remain owned; visible choices live in Settings.
        for control in (owner.platform,owner.capture_mode):control.setParent(self);control.hide()
        self.home();self.regions_page();self.translation();self.settings_page();self.tools();self.about()
        for lay in self.page_layouts:lay.addStretch()
        self.root.addWidget(owner.update_banner)
        footer=QFrame();footer.setObjectName('Footer');fl=QVBoxLayout(footer);fl.setContentsMargins(0,8,0,0);fl.setSpacing(4)
        fl.addWidget(owner.save_button);fl.addWidget(owner.start);fl.addWidget(owner.status);self.root.addWidget(footer)
        owner.start.setStyleSheet('min-height:42px;max-height:42px;padding:0px 12px;');owner.start.setFixedHeight(44)
        self.footer=footer;self.navigate(page);self.set_mode(owner.settings.get()['ui']['mode']);self.adapt()

    def card(self,title,layout=None):
        f=QFrame();f.setObjectName('Card');lay=QVBoxLayout(f);lay.setContentsMargins(18,16,18,16);lay.setSpacing(10)
        if title:lay.addWidget(label(title,'Section'))
        if layout:layout.addWidget(f)
        return f,lay

    def button(self,text,callback,layout):
        b=QPushButton(self.tr(text));b.clicked.connect(callback);b.setMinimumWidth(0);layout.addWidget(b);return b

    def warning_card(self,title,body,layout):
        card=QFrame();card.setObjectName('WarningCard');card.setStyleSheet(WARNING_STYLES)
        contents=QVBoxLayout(card);contents.setContentsMargins(16,12,16,12);contents.setSpacing(8)
        heading=QHBoxLayout();heading.setSpacing(10)
        icon=QLabel();icon.setPixmap(line_icon(7).pixmap(QSize(26,26)));icon.setFixedSize(28,28);heading.addWidget(icon)
        heading.addWidget(label(title,'WarningTitle'),1);contents.addLayout(heading)
        contents.addWidget(label(body));layout.addWidget(card)
        return card,contents

    def home(self):
        lay=self.page_layouts[0];hero,h=self.card('',lay);h.addWidget(label('DRAGONLENS','Hero'));h.addWidget(label('Dragon989 Labs · BUILD · LEARN · AUTOMATE','Kicker'))
        self.summary=label('');h.addWidget(self.summary)
        self.home_actions=QWidget();self.home_line=QHBoxLayout(self.home_actions);self.home_line.setContentsMargins(0,0,0,0)
        self.button('workspace.regions',lambda:self.navigate(1),self.home_line);self.button('style',self.owner.open_style,self.home_line);self.button('settings',self.owner.open_settings,self.home_line);h.addWidget(self.home_actions)
        self.home_warning,_=self.warning_card(self.tr('workspace.advisory_title'),self.tr('workspace.advisory_body'),lay)

    def regions_page(self):
        w=self.owner;lay=self.page_layouts[1];_,source=self.card('',lay);source.addWidget(w.capture_source_label);w.capture_source_label.show()
        line=QHBoxLayout();line.addWidget(w.monitor,1);line.addWidget(w.region_refresh);source.addLayout(line)
        self.foreground_warning,warning=self.warning_card(self.tr('workspace.foreground_title'),self.tr('workspace.foreground_body'),lay)
        self.foreground_detail=label('','WarningDetail');self.foreground_detail.hide();warning.addWidget(self.foreground_detail)
        self.foreground_warning.setVisible(w.settings.get()['capture_mode']=='window')
        self.region_count=label('0 / 3','Section');lay.addWidget(self.region_count)
        w.regions.setMinimumWidth(0);w.regions.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        w.regions.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);w.regions.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w.regions.setStyleSheet('');lay.addWidget(w.regions)
        w.regions.setItemDelegate(RegionDelegate(w.regions))
        from PySide6.QtWidgets import QListView
        w.regions.setResizeMode(QListView.ResizeMode.Adjust)
        line=QHBoxLayout();line.addWidget(w.add);line.addWidget(w.edit);line.addWidget(w.remove);lay.addLayout(line)
        self.region_hint=label(self.tr('preview_hint'),'Muted');lay.addWidget(self.region_hint)

    def translation(self):
        w=self.owner;lay=self.page_layouts[2];_,c=self.card(self.tr('workspace.languages'),lay)
        c.addWidget(label(self.tr('source_language')));c.addWidget(w.source);c.addWidget(label(self.tr('target_language')));c.addWidget(w.target)
        _,c=self.card(self.tr('backend'),lay);c.addWidget(w.provider);c.addWidget(w.provider_help);w.provider_help.setWordWrap(True);w.provider_help.show();c.addWidget(w.deepl_hint)
        self.button('glossary',w.open_settings,c);self.button('details',w.show_previews,c)

    def settings_page(self):
        w=self.owner;lay=self.page_layouts[3];self.settings_cards=QWidget();self.settings_columns=QBoxLayout(QBoxLayout.Direction.LeftToRight,self.settings_cards);self.settings_columns.setContentsMargins(0,0,0,0);self.settings_columns.setSpacing(14);lay.addWidget(self.settings_cards)
        _,a=self.card(self.tr('general'),self.settings_columns);a.addWidget(label(self.tr('workspace.settings_summary'),'Muted'));self.button('settings',w.open_settings,a)
        _,b=self.card(self.tr('style'),self.settings_columns);b.addWidget(w.game_style);b.addWidget(w.style_button)
        _,s=self.card(self.tr('stream.streamer'),lay);s.addWidget(w.stream_controls)

    def tools(self):
        w=self.owner;lay=self.page_layouts[4];_,a=self.card('OBS',lay)
        for b in (w.obs_ready_button,w.capture_check_button,w.output_button,w.obs_help_button):a.addWidget(b)
        _,b=self.card(self.tr('details'),lay);b.addWidget(w.stream_details);self.button('style',w.open_style,b);self.button('workspace.regions',lambda:self.navigate(1),b)

    def about(self):
        w=self.owner;lay=self.page_layouts[5];_,a=self.card('DragonLens '+VERSION,lay)
        branding=QHBoxLayout();self.about_brand=QLabel();self.about_brand.setFixedSize(72,72);self.about_brand.setPixmap(brand_pixmap(72,w));branding.addWidget(self.about_brand)
        branding.addWidget(label('Dragon989 · Dragon989 Labs','Value'),1);a.addLayout(branding)
        a.addWidget(label(self.tr('workspace.build'),'Muted'));a.addWidget(label(self.tr('workspace.license'),'Muted'))
        self.website=self.button('workspace.website',lambda:QDesktopServices.openUrl(QUrl(WEBSITE)),a);self.website.setToolTip(WEBSITE)
        self.github=self.button('workspace.github',lambda:QDesktopServices.openUrl(QUrl(REPOSITORY_URL)),a);self.github.setIcon(line_icon(6));self.github.setToolTip(REPOSITORY_URL)
        self.releases=self.button('release.releases',lambda:QDesktopServices.openUrl(QUrl(RELEASES_URL)),a);self.releases.setToolTip(RELEASES_URL)
        self.profile=self.button('release.profile',lambda:QDesktopServices.openUrl(QUrl(PROFILE_URL)),a);self.profile.setToolTip(PROFILE_URL)
        from .update_ui import UpdateController,UpdatePanel
        if not hasattr(w,'production_updates'):w.production_updates=UpdateController(w)
        _,updates=self.card(self.tr('release.title'),lay);updates.addWidget(UpdatePanel(w.production_updates))
        _,b=self.card(self.tr('support.title'),lay);b.addWidget(w.support_button);b.addWidget(w.issues_button)

    def navigate(self,index):
        self.page_index=max(0,min(5,index));self.stack.setCurrentIndex(self.page_index)
        for i,b in enumerate(self.nav_buttons):b.setChecked(i==self.page_index)

    def set_mode(self,mode):
        self.owner.stream_controls.setVisible(mode=='streamer')
        for b in (self.owner.obs_ready_button,self.owner.capture_check_button,self.owner.output_button):
            b.setEnabled(mode=='streamer');b.setToolTip('' if mode=='streamer' else self.tr('workspace.streamer_only'))

    def decorate_regions(self,regions,bounds=None):
        w=self.owner;self.region_count.setText(f'{len(regions)} / 3 · '+self.tr('workspace.regions'))
        width,height=(bounds[2:4] if bounds else (0,0))
        for i,r in enumerate(regions):
            item=w.regions.item(i)
            if item is None:continue
            previous=w.regions.itemWidget(item)
            if previous:previous.hide()
            widget=QWidget();row=QHBoxLayout(widget);row.setContentsMargins(12,8,12,8);row.setSpacing(12)
            widget.setMinimumWidth(0);widget.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            box=ReadableCheckBox(self.tr('region_number',number=r['id']));box.setChecked(r['active'])
            box.setEnabled(bool(item.flags()&Qt.ItemFlag.ItemIsEnabled));box.toggled.connect(lambda on,item=item:item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked))
            row.addWidget(box);row.addWidget(RegionDiagram(r,width/height if width and height else 16/9),1)
            x,y,rw,rh=(round(r[k]*v) for k,v in zip(('x','y','w','h'),(width,height,width,height)))
            info=label(f'{x}, {y}\n{rw} × {rh} px' if width and height else self.tr('workspace.size_unknown'),'Muted');info.setMaximumWidth(150);row.addWidget(info)
            actions=QVBoxLayout();row.addLayout(actions)
            for text,callback in (('edit_region',w.edit_region),('delete',w.delete_region)):
                button=QPushButton(self.tr(text));button.setMaximumWidth(130)
                button.setStyleSheet('padding:0px 8px;min-height:28px;max-height:28px;')
                button.setProperty('region_action',text)
                button.clicked.connect(lambda _,item=item,callback=callback:self.region_action(item,callback));actions.addWidget(button)
            # The selected card shares the established Edit/Delete controllers below.
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,False)
            item.setText('');item.setFlags(item.flags()&~Qt.ItemFlag.ItemIsUserCheckable)
            item.setSizeHint(QSize(0,86));w.regions.setItemWidget(item,widget)
        w.regions.setFixedHeight(max(36,len(regions)*88+8))

    def region_action(self,item,callback):
        self.owner.regions.setCurrentItem(item);callback()

    def editor_attempt(self,action):
        c=self.owner.settings.get()
        if c['capture_mode']!='window':return
        record=self.owner.source_record() or {}
        if record.get('hwnd') and not source_is_foreground(record['hwnd']):
            self.foreground_detail.setText(self.tr('workspace.foreground_attempt',action=self.tr('add' if action=='add' else 'edit_region')))
            self.foreground_detail.show()
            if self.page_index==1:self.pages[1].ensureWidgetVisible(self.foreground_warning,0,10)
        else:self.foreground_detail.hide()

    def refresh(self,state,c):
        w=self.owner;regions=w.selected_regions(c)[1]
        self.foreground_warning.setVisible(c['capture_mode']=='window')
        bounds=state.get('window_rect') if c['capture_mode']=='window' else next((m.rect for m in state['monitors'] if m.id==c['selected_monitor']),None)
        key=(repr(regions),tuple(bounds) if bounds else None,w.regions.count())
        if key!=self.region_key:self.region_key=key;self.decorate_regions(regions,bounds)
        for button in w.regions.findChildren(QPushButton):
            if button.property('region_action')=='edit_region':button.setEnabled(w.edit.isEnabled());button.setToolTip(w.edit.toolTip())
        text=w.monitor.currentText()+'\n'+f'{sum(r["active"] for r in regions)} / 3 · '+self.tr('workspace.regions')+'\n'+w.provider.currentText()+'\n'+w.status.text()
        if text!=self.summary_key:self.summary_key=text;self.summary.setText(text)
        self.region_hint.setText(w.add.toolTip() or self.tr('preview_hint'))

    def adapt(self):
        compact=self.owner.width()<940;self.sidebar.setFixedWidth(60 if compact else 196)
        short=self.owner.height()<600
        self.nav_brand.setVisible(not compact and not short);self.lab.setVisible(not compact and not short)
        self.nav_layout.setSpacing(4 if short else 8)
        for i,b in enumerate(self.nav_buttons):
            b.setText('' if compact else self.tr('workspace.'+PAGES[i]))
            b.setStyleSheet('padding:4px;min-height:20px;' if short else '')
        direction=QBoxLayout.Direction.TopToBottom if self.owner.width()<1000 else QBoxLayout.Direction.LeftToRight
        self.settings_columns.setDirection(direction);self.home_line.setDirection(direction)

    def fit_window(self):
        w=self.owner;screen=w.screen()
        if not screen:return
        available=screen.availableGeometry();frame_extra=max(32,w.frameGeometry().height()-w.height())
        w.setMinimumSize(min(480,available.width()),min(300,max(200,available.height()-frame_extra)))
        w.resize(min(w.width(),available.width()),min(w.height(),available.height()-frame_extra))
        w.move(max(available.left(),min(w.x(),available.right()-w.frameGeometry().width()+1)),max(available.top(),min(w.y(),available.bottom()-w.frameGeometry().height()+1)))
        self.adapt()
