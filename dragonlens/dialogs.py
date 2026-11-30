"""Transactional subtitle style and focused settings dialogs."""
import copy
import logging
import threading
from PySide6.QtCore import Qt,Signal,QTimer,QRectF,QEvent
from PySide6.QtGui import QColor,QDesktopServices,QPainter
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QWidget,QScrollArea,
 QLabel,QPushButton,QCheckBox,QComboBox,QSpinBox,QDoubleSpinBox,QSlider,QFontComboBox,QColorDialog,
 QDialogButtonBox,QGroupBox,QLineEdit,QPlainTextEdit,QMessageBox,QTextBrowser,QBoxLayout)
from .ui_controls import DialogGeometry,EndpointEdit,number_slider,wrap_form,RecommendedFonts
from .overlay import SubtitlePreview,draw_subtitle,SAMPLES
from .theme import DIALOG_STYLES,DIALOG_FORM_SPACING,DIALOG_SLIDER_GAP,DIALOG_CHECKBOX_GAP,ReadableCheckBox

def dialog_form(form):
    wrap_form(form); form.setVerticalSpacing(DIALOG_FORM_SPACING); form.setContentsMargins(0,0,0,0)

def dialog_slider(*args,**kwargs):
    row,slider,spin=number_slider(*args,**kwargs)
    row.layout().setSpacing(DIALOG_SLIDER_GAP)
    return row,slider,spin

def hint_label(text):
    from html import escape
    label=QLabel('<p style="line-height:140%;margin:0;">'+escape(text).replace('\n','<br>')+'</p>')
    label.setTextFormat(Qt.TextFormat.RichText); label.setWordWrap(True); label.setProperty('role','hint')
    label.setAccessibleName(text)
    return label

class FormPreview(SubtitlePreview):
    def paintEvent(self,event):
        painter=QPainter(self); painter.fillRect(self.rect(),QColor('#555B64'))
        if self.options:self.draw_preview(painter)

from .providers import PROVIDERS,PRESETS,label,credential_target
from .credentials import save_key,read_key
from .languages import LANGUAGES
from .glossary import Glossary

class ObsSetupHelpDialog(QDialog):
    """In-memory OBS instructions; independent of settings and OBS connections."""
    def __init__(self,tr,parent=None):
        super().__init__(parent)
        words=tr.values if tr.code=='hu' else tr.english
        self.setWindowTitle(words['help.obs.title']); self.setModal(True)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setStyleSheet(DIALOG_STYLES)
        layout=QVBoxLayout(self)
        self.browser=QTextBrowser(self); self.browser.setReadOnly(True)
        self.browser.setOpenLinks(False); self.browser.setOpenExternalLinks(False)
        self.browser.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse|Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.browser.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        from PySide6.QtGui import QTextOption
        self.browser.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.browser.document().setDefaultStyleSheet('h2 {font-size:15pt;margin-top:18px;} p {line-height:140%;} td {border:1px solid #1F3558;}')
        sections=('section_enable','section_port','section_auth','section_password','section_password_in_app','section_errors')
        body=''.join(words['help.obs.'+name] for name in sections)
        rows=''.join(words['help.obs.errors_row_'+str(i)] for i in range(1,4))
        self.browser.setHtml(body+'<table width="100%" cellspacing="0" cellpadding="6">'+rows+'</table>')
        layout.addWidget(self.browser,1)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close,self)
        self.buttons.button(QDialogButtonBox.StandardButton.Close).setText(words['close'])
        self.buttons.rejected.connect(self.reject); layout.addWidget(self.buttons)
        # Do not use DialogGeometry: opening/closing help must not persist state.
        screen=(parent.screen() if parent else self.screen()).availableGeometry()
        # Reserve both title-bar space and the centering offset at high DPI.
        width=max(1,screen.width()-32); height=max(1,screen.height()-80)
        self.setMinimumSize(min(560,width),min(600,height))
        self.setMaximumSize(width,height); self.resize(min(680,width),min(740,height))
        self.move(screen.center()-self.rect().center())


class HelpDialog(ObsSetupHelpDialog):
    """The same guide can retry preflight without dismissing the modal help."""
    def __init__(self,tr,parent=None,retry=None):
        super().__init__(tr,parent)
        if retry is not None:
            words=tr.values if tr.code=='hu' else tr.english
            self.retry_button=self.buttons.addButton(words['help.obs.ready.retry'],QDialogButtonBox.ButtonRole.ActionRole)
            self.retry_button.clicked.connect(retry)


def save_reason(tr,error):
    import errno,os
    code=getattr(error,'winerror',None)
    if isinstance(error,PermissionError) or code in (5,19): return tr('save.reason.permission')
    if code in (32,33): return tr('save.reason.locked')
    if getattr(error,'errno',None)==errno.ENOSPC: return tr('save.reason.space')
    if code: return tr('save.reason.windows',code=code)
    code=getattr(error,'errno',None)
    if code: return os.strerror(code)
    return tr('save.reason.invalid') if isinstance(error,ValueError) else tr('save.reason.type',kind=type(error).__name__)

def show_saved(parent,tr,location):
    box=QMessageBox(parent); box.setIcon(QMessageBox.Icon.Information); box.setWindowTitle(tr('save.ok.title'))
    box.setModal(True)
    box.setText(tr('save.ok.'+location)); box.setInformativeText(tr('save.apply_notice'))
    box.setStandardButtons(QMessageBox.StandardButton.Ok); box.exec()

def show_save_error(parent,tr,reason):
    QMessageBox.critical(parent,tr('save.error.title'),tr('save.error',reason=reason))

def ask_unsaved(parent,tr):
    box=QMessageBox(parent); box.setWindowTitle(tr('save.unsaved.title')); box.setText(tr('save.unsaved'))
    save=box.addButton(tr('main.save'),QMessageBox.ButtonRole.AcceptRole)
    discard=box.addButton(tr('save.discard'),QMessageBox.ButtonRole.DestructiveRole)
    cancel=box.addButton(tr('cancel'),QMessageBox.ButtonRole.RejectRole); box.setDefaultButton(cancel); box.setEscapeButton(cancel)
    box.exec(); return 'save' if box.clickedButton()==save else 'discard' if box.clickedButton()==discard else 'cancel'

def mark_dirty(button,dirty):
    button.setProperty('dirty',dirty)
    button.setStyleSheet('border:1px solid #1E7BFF;' if dirty else '')

class SaveFieldError(ValueError):
    def __init__(self,field,widget=None): self.field=field; self.widget=widget

class ExternalSave:
    """In-memory vault transaction. Nothing here is placed in a settings object."""
    def __init__(self,keys,settings):
        self.keys=dict(keys); self.settings=settings; self.previous={}; self.changed=[]; self.startup_changed=False
    def apply(self):
        from .windows import startup_enabled
        import sys
        for target,secret in self.keys.items():
            if not secret.strip(): continue
            self.previous[target]=read_key(target); self.changed.append(target)
            save_key(secret,target)
        old=self.settings.saved()['start_with_windows']; new=self.settings.get()['start_with_windows']
        if old!=new:
            if not getattr(sys,'frozen',False): raise OSError(1,'Requires EXE')
            self.startup_changed=True; startup_enabled(new,sys.executable)
    def rollback(self):
        from .credentials import delete_key
        from .windows import startup_enabled
        import sys
        if self.startup_changed: startup_enabled(self.settings.saved()['start_with_windows'],sys.executable)
        for target in reversed(self.changed):
            old=self.previous[target]
            if old: save_key(old,target)
            else: delete_key(target)

def combo(items,current,callback):
    box=QComboBox()
    for text,data in items: box.addItem(text,data)
    box.setCurrentIndex(max(0,box.findData(current)))
    box.currentIndexChanged.connect(lambda _:callback(box.currentData()))
    return box

def check(text,value,callback):
    box=ReadableCheckBox(text); box.setChecked(value); box.toggled.connect(callback); return box


class StyleDialog(DialogGeometry,QDialog):
    def __init__(self,settings,tr,parent=None):
        super().__init__(parent); self.settings=settings; self.tr=tr; c=settings.get(); self.original=c['overlay']
        self.original_override=c['style_manual_override']; self.original_ratio=c['style_size_ratio'];self.manual_changed=False
        self.draft=copy.deepcopy(self.original); self.ratio_value=c['style_size_ratio']; self.setWindowTitle(tr('style'))
        self.setStyleSheet(DIALOG_STYLES)
        self.preview_timer=QTimer(self); self.preview_timer.setSingleShot(True); self.preview_timer.setInterval(50)
        self.preview_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.preview_timer.timeout.connect(self.apply_draft)
        outer=QVBoxLayout(self); self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True)
        panel=QWidget(); body=QVBoxLayout(panel); body.setContentsMargins(4,4,4,4); form=QFormLayout(); body.addLayout(form)
        self.scroll.setWidget(panel); outer.addWidget(self.scroll,1)
        self.font=QFontComboBox(); recommended=RecommendedFonts(self.font)
        original_model=self.font.model(); original_model.setParent(recommended); recommended.setSourceModel(original_model)
        self.font.setModel(recommended); recommended.sort(0)
        self.font.setCurrentFont(__import__('PySide6.QtGui',fromlist=['QFont']).QFont(self.draft['font_family']))
        self.font.setMinimumWidth(180); self.font.setToolTip(tr('recommended_fonts'))
        self.font.currentFontChanged.connect(lambda f:self.queue_change(font_family=f.family())); form.addRow(tr('font_family'),self.font)
        self.weight=combo([(tr('weight_'+str(100 if v==200 else v)),v) for v in (200,400,500,700,800,900)],self.draft['font_weight'],lambda v:self.queue_change(font_weight=v))
        form.addRow(tr('font_weight'),self.weight); form.addRow(check(tr('italic'),self.draft['italic'],lambda v:self.queue_change(italic=v)))
        row,self.size_slider,self.size_spin=dialog_slider(self.draft['font_size_px'],8,120,1,lambda v:self.queue_change(font_size_px=v))
        form.addRow(tr('font_size'),row)
        self.hex_fields={}; self.swatches={}
        for key,title in [('text_color','text_color'),('outline_color','outline_color'),('background_color','background')]:
            row=QWidget(); line=QHBoxLayout(row); line.setContentsMargins(0,0,0,0)
            button=QPushButton(''); button.setFixedSize(60,24); button.setStyleSheet('padding:0px;min-height:22px;max-height:22px;background:'+self.draft[key])
            value=QLineEdit(self.draft[key]); value.setMaximumWidth(150); self.hex_fields[key]=value; self.swatches[key]=button
            button.clicked.connect(lambda _,k=key,b=button:self.choose_color(k,b))
            value.editingFinished.connect(lambda k=key:self.hex_changed(k)); line.addWidget(button); line.addWidget(value); line.addStretch(); form.addRow(tr(title),row)
        form.addRow(check(tr('outline_on'),self.draft['outline_enabled'],lambda v:self.queue_change(outline_enabled=v)))
        row,self.outline_slider,self.outline_spin=dialog_slider(self.draft['outline_width_px'],0,8,1,lambda v:self.queue_change(outline_width_px=v))
        self.outline_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons); form.addRow(tr('outline_width'),row)
        row,self.opacity_slider,self.opacity=dialog_slider(round(self.draft['background_opacity']*100),0,100,1,lambda v:self.queue_change(background_opacity=v/100))
        self.opacity.setSuffix(' %'); form.addRow(tr('opacity'),row)
        for widget in (self.opacity,self.opacity_slider):widget.setToolTip(tr('style.decoration_hint'))
        form.addRow(tr('align'),combo([(tr(k),k) for k in ('left','center','right')],self.draft['align'],lambda v:self.queue_change(align=v)))
        self.mode_box=combo([(tr('mode_cover'),'cover'),(tr('mode_beside'),'beside')],self.draft['mode'],lambda v:self.queue_change(mode=v))
        self.mode_box.setEnabled(c['capture_mode']=='monitor'); form.addRow(tr('overlay_mode'),self.mode_box)
        self.mode_box.setToolTip('Window capture uses Cover mode.' if not self.mode_box.isEnabled() else '')
        row,self.ratio_slider,self.ratio_spin=dialog_slider(self.ratio_value,.4,1.,.01,self.ratio_changed,True); form.addRow(tr('style_size_ratio'),row)
        # Keep invalid typed numbers from being clamped to a different style.
        self.style_numbers=(self.size_spin,self.outline_spin,self.opacity,self.ratio_spin)
        for spin in self.style_numbers:
            spin.setKeyboardTracking(False)
            spin.setCorrectionMode(QSpinBox.CorrectionMode.CorrectToPreviousValue)
            spin.installEventFilter(self); spin.lineEdit().installEventFilter(self)
        self.preview=FormPreview(); self.preview.setMinimumSize(0,150); self.preview.setFixedHeight(150)
        self.preview.options=self.draft; self.preview.language=c['target_language']; self.preview.setStyleSheet('background:#555B64;'); body.addWidget(self.preview)
        self.buttons=QDialogButtonBox(); self.buttons.addButton(tr('save'),QDialogButtonBox.ButtonRole.AcceptRole); self.buttons.addButton(tr('cancel'),QDialogButtonBox.ButtonRole.RejectRole)
        reset=self.buttons.addButton(tr('reset_game_style'),QDialogButtonBox.ButtonRole.ResetRole); reset.clicked.connect(self.restore_game_style)
        self.buttons.accepted.connect(self.accept); self.buttons.rejected.connect(self.reject); outer.addWidget(self.buttons)
        dialog_form(form); self.lock_cover(); self.size_dialog('style',(640,760))
    def lock_cover(self):
        if self.settings.get()['capture_mode']=='window': self.draft['mode']='cover'
        for w in (self.opacity,self.opacity_slider):
            w.blockSignals(True); w.setValue(round(self.draft['background_opacity']*100)); w.setEnabled(True); w.blockSignals(False)
    def queue_change(self,**patch):
        self.manual_changed=True
        self.draft.update(patch); self.lock_cover()
        if not self.preview_timer.isActive(): self.preview_timer.start()
    def ratio_changed(self,value):
        self.ratio_value=value
        if not self.preview_timer.isActive(): self.preview_timer.start()
    def apply_draft(self):
        self.lock_cover(); self.settings.update({'overlay':self.draft,'style_manual_override':self.original_override or self.manual_changed,'style_size_ratio':self.ratio_value})
        # A fixed reference game glyph height makes the game-size ratio visible
        # without changing the saved manual font size or the rendering pipeline.
        from .region_analysis import effective_style
        self.preview.options=effective_style(self.settings.get(),{'_glyph_height':self.original['font_size_px']/.6,'_confidence':1.})
        self.preview.update()
    def eventFilter(self,watched,event):
        commit=event.type()==QEvent.Type.FocusOut or (event.type()==QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter))
        if commit:
            for spin in getattr(self,'style_numbers',()):
                if watched in (spin,spin.lineEdit()) and not spin.hasAcceptableInput():
                    spin.lineEdit().setText(spin.prefix()+spin.textFromValue(spin.value())+spin.suffix())
        return super().eventFilter(watched,event)
    def change(self,**patch): self.manual_changed=True;self.draft.update(patch); self.apply_draft()
    def hex_changed(self,key):
        import re
        field=self.hex_fields[key]; value=field.text().strip()
        if not re.fullmatch(r'#[0-9a-fA-F]{6}',value): field.setStyleSheet('border:1px solid #EF4444'); return
        field.setStyleSheet(''); self.swatches[key].setStyleSheet('padding:0px;min-height:22px;max-height:22px;background:'+value); self.queue_change(**{key:value})
    def choose_color(self,key,button):
        color=QColorDialog.getColor(QColor(self.draft[key]),self)
        if color.isValid(): self.hex_fields[key].setText(color.name()); self.hex_changed(key)
    def accept(self):
        for spin in self.style_numbers: spin.interpretText()
        self.preview_timer.stop(); self.apply_draft(); super().accept()
    def reject(self):
        self.preview_timer.stop(); self.settings.update({'overlay':self.original,'style_manual_override':self.original_override,'style_size_ratio':self.original_ratio}); super().reject()
    def restore_game_style(self):
        self.preview_timer.stop(); self.settings.update({'style_manual_override':False,'game_style_enabled':True}); super().accept()


class SettingsDialog(DialogGeometry,QDialog):
    tested=Signal(str)
    def __init__(self,settings,tr,runtime,parent):
        super().__init__(parent); self.settings=settings; self.tr=tr; self.runtime=runtime; self.owner=parent
        self.settings.begin_editing(); self.pending_keys={}; self.edited_glossaries={}; self.pending_editors={}; self.editors={}; self.rebuilding=False
        self.setWindowTitle(tr('settings')); self.outer=QVBoxLayout(self)
        self.setStyleSheet(DIALOG_STYLES)
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True); self.outer.addWidget(self.scroll)
        self.tested.connect(self.test_done); self.test_buttons=[]; self.rebuild(); self.size_dialog('settings',(1180,760))
        self.setMinimumWidth(min(520,self.maximumWidth()))
        self.dirty_timer=QTimer(self); self.dirty_timer.timeout.connect(lambda:self.refresh_dirty() if self.isVisible() else None); self.dirty_timer.start(100)
    def rebuild(self):
        if self.editors: self.remember_editors()
        self.rebuilding=True
        c=self.settings.get(); t=self.tr; self.setWindowTitle(t('settings')); self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if t.code=='ar' else Qt.LayoutDirection.LeftToRight)
        panel=QWidget(); layout=QVBoxLayout(panel); layout.setContentsMargins(2,2,2,2); layout.setSpacing(4); self.scroll.setWidget(panel); self.test_buttons=[]
        columns=QBoxLayout(QBoxLayout.Direction.LeftToRight);self.columns=columns; columns.setSpacing(16); layout.addLayout(columns)
        basic=QGroupBox(t('general')); form=QFormLayout(basic); columns.addWidget(basic,1)
        form.addRow(t('ui_language'),combo([(t('auto'),'auto')]+[(v[0],k) for k,v in LANGUAGES.items()],c['ui_language'],self.language))
        startup_row=QWidget(); startup_line=QHBoxLayout(startup_row); startup_line.setContentsMargins(0,0,0,0)
        startup_line.setSpacing(DIALOG_CHECKBOX_GAP)
        self.startup_box=check(t('start_windows'),c['start_with_windows'],self.autostart); startup_line.addWidget(self.startup_box)
        startup_line.addWidget(check(t('tray_close'),c['minimize_to_tray'],lambda v:self.settings.update({'minimize_to_tray':v})))
        form.addRow(startup_row)
        form.addRow(t('log_level'),combo([(v,v) for v in ('DEBUG','INFO','WARNING','ERROR')],c['log_level'],self.log_level))
        # Platform only suggests a new ROI. Existing source identity/regions are untouched.
        self.platform_choice=combo([('Xbox','xbox'),('PlayStation Remote Play','playstation'),(t('platform_other'),'other')],c['platform_profile'],lambda v:self.settings.update({'platform_profile':v}))
        form.addRow(t('platform'),self.platform_choice)
        self.capture_choice=combo([(t('capture_window'),'window'),(t('capture_monitor'),'monitor')],c['capture_mode'],self.capture_changed)
        self.capture_choice.setEnabled(not getattr(self.runtime,'snapshot',lambda:{'running':False})()['running'] and not getattr(self.owner,'editor_open',False))
        form.addRow(t('workspace.capture_mode'),self.capture_choice)
        form.addRow(t('stream.output_size'),combo([(t('stream.size_regions'),'regions'),('1920 × 1080','1080p')],c['streamer']['output_size'],lambda v:self.settings.update({'streamer':{'output_size':v}})))
        row,self.interval_slider,self.interval_spin=dialog_slider(c['poll_interval_sec'],.1,1.,.01,lambda v:self.settings.update({'poll_interval_sec':v}),True); form.addRow(t('sample_interval'),row)
        self.interval_spin.installEventFilter(self)
        experimental=check(t('experimental_single_frame'),c['experimental_single_frame'],self.single_frame)
        form.addRow(experimental)
        row,self.stability_slider,self.stability_spin=dialog_slider(min(5,c['stability_frames']),1 if c['experimental_single_frame'] else 2,5,1,lambda v:self.settings.update({'stability_frames':v})); form.addRow(t('stability_frames'),row)
        self.stability_spin.installEventFilter(self)
        form.addRow(check(t('allow_paid_auto'),c['allow_paid_auto'],lambda v:self.settings.update({'allow_paid_auto':v})))
        chain=hint_label(t('auto_explanation')); form.addRow(chain)
        keys=QGroupBox(t('translator_keys')); kform=QFormLayout(keys); columns.addWidget(keys,1)
        note=hint_label(label('google',c['providers'],t)+' · '+t('google_warning_short')); kform.addRow(note)
        public_url=EndpointEdit(c['google_public_endpoint']); public_url.setToolTip(c['google_public_endpoint'])
        self.public_url=public_url
        public_url.editingFinished.connect(lambda:self.public_endpoint(public_url.text().strip()))
        kform.addRow(QLabel(t('google_endpoint'))); kform.addRow(public_url)
        self.key_fields={}
        for backend in ('google_cloud','deepl','microsoft','llm'):
            group=QWidget(); row=QHBoxLayout(group); row.setContentsMargins(0,0,0,0)
            secret=QLineEdit(); secret.setEchoMode(QLineEdit.EchoMode.Password); secret.setPlaceholderText(t('key_stored') if read_key(credential_target(backend,c['providers'])) else t('key_required'))
            target=credential_target(backend,c['providers']); self.key_fields[target]=secret
            secret.setText(self.pending_keys.get(target,'')); secret.textChanged.connect(lambda value,target=target:self.stage_key(target,value))
            save=QPushButton(t('save')); save.clicked.connect(lambda _,b=backend,s=secret:self.save_secret(b,s))
            test=QPushButton(t('test')); test.clicked.connect(lambda _,b=backend:self.test_provider(b)); self.test_buttons.append(test)
            save.setFixedWidth(80); test.setFixedWidth(80); secret.setMinimumWidth(90); row.setSpacing(4); row.addWidget(secret,1); row.addWidget(save); row.addWidget(test); kform.addRow(label(backend,c['providers'],t),group)
            if backend=='llm':
                from .providers import available
                inactive=QLabel(t('llm_inactive') if not available(backend,c['providers']) else t('llm_configured'))
                inactive.hide()
                warning=QLabel(t('llm_cost_warning')); warning.setWordWrap(True); warning.hide()
        from PySide6.QtWidgets import QToolButton
        advanced=QWidget(); advanced_form=QFormLayout(advanced); advanced_form.setContentsMargins(0,0,0,0)
        expand=QToolButton(); expand.setText(t('provider_options')); expand.setCheckable(True); expand.toggled.connect(advanced.setVisible); advanced.hide(); kform.addRow(expand); kform.addRow(advanced)
        region=QLineEdit(c['providers']['azure_region']); region.editingFinished.connect(lambda:self.provider_patch(azure_region=region.text().strip()))
        self.azure_region=region
        advanced_form.addRow(t('azure_region'),region)
        advanced_form.addRow(t('llm_preset'),combo([(v[0],k) for k,v in PRESETS.items()],c['providers']['llm_preset'],self.preset))
        url=QLineEdit(c['providers']['llm_url']); model=QLineEdit(c['providers']['llm_model'])
        self.llm_url=url; self.llm_model=model
        url.editingFinished.connect(lambda:self.provider_patch(llm_url=url.text().strip()))
        model.editingFinished.connect(lambda:self.provider_patch(llm_model=model.text().strip()))
        advanced_form.addRow(t('endpoint'),url); advanced_form.addRow(t('model'),model)
        help_label=hint_label(t('key_help')); advanced_form.addRow(help_label)
        cost=hint_label(t('llm_cost_warning')); advanced_form.addRow(cost)
        utility=QWidget(); utility_layout=QVBoxLayout(utility); utility_layout.setContentsMargins(0,0,0,0)
        more=QToolButton(); more.setText(t('glossary')+' / '+t('details')); more.setCheckable(True); more.toggled.connect(utility.setVisible); utility.hide(); form.addRow(more); form.addRow(utility)
        utility_layout.addWidget(check(t('pipeline.adaptive'),c['adaptive_sampling'],lambda value:self.settings.update({'adaptive_sampling':value})))
        if hasattr(self.owner,'show_previews'):
            preview=QPushButton(t('details')); preview.clicked.connect(self.owner.show_previews); utility_layout.addWidget(preview)
        self.glossary_file=self.settings.glossary_path(); original=self.glossary_file.read_text(encoding='utf-8')
        self.glossary_original=original
        words=QGroupBox(t('glossary')); wf=QVBoxLayout(words); self.glossary=QPlainTextEdit(self.edited_glossaries.get(self.glossary_file,original)); self.glossary.setMaximumHeight(140); wf.addWidget(self.glossary)
        self.glossary.textChanged.connect(self.refresh_dirty)
        save=QPushButton(t('save_glossary')); save.clicked.connect(self.save_glossary); wf.addWidget(save)
        clear=QPushButton(t('clear_cache')); clear.clicked.connect(self.runtime.clear_cache_event.set); wf.addWidget(clear); utility_layout.addWidget(words)
        from .mode import dev_enabled
        if dev_enabled():
            updates=QGroupBox(t('updates')); uf=QFormLayout(updates); repo=QLineEdit(c['update_repo']); repo.setPlaceholderText('owner/repository')
            self.repo_editor=repo
            repo.editingFinished.connect(lambda:self.save_repo(repo.text().strip())); uf.addRow('GitHub',repo)
            button=QPushButton(t('check_updates')); button.clicked.connect(self.owner.check_updates); uf.addRow(button); layout.addWidget(updates)
        self.message=QLabel(''); self.message.setWordWrap(True); layout.addWidget(self.message)
        log=QPlainTextEdit('\n'.join(self.owner.tail.snapshot())); log.setReadOnly(True); log.setMaximumHeight(110); utility_layout.addWidget(log)
        dialog_form(form); dialog_form(kform); dialog_form(advanced_form)
        if hasattr(self,'footer'): self.outer.removeWidget(self.footer); self.footer.deleteLater()
        self.footer=QWidget(); buttons=QHBoxLayout(self.footer); buttons.setContentsMargins(0,0,0,0)
        self.save_button=QPushButton(t('settings.save')); self.save_button.clicked.connect(self.save_settings)
        self.close_button=QPushButton(t('close')); self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button); buttons.addWidget(self.save_button); self.outer.addWidget(self.footer)
        self.editors={'google_public_endpoint':public_url,'azure_region':region,'llm_url':url,'llm_model':model}
        if hasattr(self,'repo_editor'): self.editors['update_repo']=self.repo_editor
        for key,editor in self.editors.items():
            if key in self.pending_editors: editor.setText(self.pending_editors[key])
            editor.textChanged.connect(lambda _,w=editor:self.clear_error(w))
        for spin in (self.interval_spin,self.stability_spin): spin.lineEdit().textChanged.connect(lambda _,w=spin:self.clear_error(w))
        self.rebuilding=False; self.refresh_dirty()
        self.adapt_columns()

    def capture_changed(self,value):
        if self.rebuilding:return
        self.owner.change_capture_mode(value)
        self.capture_choice.blockSignals(True);self.capture_choice.setCurrentIndex(self.capture_choice.findData(self.settings.get()['capture_mode']));self.capture_choice.blockSignals(False)

    def adapt_columns(self):
        if hasattr(self,'columns'):self.columns.setDirection(QBoxLayout.Direction.TopToBottom if self.width()<1050 else QBoxLayout.Direction.LeftToRight)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.adapt_columns()
    def language(self,value):
        self.settings.update({'ui_language':value}); self.tr.set_language(value); self.owner.rebuild(); self.rebuild()
    def single_frame(self,value):
        patch={'experimental_single_frame':value}
        if not value and self.settings.get()['stability_frames']==1: patch['stability_frames']=2
        self.settings.update(patch); self.stability_spin.setMinimum(1 if value else 2); self.stability_slider.setMinimum(1 if value else 2)
        if not value and self.stability_spin.value()==1: self.stability_spin.setValue(2)
    def log_level(self,value): self.settings.update({'log_level':value}); logging.getLogger().setLevel(value)
    def autostart(self,value):
        self.settings.update({'start_with_windows':value})
    def provider_patch(self,**patch):
        if self.rebuilding: return
        try: self.settings.update({'providers':patch}); self.owner.refresh_labels()
        except ValueError: self.message.setText(self.tr('invalid_endpoint'))
    def public_endpoint(self,value):
        if self.rebuilding: return
        try: self.settings.update({'google_public_endpoint':value})
        except ValueError: self.message.setText(self.tr('invalid_endpoint'))
    def preset(self,value):
        _,url,model,_=PRESETS[value]; self.llm_url.setText(url); self.llm_model.setText(model)
        self.pending_editors.pop('llm_url',None); self.pending_editors.pop('llm_model',None)
        self.provider_patch(llm_preset=value,llm_url=url,llm_model=model); self.rebuild()
    def save_secret(self,backend,field):
        if not field.text().strip(): return
        try:
            save_key(field.text(),credential_target(backend,self.settings.get()['providers'])); field.clear()
            field.setPlaceholderText(self.tr('key_stored')); self.message.setText(self.tr('key_saved'))
            self.owner.refresh_labels(); self.rebuild(); self.message.setText(self.tr('key_saved'))
        except (OSError,ValueError): self.message.setText(self.tr('save_error'))
    def test_provider(self,backend):
        for b in self.test_buttons: b.setEnabled(False)
        c=self.settings.get(); providers=c['providers']
        def work():
            from .providers import available
            from .translate import DeepLBackend,GoogleBackend
            from .provider_http import OfficialBackend
            from .translation_errors import sanitize
            if not available(backend,providers): self.tested.emit(self.tr('key_required')); return
            cfg={'backend':backend,'source':c['source_language'],'target':c['target_language'],'timeout_sec':8,'providers':providers}
            try:
                service=DeepLBackend(cfg) if backend=='deepl' else GoogleBackend(cfg) if backend=='google' else OfficialBackend(cfg)
                output=service.translate('Hello.'); self.tested.emit(self.tr('test_http_ok') if output else self.tr('translation_error'))
            except Exception as e: self.tested.emit(self.owner.error_text(sanitize(e,backend,backend)))
        threading.Thread(target=work,daemon=True).start()
    def test_done(self,text):
        self.message.setText(text)
        for b in self.test_buttons: b.setEnabled(True)
    def save_glossary(self):
        try:
            text=self.glossary.toPlainText(); Glossary(content=text)
            self.settings.save(files={self.glossary_file:text},include_settings=False)
            self.glossary_original=text; self.edited_glossaries.pop(self.glossary_file,None)
            self.message.setText(self.tr('glossary_saved')); self.refresh_dirty()
        except (ValueError,OSError) as error:
            show_save_error(self,self.tr,save_reason(self.tr,error))
    def save_repo(self,value):
        if self.rebuilding: return
        try: self.settings.update({'update_repo':value})
        except ValueError: self.message.setText('owner/repository')

    def eventFilter(self,obj,event):
        from PySide6.QtCore import QEvent
        if event.type()==QEvent.Type.FocusOut and obj in (getattr(self,'interval_spin',None),getattr(self,'stability_spin',None)) and not obj.hasAcceptableInput():
            obj.update(); return True  # Keep the invalid text for explicit validation.
        return super().eventFilter(obj,event)

    def stage_key(self,target,value):
        if value.strip(): self.pending_keys[target]=value
        else: self.pending_keys.pop(target,None)
        self.refresh_dirty()

    def remember_editors(self):
        c=self.settings.get()
        for key,widget in self.editors.items():
            old=c['providers'].get(key) if key in ('azure_region','llm_url','llm_model') else c[key]
            if widget.text().strip()!=old: self.pending_editors[key]=widget.text()
            else: self.pending_editors.pop(key,None)
        text=self.glossary.toPlainText()
        if text!=self.glossary_original: self.edited_glossaries[self.glossary_file]=text
        else: self.edited_glossaries.pop(self.glossary_file,None)

    def local_dirty(self):
        if self.editors: self.remember_editors()
        if self.pending_keys or self.edited_glossaries: return True
        if not self.editors: return False
        c=self.settings.get()
        for key,widget in self.editors.items():
            old=c['providers'].get(key) if key in ('azure_region','llm_url','llm_model') else c[key]
            if widget.text().strip()!=old: return True
        return self.glossary.toPlainText()!=self.glossary_original or not self.interval_spin.hasAcceptableInput() or not self.stability_spin.hasAcceptableInput()

    def refresh_dirty(self):
        if not self.rebuilding and hasattr(self,'save_button'): mark_dirty(self.save_button,self.settings.dirty or self.local_dirty())

    def clear_error(self,widget): widget.setStyleSheet(''); self.refresh_dirty()

    def validate_fields(self):
        from .settings import validate,merge
        c=self.settings.get()
        fields=[('sample_interval',self.interval_spin),('stability_frames',self.stability_spin)]
        for name,widget in fields:
            if not widget.hasAcceptableInput(): raise SaveFieldError(name)
        interval,ok=self.interval_spin.locale().toDouble(self.interval_spin.cleanText())
        frames,ok_frames=self.stability_spin.locale().toInt(self.stability_spin.cleanText())
        if not ok or not .1<=interval<=1.: raise SaveFieldError('sample_interval')
        if not ok_frames or not 1<=frames<=5 or (frames==1 and not c['experimental_single_frame']): raise SaveFieldError('stability_frames')
        patch={'poll_interval_sec':interval,'stability_frames':frames}
        for key,widget in self.editors.items():
            value=widget.text().strip()
            part={'providers':{key:value}} if key in ('azure_region','llm_url','llm_model') else {key:value}
            try: validate(merge(c,part))
            except (ValueError,TypeError): raise SaveFieldError(key) from None
            if 'providers' in part: patch.setdefault('providers',{}).update(part['providers'])
            else: patch.update(part)
        for target,value in self.pending_keys.items():
            if not value.strip() or len(value)>1000: raise SaveFieldError('translator_keys',self.key_fields.get(target))
        self.remember_editors()
        for text in self.edited_glossaries.values():
            try: Glossary(content=text)
            except ValueError: raise SaveFieldError('glossary') from None
        return patch

    def save_settings(self):
        try:
            patch=self.validate_fields(); self.settings.update(patch)
            transaction=ExternalSave(self.pending_keys,self.settings)
            self.settings.save(files=self.edited_glossaries,before_commit=transaction.apply,on_failure=transaction.rollback)
        except SaveFieldError as error:
            widget=error.widget or {'sample_interval':self.interval_spin,'stability_frames':self.stability_spin,'glossary':self.glossary,'translator_keys':next(iter(self.key_fields.values()))}.get(error.field,self.editors.get(error.field))
            if widget: widget.setStyleSheet('border:1px solid #EF4444;'); widget.setFocus()
            field={'google_public_endpoint':'google_endpoint','llm_url':'endpoint','llm_model':'model','update_repo':'GitHub'}.get(error.field,error.field)
            reason=self.tr('save.invalid',field=self.tr(field)); self.message.setText(reason); show_save_error(self,self.tr,reason); return False
        except (OSError,ValueError) as error:
            show_save_error(self,self.tr,save_reason(self.tr,error)); self.refresh_dirty(); return False
        self.pending_keys.clear(); self.edited_glossaries.clear(); self.pending_editors.clear()
        for target,field in self.key_fields.items():
            field.clear(); field.setPlaceholderText(self.tr('key_stored') if read_key(target) else self.tr('key_required'))
        self.glossary_original=self.glossary.toPlainText(); self.owner.refresh_labels(); self.refresh_dirty()
        show_saved(self,self.tr,'settings'); return True

    def resolve_unsaved(self):
        if not (self.settings.dirty or self.local_dirty()): return True
        choice=ask_unsaved(self,self.tr)
        if choice=='cancel': return False
        if choice=='save': return self.save_settings()
        self.pending_keys.clear(); self.edited_glossaries.clear(); c=self.settings.discard()
        for field in self.key_fields.values(): field.clear()
        self.tr.set_language(c['ui_language']); logging.getLogger().setLevel(c['log_level'])
        if hasattr(self.owner,'source_snapshot'): self.owner.source_snapshot.cancel(); self.owner.editor_action=None
        if hasattr(self.owner,'rebuild'): self.owner.rebuild()
        return True

    def reject(self):
        if self.resolve_unsaved(): super().reject()

    def accept(self):
        if self.resolve_unsaved(): super().accept()

    def done(self,result):
        self.dirty_timer.stop()
        super().done(result)
