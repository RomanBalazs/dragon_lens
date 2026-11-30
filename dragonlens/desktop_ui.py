"""Shared native controls with user and streamer views."""
from .clock import now as timestamp
import ctypes
import json
import math
import threading
from PySide6.QtCore import Qt,QTimer,Signal,Slot,QAbstractNativeEventFilter
from PySide6.QtGui import QIcon,QAction
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
 QComboBox,QListWidget,QListWidgetItem,QDialog,QSizePolicy,QFrame,QSystemTrayIcon,QMenu,QMessageBox,QToolButton,QTabBar)
from .paths import ASSETS
from .version import VERSION
from .i18n import I18n
from .theme import STYLES
from .languages import LANGUAGES,installed_ocr_languages,available_for,source_languages
from .providers import PROVIDERS,label,available,default_provider
from .overlay import OverlayWindow
from .capture_guard import CaptureGuard
from .region_editor import RegionEditor,beside_rect
from .dialogs import StyleDialog,SettingsDialog,HelpDialog,combo
from .mode import dev_enabled
from .region_analysis import cover_geometry,effective_style,subtitle_model
from .windows import client_rect
from .dialogs import check
from . import dialogs as save_ui
from .ui_controls import SourceCombo
from .source_state import Snapshot,probe,evaluate
from .translation_errors import ErrorLimiter,TranslationError
from .support import SupportDialog,OneLineLabel,issues_url,open_issues
from .streamer import SubtitleQueue,rebase_event
from .streamer_output import OutputWindow,union_rect
from .ui_controls import number_slider


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self,callback):
        super().__init__(); self.callback=callback
        self.registered=bool(ctypes.windll.user32.RegisterHotKey(None,0xD989,0x4000|2|1,ord('E')))
    def nativeEventFilter(self,event_type,message):
        from ctypes import wintypes
        msg=wintypes.MSG.from_address(int(message))
        if msg.message==0x312 and msg.wParam==0xD989: self.callback(); return True,0
        return False,0
    def close(self):
        if self.registered: ctypes.windll.user32.UnregisterHotKey(None,0xD989)


class MainWindow(QMainWindow):
    update_result=Signal(object)
    def __init__(self,settings,runtime,tail):
        super().__init__(); self.settings=settings; self.runtime=runtime; self.tail=tail
        self.settings.begin_editing()
        preferred=default_provider(settings.get())
        if preferred!=settings.get()['translate_backend']: settings.update({'translate_backend':preferred})
        self.tr=I18n(settings.get()['ui_language']); self.overlays={}; self.details_open=False
        self.source_snapshot=Snapshot(self); self.source_snapshot.finished.connect(self.snapshot_ready)
        self.preview_error=''; self.preview_stamp=0.; self.editor_action=None; self.gate_limiter=ErrorLimiter(); self.deleted_region=None
        self.output=OutputWindow(); self.stream_queue=SubtitleQueue(); self.stream_epoch=None
        self.routing_generation=0;self.route_signature=None;self.stream_delay_warning=False;self.stream_output_error='' 
        self.obs_geometry=None;self.stream_geometry_warning=False
        self.capture_overlays={'stream-output':self.output}
        self.guard=CaptureGuard(self.capture_overlays,self); runtime.guard=self.guard; self.guard.unsafe.connect(self.guard_failed)
        self.setWindowIcon(QIcon(str(ASSETS/'dragonlens.ico'))); self.setStyleSheet(STYLES)
        self.resize(480,860); self.cards={}; self.monitor_signature=None
        self.tray=QSystemTrayIcon(self.windowIcon(),self); self.tray.activated.connect(self.tray_activate)
        self.tray.show(); self.rebuild()
        self.timer=QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.output_timer=QTimer(self); self.output_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.output_timer.timeout.connect(self.flush_output); self.output_timer.start(5)
        self.editor_open=False; self.mode_notice=''; self.window_choices={}
        from PySide6.QtWidgets import QApplication
        self.hotkey=Hotkey(self.edit_region); QApplication.instance().installNativeEventFilter(self.hotkey)
        from PySide6.QtGui import QShortcut,QKeySequence
        self.undo_shortcut=QShortcut(QKeySequence.StandardKey.Undo,self); self.undo_shortcut.activated.connect(self.undo_delete)
        self.update_result.connect(self.update_finished); self.release=None; self.update_busy=False
        self.update_status=''; self.update_feedback=''
        if dev_enabled(): QTimer.singleShot(1500,self.check_updates)
        if not settings.get()['google_notice_seen']: QTimer.singleShot(500,self.google_notice)
    def rebuild(self):
        from .workspace_ui import Workspace
        page=getattr(getattr(self,'workspace',None),'page_index',0)
        old=self.takeCentralWidget(); self.workspace=None
        self._build_controls()
        temporary=self.takeCentralWidget()
        self.workspace=Workspace(self,page); self.setCentralWidget(self.workspace)
        for retired in (temporary,old):
            if retired:
                retired.setParent(self);retired.hide();retired.deleteLater()
        self.setMinimumSize(480,300); self.resize(1100,650); self.fit_compact()

    def _build_controls(self):
        c=self.settings.get(); t=self.tr
        self.setWindowTitle('DragonLens '+VERSION); self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if t.code=='ar' else Qt.LayoutDirection.LeftToRight)
        content=QWidget(); content.setObjectName('CompactMain'); layout=QVBoxLayout(content)
        margin=6 if c['ui']['mode']=='streamer' else 8
        layout.setContentsMargins(14,margin,14,margin); layout.setSpacing(3 if c['ui']['mode']=='streamer' else 8); self.setCentralWidget(content)
        content.setStyleSheet('QWidget#CompactMain QPushButton {padding:0px 8px; min-height:30px; max-height:30px;} QWidget#CompactMain QComboBox {padding:0px 24px 0px 7px; min-height:30px; max-height:30px;} QWidget#CompactMain QCheckBox {padding:0px;} QWidget#CompactMain QPushButton#Primary {min-height:42px; max-height:42px;}')
        header=QHBoxLayout(); heading=QVBoxLayout(); heading.setSpacing(0); brand=QLabel('DRAGONLENS'); brand.setObjectName('BrandTitle'); brand.setStyleSheet('font-size:18px'); heading.addWidget(brand); header.addLayout(heading,1)
        gear=QPushButton('⚙'); gear.setToolTip(t('settings')); gear.setAccessibleName(t('settings')); gear.clicked.connect(self.open_settings); header.addWidget(gear); layout.addLayout(header)
        caption=QLabel('by Dragon989 Labs · BUILD · LEARN · AUTOMATE'); caption.setObjectName('Kicker'); caption.setStyleSheet('font-size:8px'); heading.addWidget(caption)
        self.update_banner=QPushButton(''); self.update_banner.hide(); self.update_banner.clicked.connect(self.install_update); layout.addWidget(self.update_banner)
        self.mode_tabs=QTabBar(); self.mode_tabs.setExpanding(True)
        self.mode_tabs.addTab(t('stream.user')); self.mode_tabs.addTab(t('stream.streamer'))
        self.mode_tabs.setCurrentIndex(1 if c['ui']['mode']=='streamer' else 0)
        self.mode_tabs.currentChanged.connect(self.change_ui_mode); layout.addWidget(self.mode_tabs)
        self.platform=combo([('Xbox','xbox'),('PlayStation Remote Play','playstation'),(t('platform_other'),'other')],c['platform_profile'],lambda v:self.settings.update({'platform_profile':v})); layout.addWidget(self.platform)
        self.capture_mode=combo([(t('capture_window'),'window'),(t('capture_monitor'),'monitor')],c['capture_mode'],self.change_capture_mode)
        layout.addWidget(self.capture_mode)
        self.capture_source_label=QLabel(t('target_window') if c['capture_mode']=='window' else t('monitor')); self.capture_source_label.hide()
        row=QHBoxLayout(); self.monitor=SourceCombo(); self.monitor.currentIndexChanged.connect(self.select_monitor); row.addWidget(self.monitor,1)
        refresh=QPushButton(t('refresh')); self.region_refresh=refresh; refresh.clicked.connect(self.refresh_sources); row.addWidget(refresh); layout.addLayout(row)
        self.regions=QListWidget(); self.regions.setAccessibleName(t('regions')); self.regions.setToolTip(t('preview_hint')); self.regions.setFixedHeight(110); self.regions.setStyleSheet('QListWidget::item {height:20px;padding:0px;}'); self.regions.itemDoubleClicked.connect(lambda _:self.show_previews()); self.regions.itemChanged.connect(self.toggle_region); self.regions.currentRowChanged.connect(self.region_buttons); layout.addWidget(self.regions)
        row=QHBoxLayout(); self.add=QPushButton(t('add')); self.add.clicked.connect(self.add_region); self.edit=QPushButton(t('edit_region')); self.edit.setToolTip('Ctrl+Alt+E'); self.edit.clicked.connect(self.edit_region); self.remove=QPushButton(t('delete')); self.remove.clicked.connect(self.delete_region)
        for b in (self.add,self.edit,self.remove): row.addWidget(b)
        layout.addLayout(row)
        row=QHBoxLayout(); self.source=QComboBox(); installed=installed_ocr_languages()
        for code,name in source_languages(installed):
            self.source.addItem(name,code); item=self.source.model().item(self.source.count()-1)
            if not available_for(code,installed): item.setEnabled(False); item.setToolTip(t('source_help'))
        self.source.setCurrentIndex(self.source.findData(c['source_language'])); self.source.currentIndexChanged.connect(lambda _:self.settings.update({'source_language':self.source.currentData()}))
        self.source.setToolTip(t('source_help')); row.addWidget(self.source,1); row.addWidget(QLabel('→'))
        self.target=combo([(v[0],k) for k,v in LANGUAGES.items()],c['target_language'],lambda v:self.settings.update({'target_language':v})); row.addWidget(self.target,1); layout.addLayout(row)
        self.provider=QComboBox(); self.provider.currentIndexChanged.connect(self.select_provider); layout.addWidget(self.provider)
        self.provider_help=QLabel(''); self.provider_help.hide()
        self.deepl_hint=OneLineLabel(''); self.deepl_hint.setFixedHeight(20); layout.addWidget(self.deepl_hint)
        style=QPushButton(t('style')); self.style_button=style; style.clicked.connect(self.open_style); layout.addWidget(style)
        self.game_style=check(t('game_style_enabled'),c['game_style_enabled'],lambda v:self.settings.update({'game_style_enabled':v}));layout.addWidget(self.game_style)
        self.stream_controls=QWidget(); stream_layout=QVBoxLayout(self.stream_controls); stream_layout.setContentsMargins(0,0,0,0); stream_layout.setSpacing(3)
        latency_header=QHBoxLayout(); latency_header.addWidget(QLabel(t('stream.latency')))
        self.latency_recommendation=OneLineLabel(t('stream.measuring')); self.latency_recommendation.setFixedHeight(20); latency_header.addWidget(self.latency_recommendation,1)
        stream_layout.addLayout(latency_header)
        row,self.latency_slider,self.latency_spin=number_slider(c['streamer']['target_latency_ms'],0,5000,1,self.change_latency)
        self.latency_spin.setSuffix(' ms'); stream_layout.addWidget(row)
        self.latency_slider.setToolTip(t('stream.latency')); self.latency_spin.setToolTip(t('stream.latency'))
        row=QHBoxLayout(); self.output_button=QPushButton(t('stream.open_output')); self.output_button.clicked.connect(self.open_output)
        from .obs_ready import BUTTON_TEXT,open_ready,open_capture_check
        self.obs_ready_button=QPushButton(t('help.obs.ready.title')); self.obs_ready_button.clicked.connect(lambda:open_ready(self))
        self.obs_button=self.obs_ready_button
        self.stream_details=QPushButton(t('details')); self.stream_details.clicked.connect(self.show_previews)
        self.capture_check_button=QPushButton(t('help.obs.ready.check_title')); self.capture_check_button.clicked.connect(lambda:open_capture_check(self))
        self.obs_help_button=QPushButton(t('help.obs.button')); self.obs_help_button.clicked.connect(self.open_obs_help)
        row.addWidget(self.output_button); row.addWidget(self.obs_button); row.addWidget(self.capture_check_button); row.addWidget(self.stream_details); row.addWidget(self.obs_help_button); stream_layout.addLayout(row)
        layout.addWidget(self.stream_controls); self.stream_controls.setVisible(c['ui']['mode']=='streamer')
        self.save_button=QPushButton(t('main.save')); self.save_button.clicked.connect(self.save_main); layout.addWidget(self.save_button)
        self.start=QPushButton(t('start')); self.start.setObjectName('Primary'); self.start.setFixedHeight(44); self.start.clicked.connect(self.toggle); layout.addWidget(self.start)
        row=QHBoxLayout(); row.setSpacing(8)
        self.support_button=QPushButton(t('support.title')); self.support_button.clicked.connect(lambda:SupportDialog(self.tr,self).exec())
        self.issues_button=QPushButton(t('issues.title')); self.issues_button.setEnabled(issues_url() is not None)
        self.issues_button.setToolTip(t('issues.unavailable') if issues_url() is None else issues_url().toString())
        self.issues_button.clicked.connect(open_issues); row.addWidget(self.support_button,1); row.addWidget(self.issues_button,1); layout.addLayout(row)
        layout.addStretch(1)
        self.status=OneLineLabel(t('ready')); self.status.setFixedHeight(26); layout.addWidget(self.status)
        self.warning=QLabel(''); self.warning.hide()
        if hasattr(self,'preview_dialog'): self.preview_dialog.close(); self.preview_dialog.deleteLater()
        self.preview_dialog=QDialog(self); self.preview_dialog.setWindowTitle(t('details')); self.preview_dialog.resize(580,620)
        preview_layout=QVBoxLayout(self.preview_dialog); self.source_diagnostic=QLabel(''); self.source_diagnostic.setWordWrap(True); preview_layout.addWidget(self.source_diagnostic); self.previews=QVBoxLayout(); preview_layout.addLayout(self.previews)
        close=QPushButton(t('close')); close.clicked.connect(self.preview_dialog.reject); preview_layout.addWidget(close); self.cards={}
        for widget in content.findChildren(QPushButton):
            if widget is not self.start: widget.setFixedHeight(32)
        for widget in content.findChildren(QComboBox):
            widget.setFixedHeight(32); widget.setMinimumWidth(0); widget.setMinimumContentsLength(5)
            widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            widget.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.platform.setAccessibleName(t('platform')); self.platform.setToolTip(t('platform'))
        QTimer.singleShot(0,self.fit_compact)
        screen=self.screen(); available=screen.availableGeometry() if screen else None
        self.resize(480,min(860,available.height()-40) if available else 860)
        self.refresh_labels(); self.monitor_signature=None
        menu=QMenu(); show=menu.addAction(t('show_hide')); show.triggered.connect(self.show_normal)
        start=menu.addAction(t('start')); start.triggered.connect(self.toggle)
        quit_action=menu.addAction(t('quit')); quit_action.triggered.connect(self.quit)
        self.tray_menu=menu; self.tray.setContextMenu(menu); self.tray.setToolTip('DragonLens '+VERSION)
    def fit_compact(self):
        if getattr(self,'workspace',None):
            self.workspace.fit_window();return
        layout=self.centralWidget().layout(); available=self.screen().availableGeometry()
        self.regions.setFixedHeight(110); layout.activate()
        minimum=layout.minimumSize(); budget=max(300,available.height()-max(30,self.frameGeometry().height()-self.height()))
        if minimum.height()>budget:
            self.regions.setFixedHeight(max(24,110-(minimum.height()-budget))); layout.activate(); minimum=layout.minimumSize()
        self.setMinimumSize(max(400,minimum.width()),minimum.height())
        self.resize(min(self.width(),available.width()),min(self.height(),budget))
        self.move(max(available.left(),min(self.x(),available.right()-self.frameGeometry().width()+1)),
                  max(available.top(),min(self.y(),available.bottom()-self.frameGeometry().height()+1)))
    def clear_presentations(self):
        for overlay in self.overlays.values():overlay.set_presentation_allowed(False,self.routing_generation)
        self.runtime.visible_cover_ids=set();self.runtime.capture_extras={}
        self.stream_queue.reset();self.stream_epoch=None;self.output.clear()

    def sync_route(self,c):
        signature=(c['ui']['mode'],c['streamer']['target_latency_ms'])
        if self.route_signature==signature:return False
        previous=self.route_signature;self.route_signature=signature;self.routing_generation+=1
        self.clear_presentations();self.output.hide();self.stream_output_error=''
        switch=getattr(self.runtime,'switch_route',None)
        if switch:switch(*signature)
        if previous and previous[1]!=signature[1] and signature[0]=='streamer':self.stream_delay_warning=True
        return True

    def change_ui_mode(self,index):
        mode='streamer' if index==1 else 'user'
        # Veto native guard restore before any new capture can start.
        if mode=='streamer':
            for overlay in self.overlays.values():overlay.set_presentation_allowed(False,self.routing_generation+1)
        self.settings.update({'ui':{'mode':mode}});self.sync_route(self.settings.get())
        if getattr(self,'workspace',None):self.workspace.set_mode(mode)
        else:self.stream_controls.setVisible(mode=='streamer')
        QTimer.singleShot(0,self.fit_compact)

    def change_latency(self,value):
        self.settings.update({'streamer':{'target_latency_ms':value}});self.sync_route(self.settings.get())

    def obs_delay_confirmed(self,value):
        if value==self.settings.get()['streamer']['target_latency_ms']:self.stream_delay_warning=False

    def geometry_signature(self,source_size,config):
        record=config['window_sources'].get(config['selected_window'],{})
        regions=tuple(sorted((r['id'],r['active'],r['x'],r['y'],r['w'],r['h']) for r in record.get('regions',[])))
        return (tuple(source_size),config['selected_window'],config['capture_mode'],regions,config['streamer']['output_size'],int(self.output.winId()))

    def geometry_publish_allowed(self,source_bounds,config):
        if self.obs_geometry is None:return True
        if self.stream_geometry_warning:return False
        known=bool(source_bounds and len(source_bounds)==4 and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0 for v in source_bounds[2:]))
        # Missing initial metadata is not evidence of a different transform.
        # Still compare the source/ROI/raster/HWND portions that ARE known.
        size=source_bounds[2:] if known else self.obs_geometry[0]
        if self.geometry_signature(size,config)!=self.obs_geometry:
            self.stream_geometry_warning=True;return False
        return known

    def obs_geometry_confirmed(self,result):
        if not result or 'source_size' not in result:return
        self.obs_geometry=self.geometry_signature(result['source_size'],self.settings.get())
        self.stream_geometry_warning=False

    def open_output(self):
        if self.settings.get()['ui']['mode']!='streamer':return
        try:
            from shiboken6 import isValid
            if getattr(self,'output',None) is None or not isValid(self.output):
                self.output=OutputWindow(); self.capture_overlays['stream-output']=self.output
            state=self.runtime.snapshot(); config=self.settings.get(); source_rect=state.get('window_rect')
            if config['capture_mode']=='window' and not source_rect:
                record=config['window_sources'].get(config['selected_window'],{})
                if record.get('hwnd'): source_rect=client_rect(record['hwnd'])
            elif config['capture_mode']=='monitor':
                source_rect=next((m.rect for m in state['monitors'] if m.id==config['selected_monitor']),None)
            self.output.open_on_source(source_rect,config)
            self.update_streamer(state,config)
            message=self.tr('help.obs.output_opened')
        except Exception as error:
            message=self.tr('help.obs.output_error')%{'reason':str(error) or type(error).__name__}
        self.update_feedback=message; self.status.setText('● '+message)
    def flush_output(self):
        c=self.settings.get();self.sync_route(c)
        if c['ui']['mode']!='streamer':return
        state=self.runtime.snapshot()
        if not state['running'] or (state.get('epoch',0),self.routing_generation)!=self.stream_epoch or not any(s.get('online') for s in state['regions'].values()):
            self.stream_queue.reset();self.output.clear();return
        bounds=state.get('window_rect') if c['capture_mode']=='window' else union_rect([m.rect for m in state['monitors'] if any(s.get('online') and s['monitor']==m.id for s in state['regions'].values())])
        if not self.geometry_publish_allowed(bounds,c):
            self.stream_queue.reset();self.output.clear();return
        self.stream_queue.retain(k for k,s in state['regions'].items() if s.get('online') and not s.get('overlay_blocked'))
        if self.stream_queue.drain(c['streamer']['target_latency_ms']) or set(self.output.items)!=set(self.stream_queue.visible):
            self.output.items=dict(self.stream_queue.visible);self.output.prepare(self.output.items.values());self.output.update()
    def open_obs_help(self):
        HelpDialog(self.tr,self).exec()
    @Slot(str)
    def obs_setup_result(self,message):
        self.update_feedback=message; self.status.setText('● '+message)
    def update_streamer(self,state,c):
        if c['ui']['mode']!='streamer':
            self.runtime.capture_extras={}; return
        epoch=(state.get('epoch',0),self.routing_generation)
        if epoch!=self.stream_epoch:
            self.stream_queue.reset();self.output.clear(); self.stream_epoch=epoch
        online={key:s for key,s in state['regions'].items() if state['running'] and s['online'] and s['rect'] and not s.get('overlay_blocked') and (c['capture_mode']!='monitor' or s['monitor']==c['selected_monitor'])}
        self.stream_queue.retain(online)
        if not online:
            self.output.clear();self.runtime.capture_extras={}
            self.refresh_latency_hint(c['streamer']['target_latency_ms']);return
        latency=c['streamer']['target_latency_ms']
        source_bounds=state.get('window_rect') if c['capture_mode']=='window' else union_rect([m.rect for m in state['monitors'] if any(s['monitor']==m.id for s in online.values())])
        if not self.geometry_publish_allowed(source_bounds,c):
            self.stream_queue.reset();self.output.clear()
            self.refresh_latency_hint(latency);return # Existing OBS scenes are never overwritten.
        for key,s in online.items():
            if s.get('events'):
                for event in s['events']:
                    if event.get('routing_generation',getattr(self.runtime,'routing_generation',0))!=getattr(self.runtime,'routing_generation',0):continue
                    payload=dict(rebase_event(event,source_bounds),options=effective_style(c,event.get('inferred_style')),
                        language=c['target_language'],token=(epoch,event['event_id'],event['translation']))
                    self.stream_queue.submit_event(key,payload,latency)
                continue
            token=(epoch,s['generation'],s['translation'])
            self.stream_queue.submit_event(key,dict(event_id=s['generation'],capture_ts=s.get('capture_ts'),translation=s['translation'],rect=s['rect'],
                source_text=s.get('accepted_text',''),lines=s.get('lines',()),options=effective_style(c,s.get('inferred_style')),inferred_style=s.get('inferred_style'),language=c['target_language'],token=token,
                processing_ms=s.get('latency_ms')),latency)
        self.stream_queue.drain(latency)
        # Current source origin follows window movement; historical relative ROI,
        # accepted layout and style remain attached to their source interval.
        for key,item in self.stream_queue.visible.items():
            item.update(options=effective_style(c,item.get('inferred_style')),language=c['target_language'])
        source_bounds=state.get('window_rect') if c['capture_mode']=='window' else union_rect([m.rect for m in state['monitors'] if any(s['monitor']==m.id for s in online.values())])
        self.output.present(self.stream_queue.visible,[s['rect'] for s in online.values()],source_bounds,c['streamer']['output_size'])
        self.output.prepare(self.stream_queue.ready_to_prepare(latency))
        if not self.output.isVisible() and not self.stream_output_error:
            try:self.output.open_on_source(source_bounds,c)
            except Exception as error:self.stream_output_error=str(error) or type(error).__name__;self.output.hide()
        self.refresh_latency_hint(latency)
        self.runtime.capture_extras={} # Offscreen output is never hidden per OCR tick.
    def refresh_latency_hint(self,latency):
        recommendation=self.stream_queue.recommendation_ms
        slow=self.stream_queue.processing_p95_ms is not None and self.stream_queue.processing_p95_ms>latency
        hint=self.tr('stream.recommended',ms=recommendation) if recommendation is not None else self.tr('stream.measuring')
        if slow: hint+=' · '+self.tr('stream.processing_slow')
        self.latency_recommendation.setText(hint); self.latency_recommendation.setToolTip(hint)
        self.latency_recommendation.setStyleSheet('color:#EF4444;' if slow else '')
    def refresh_labels(self):
        c=self.settings.get(); self.provider.blockSignals(True); self.provider.clear()
        from .translation_router import TranslationRouter
        self.auto_default=(TranslationRouter.candidates(c) or ['google'])[0]
        hint=not c['allow_paid_auto'] and available('deepl',c['providers'])
        previous=self.deepl_hint.isHidden(); self.deepl_hint.setText(self.tr('deepl_saved_hint'))
        self.deepl_hint.setVisible(hint)
        if previous==hint: QTimer.singleShot(0,self.fit_compact)
        self.provider.addItem(self.tr('auto_translator'),'auto')
        for k in PROVIDERS:
            self.provider.addItem(label(k,c['providers'],self.tr),k)
            if k=='llm' and not available(k,c['providers']):
                item=self.provider.model().item(self.provider.count()-1)
                item.setText(item.text()+' · '+self.tr('llm_inactive'))
                item.setEnabled(False); item.setToolTip(self.tr('key_required'))
        for i in range(self.provider.count()): self.provider.setItemData(i,self.provider.itemText(i),Qt.ItemDataRole.ToolTipRole)
        self.provider.setCurrentIndex(self.provider.findData(c['translate_backend'])); self.provider.blockSignals(False)
    def select_provider(self,_):
        if self.provider.currentData(): self.settings.update({'translate_backend':self.provider.currentData(),'translate_provider_explicit':True})
    def refresh_sources(self):
        self.preview_error=''; self.preview_stamp=0.; self.source_snapshot.cancel(); self.mode_notice=''
        self.runtime.refresh_event.set(); self.monitor_signature=None
    def select_monitor(self,_):
        value=self.monitor.currentData()
        if value:
            if self.settings.get()['capture_mode']=='window':
                window=self.window_choices.get(value)
                if window:
                    self.settings.select_window(window); self.preview_error=''; self.preview_stamp=0.; self.source_snapshot.cancel(); self.mode_notice=''
            else: self.settings.update({'selected_monitor':value})
            self.fill_regions()
        elif self.settings.get()['capture_mode']=='window':
            self.settings.update({'selected_window':''}); self.preview_error=''; self.source_snapshot.cancel(); self.fill_regions()

    def change_capture_mode(self,value):
        c=self.settings.get()
        if self.runtime.snapshot()['running'] or self.editor_open:
            self.capture_mode.blockSignals(True); self.capture_mode.setCurrentIndex(self.capture_mode.findData(c['capture_mode'])); self.capture_mode.blockSignals(False); return
        patch={'capture_mode':value}
        if value=='window': patch['overlay']={'mode':'cover','background_opacity':1.}
        self.settings.update(patch); self.monitor_signature=None
        self.mode_notice=self.tr('mode_changed',mode=self.tr('capture_'+value))

    def selected_regions(self,c):
        store,sid=self.settings.region_store(c)
        return sid,c[store].get(sid,{}).get('regions',[])
    def fill_regions(self):
        c=self.settings.get(); mid,regions=self.selected_regions(c); self.regions.blockSignals(True); current=self.regions.currentRow(); self.regions.clear()
        online={c['selected_window']} if c['capture_mode']=='window' and not probe(c['window_sources'].get(c['selected_window'])) else set() if c['capture_mode']=='window' else {m.id for m in self.runtime.snapshot()['monitors']}
        for r in regions:
            item=QListWidgetItem(r['id']); item.setData(Qt.ItemDataRole.UserRole,r['id']); item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable); item.setCheckState(Qt.CheckState.Checked if r['active'] else Qt.CheckState.Unchecked)
            if mid not in online: item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.regions.addItem(item)
        self.regions.setCurrentRow(min(max(current,0),self.regions.count()-1)); self.regions.blockSignals(False); self.region_buttons()
        if getattr(self,'workspace',None):self.workspace.decorate_regions(regions)
    def source_record(self):
        c=self.settings.get(); return c['window_sources'].get(c['selected_window'])
    def source_gate(self):
        record=self.source_record(); condition=probe(record)
        import time
        previous=getattr(self,'last_source_condition',None)
        if not condition and previous in ('window_minimized','window_hidden'): self.preview_error=''
        self.last_source_condition=condition
        capture=getattr(self.runtime,'window_capture',None)
        if record and capture and capture.hwnd==record.get('hwnd'):
            _,_,stamp=capture.latest()
            if stamp and timestamp()-stamp<=3: self.preview_stamp=stamp; self.preview_error=''
        age=timestamp()-self.preview_stamp if self.preview_stamp else None
        return evaluate(record,condition,self.regions.count(),self.regions.currentItem() is not None,self.preview_error,age)
    def gate_text(self,reason):
        return self.tr('source_'+reason,code=self.preview_error or 'TIMEOUT')
    def region_buttons(self,*_):
        c=self.settings.get()
        if c['capture_mode']=='window':
            gate=self.source_gate(); loading=self.source_snapshot.loading
            for button,key in ((self.add,'add'),(self.edit,'edit')):
                reason=gate[key][0] if gate[key] else ''
                button.setEnabled(not loading and not reason)
                button.setToolTip(self.tr('snapshot_loading') if loading else self.gate_text(reason) if reason else '')
            reason=(gate['add'] or gate['diagnostic'] or [''])[0]
            self.source_diagnostic.setText(self.tr('snapshot_loading') if loading else self.tr('source_preview_pending') if reason=='no_frame_yet' and not self.preview_error else self.gate_text(reason) if reason else self.tr('source_frame_ok',age=round((timestamp()-self.preview_stamp)*1000)))
            if gate['add']:
                record=self.source_record() or {}
                self.gate_limiter.report(TranslationError('region-gate',record.get('process','none'),reason))
        else:
            mid,_=self.selected_regions(c); present=mid in {m.id for m in self.runtime.snapshot()['monitors']}
            self.add.setEnabled(present and self.regions.count()<3); self.add.setToolTip(self.tr('region_limit') if self.regions.count()>=3 else self.tr('monitor_missing') if not present else '')
            self.edit.setEnabled(present and self.regions.currentItem() is not None); self.edit.setToolTip(self.tr('monitor_missing') if not present else self.tr('select_region') if not self.regions.currentItem() else '')
        self.remove.setEnabled(self.regions.currentItem() is not None)
        self.remove.setToolTip(self.tr('select_region') if not self.remove.isEnabled() else '')
    def toggle_region(self,item): self.settings.change_source_region(item.data(Qt.ItemDataRole.UserRole),{'active':item.checkState()==Qt.CheckState.Checked})
    def add_region(self):
        if self.settings.get()['capture_mode']=='window': self.request_editor('add'); return
        self.open_editor(True)
    def delete_region(self):
        item=self.regions.currentItem()
        if item:
            c=self.settings.get(); store,sid=self.settings.region_store(c); rid=item.data(Qt.ItemDataRole.UserRole)
            region=next(dict(r) for r in c[store][sid]['regions'] if r['id']==rid)
            self.settings.change_source_region(rid,delete=True); self.deleted_region=(store,sid,region); self.fill_regions()
            self.mode_notice=self.tr('region_deleted_undo')
    def undo_delete(self):
        if not self.deleted_region: return
        store,sid,region=self.deleted_region; c=self.settings.get(); target=c[store].get(sid)
        if target and len(target['regions'])<3 and region['id'] not in {r['id'] for r in target['regions']}:
            target['regions'].append(region); target['regions'].sort(key=lambda r:r['id'])
            self.settings.update({store:c[store]}); self.deleted_region=None; self.fill_regions(); self.mode_notice=''
    def edit_region(self):
        if self.settings.get()['capture_mode']=='window': self.request_editor('edit'); return
        self.open_editor(False)
    def request_editor(self,action):
        if self.source_snapshot.loading: return
        reason=self.source_gate()[action]
        if reason: self.mode_notice=self.gate_text(reason[0]); return
        if getattr(self,'workspace',None):self.workspace.editor_attempt(action)
        self.editor_action=action; self.mode_notice=self.tr('snapshot_loading')
        capture=getattr(self.runtime,'window_capture',None)
        if capture and capture.hwnd==self.source_record().get('hwnd'):
            image,_,stamp=capture.latest()
            if image is not None and timestamp()-stamp<=3:
                self.snapshot_ready((self.source_record(),image,stamp,'')); return
        self.source_snapshot.request(self.source_record()); self.region_buttons()
    def snapshot_ready(self,result):
        record,image,stamp,code=result
        selected=self.source_record()
        if not selected or (record.get('hwnd'),record.get('pid'))!=(selected.get('hwnd'),selected.get('pid')): return
        self.preview_error=code; self.preview_stamp=stamp
        if code or image is None:
            self.preview_error=code or 'TIMEOUT'; self.mode_notice=self.gate_text('capture_error')
            self.gate_limiter.report(TranslationError('WGC-preview',record['process'],self.preview_error))
            self.region_buttons(); return
        self.mode_notice=''; self.open_editor(self.editor_action=='add',image)
    def open_editor(self,adding,image=None):
        from types import SimpleNamespace
        c=self.settings.get(); mid,regions=self.selected_regions(c)
        if c['capture_mode']=='window':
            record=self.source_record(); rect=client_rect(record['hwnd']) if record else None
            monitor=SimpleNamespace(rect=rect) if rect else None; hwnd=record['hwnd'] if rect else None
        else:
            monitor=next((m for m in self.runtime.snapshot()['monitors'] if m.id==mid),None); hwnd=None
        if not monitor: return
        if adding:
            if len(regions)>=3: return
            identifier=next(str(i) for i in range(1,4) if str(i) not in {r['id'] for r in regions})
            r=dict(id=identifier,active=True,**c['profiles'][c['platform_profile']]['region'])
        else:
            item=self.regions.currentItem()
            if not item: return
            r=next(r for r in regions if r['id']==item.data(Qt.ItemDataRole.UserRole))
        running=self.runtime.snapshot()['running']; self.runtime.stop()
        for o in self.overlays.values(): o.hide()
        self.editor_open=True; dialog=RegionEditor(monitor,r,self.tr,self,image=image,hwnd=hwnd,draw_new=adding)
        try:
            if dialog.exec():
                if adding: self.settings.add_source_region()
                self.settings.change_source_region(r['id'],dialog.region)
        finally: self.editor_open=False
        self.fill_regions()
        if running: self.runtime.start()
    def show_previews(self): self.preview_dialog.exec()
    def open_style(self): StyleDialog(self.settings,self.tr,self).exec()
    def open_settings(self): SettingsDialog(self.settings,self.tr,self.runtime,self).exec(); self.refresh_labels()
    def google_notice(self):
        QMessageBox.information(self,'Google [!]',self.tr('google_warning')); self.settings.update({'google_notice_seen':True})
    def guard_failed(self,reason):
        # 2.2: mode changes belong to the user. Fail closed on feedback, never auto-switch.
        self.runtime.update(warning=reason)
    def toggle(self):
        self.mode_notice=''
        if self.runtime.snapshot()['running']: self.runtime.stop();self.clear_presentations()
        else:
            c=self.settings.get()
            preferred=default_provider(c)
            if preferred!=c['translate_backend']:
                self.settings.update({'translate_backend':preferred}); self.refresh_labels(); c=self.settings.get()
            if not available(c['translate_backend'],c['providers']): self.status.setText(self.tr('key_required')); return
            if c['capture_mode']=='window' and probe(self.source_record()): self.mode_notice=self.gate_text(probe(self.source_record())); return
            self.runtime.start()
    def error_text(self,error):
        t=self.tr; reason=t('reason_'+error.reason)
        code=f'HTTP {error.status}: ' if error.status else ''
        return f'{error.provider} / {error.endpoint}: {code}{reason}'
    def tick(self):
        c=self.settings.get();self.sync_route(c);state=self.runtime.snapshot();t=self.tr
        from .windows import window_rect
        self.runtime.capture_obstacles=[r for r in (window_rect(int(self.winId())),window_rect(int(self.preview_dialog.winId()))) if r]
        save_ui.mark_dirty(self.save_button,self.settings.dirty)
        self.capture_mode.setEnabled(not state['running'] and not self.editor_open)
        self.capture_mode.setToolTip(t('stop_before_mode_change') if state['running'] else t('close_editor_before_mode_change') if self.editor_open else '')
        signature=(c['capture_mode'],[(w.hwnd,w.title,w.process) for w in state['windows']] if c['capture_mode']=='window' else [(m.id,m.name,m.rect) for m in state['monitors']])
        if signature!=self.monitor_signature:
            self.settings.remember_monitors(state['monitors']); c=self.settings.get(); self.monitor_signature=signature
            self.monitor.blockSignals(True); self.monitor.clear()
            if c['capture_mode']=='window':
                self.window_choices={}
                self.capture_source_label.setText(t('workspace.source_window')); self.monitor.addItem(t('choose_window'),None)
                for w in state['windows']:
                    self.window_choices[w.hwnd]=w; self.monitor.addItem(w.process+' · '+w.title,w.hwnd)
                    self.monitor.setItemData(self.monitor.count()-1,w.process+' · '+w.title,Qt.ItemDataRole.ToolTipRole)
                record=c['window_sources'].get(c['selected_window']); selected=record.get('hwnd') if record else None
                if record and selected not in self.window_choices:
                    self.monitor.addItem(record['process']+' · '+t('monitor_missing'),selected)
            else:
                self.capture_source_label.setText(t('workspace.source_monitor')); online={m.id for m in state['monitors']}
                for mid,m in c['monitors'].items():
                    suffix='' if mid in online else ' · '+t('monitor_missing')
                    self.monitor.addItem(f'{m["name"]} · {mid[:8]} · {m["rect"][2]}×{m["rect"][3]}{suffix}',mid)
                    if mid not in online: self.monitor.model().item(self.monitor.count()-1).setForeground(__import__('PySide6.QtGui',fromlist=['QColor']).QColor('#7D8FA8'))
                selected=c['selected_monitor']
            self.monitor.setCurrentIndex(max(0,self.monitor.findData(selected))); self.monitor.blockSignals(False); self.fill_regions()
        self.region_buttons()
        needs=not available(c['translate_backend'],c['providers'])
        self.provider.setToolTip(self.provider.currentText())
        self.provider_help.setText(t('llm_inactive')+' · '+t('key_required') if needs and c['translate_backend']=='llm' else t('key_required') if needs else t('google_warning_short') if c['translate_backend']=='google' else t('auto_paid_on') if c['translate_backend']=='auto' and c['allow_paid_auto'] else t('auto_free_only') if c['translate_backend']=='auto' else '')
        count=(sum(r['active'] for r in self.selected_regions(c)[1]) if not probe(self.source_record()) else 0) if c['capture_mode']=='window' else sum(v['active'] for mid,m in c['monitors'].items() for v in m['regions'] if mid in {m.id for m in state['monitors']})
        self.start.setText(t('stop') if state['running'] else t('start')); self.start.setEnabled(state['running'] or (count>0 and not needs))
        self.start.setToolTip(self.provider_help.text() if needs else self.gate_text(probe(self.source_record())) if c['capture_mode']=='window' and probe(self.source_record()) else t('no_regions') if not count else '')
        text=t('running_regions',count=count) if state['running'] else t('stopped')
        error=state.get('error')
        if error:
            text=t('error_prefix')+' '+self.error_text(error)
            if state['repeats']>1: text+=' · '+t('repeated',count=state['repeats'])
        elif state['status']=='capture_error' or state['status']=='ocr_error': text=t('error_prefix')+' '+state['detail']
        elif state['status']=='window_missing': text=t('window_missing')
        elif not count: text=t('no_regions')
        elif state['provider_notice'].startswith('fallback:'): text=t('fallback_active',provider=state['provider_notice'].split(':',1)[1])
        router_status=self.runtime.router.status()
        if state['running'] and self.runtime.router.active=='google':
            if router_status['failures']>=2: text=t('google_no_reply')
            if router_status['remaining']>0:
                import math
                reason=self.error_text(router_status['error']) if router_status['error'] else ''
                text=(text+' · ' if router_status['failures']>=2 else '')+t('google_backoff',seconds=math.ceil(router_status['remaining']))+' · '+reason
        if self.update_status and not state['running']: text=self.update_status
        if c['capture_mode']=='window' and probe(self.source_record()): text=self.gate_text(probe(self.source_record()))
        if self.source_snapshot.loading: text=t('snapshot_loading')
        elif self.mode_notice and not state['running'] and not (c['capture_mode']=='window' and probe(self.source_record())): text=self.mode_notice
        if needs and not state['running']: text=self.provider_help.text()
        self.update_streamer(state,c)
        if c['ui']['mode']=='streamer' and state['running'] and self.stream_queue.late_ms and not error and state['status']=='running':
            text=t('stream.overrun',ms=self.stream_queue.late_ms)
        if c['ui']['mode']=='streamer' and state['running'] and not error and state['status']=='running' and not self.stream_queue.late_ms and self.stream_queue.processing_p95_ms is not None and self.stream_queue.processing_p95_ms>c['streamer']['target_latency_ms'] and not router_status['remaining'] and router_status['failures']<2:
            text=t('stream.processing_slow')
        if state['warning'] and not error: text=t(state['warning'])
        self.status.setStyleSheet('color:'+('#EF4444' if error or state['status'].endswith('_error') else '#3DFFA0' if state['running'] and count else '#7D8FA8'))
        self.warning.setText(t(state['warning']) if state['warning'] else self.update_feedback)
        active_keys=set(state['regions']) if state['running'] else set()
        self.runtime.visible_cover_ids={key for key,o in self.overlays.items() if o.isVisible() and c['overlay']['mode']=='cover'} if c['ui']['mode']=='user' and c['capture_mode']=='monitor' else set()
        rois=[s['rect'] for s in state['regions'].values() if s['rect'] and s['online']]
        for key,s in state['regions'].items():
            if key not in self.cards:
                frame=QFrame(); frame.setObjectName('Card'); lay=QVBoxLayout(frame); title=QLabel(t('region_number',number=s['id'])); lay.addWidget(title)
                source=QLabel(''); source.setWordWrap(True); translated=QLabel(''); translated.setWordWrap(True); lay.addWidget(source); lay.addWidget(translated)
                details=QLabel(''); details.setWordWrap(True); details.hide()
                button=QToolButton(); button.setText(t('details')); button.setCheckable(True); button.toggled.connect(details.setVisible); lay.addWidget(button); lay.addWidget(details)
                self.previews.addWidget(frame); self.cards[key]=(frame,source,translated,details)
            _,source,translated,details=self.cards[key]
            source.setText(s['ocr_text'] or '—'); translated.setText(s['translation'] or '—')
            times=s['timings']; stages=' · '.join(t('stage_'+name)+f': {times.get(name,0):.1f} ms' for name in ('capture','ocr','stability','translation','http','render'))
            metrics=s.get('request_metrics',{})
            waits=t('pipeline.waits',cache=round(metrics.get('cache_ms',0),1),provider=round(metrics.get('provider_queue_ms',0),1),
                pacing=round(metrics.get('pacing_ms',0),1),lease=round(metrics.get('lease_ms',0),1),paint=s.get('paint_latency_ms',0))
            details.setText(f'{s["ocr_engine"]} · {t("frames")}: {s["frame_count"]} · {t("cache_hits")}: {state["cache_hits"]} · {t("total_time")}: {s["latency_ms"]} ms\n'+stages+'\n'+waits)
            if c['ui']['mode']=='streamer':continue
            overlay=self.overlays.setdefault(key,OverlayWindow()) if key not in self.overlays else self.overlays[key]
            self.capture_overlays[key]=overlay
            overlay.set_presentation_allowed(key in active_keys and s['online'],self.routing_generation)
            rect=s['rect'] if s['online'] and key in active_keys else None
            options=effective_style(c,s.get('inferred_style'))
            if rect and c['overlay']['mode']=='cover':
                rect,options=subtitle_model(rect,s.get('lines',()),options)
                if rect is None and s['translation']: self.warning.setText(t('no_line_bounds'))
            elif rect and c['overlay']['mode']=='beside':
                monitor=next((m for m in state['monitors'] if m.id==s['monitor']),None)
                rect=beside_rect(rect,monitor.rect,rois) if monitor else None
                if rect is None: self.warning.setText(t('no_overlay_space'))
            if s.get('overlay_blocked') and c['overlay']['mode']=='cover': rect=None
            overlay.render_callback=lambda generation,started,k=key,route=self.routing_generation:self.runtime.rendered(k,generation,started) if self.routing_generation==route and self.settings.get()['ui']['mode']=='user' else None
            overlay.present_region(s if key in active_keys else {},rect,options,c['target_language'])
        for key in list(self.cards):
            if key not in active_keys: self.cards.pop(key)[0].deleteLater()
        for key,o in self.overlays.items():
            if c['ui']['mode']=='streamer' or key not in active_keys:o.set_presentation_allowed(False,self.routing_generation)
        if self.warning.text() and not error: text=self.warning.text()
        if c['ui']['mode']=='streamer' and not error:
            if self.stream_output_error:text=self.tr('stream.output_failed',reason=self.stream_output_error)
            elif self.stream_delay_warning:text=self.tr('stream.delay_changed',ms=c['streamer']['target_latency_ms'])
            elif self.stream_geometry_warning:text=self.tr('help.obs.ready.plan_rerun')
        if c['translate_backend']=='auto':
            active=getattr(self.runtime.router,'active_provider',lambda _:None)(c) or self.auto_default
            provider=t('provider_google_public') if active=='google' else 'DeepL' if active=='deepl' else 'Google Cloud Translation' if active=='google_cloud' else 'Microsoft Translator' if active=='microsoft' else 'LLM · '+c['providers']['llm_preset']
            text='Auto → '+provider+' · '+text
        # Compose once, then avoid repeated notifications/repaints every 33 ms.
        # Different errors and recovery are never held back by a debounce timer.
        if self.status.text()!='● '+text: self.status.setText('● '+text)
        if getattr(self,'workspace',None):self.workspace.refresh(state,c)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,'workspace',None):self.workspace.adapt()

    def showEvent(self,event):
        super().showEvent(event)
        if not getattr(self,'screen_hooked',False) and self.windowHandle():
            self.windowHandle().screenChanged.connect(lambda _:self.fit_compact());self.screen_hooked=True
    def show_normal(self): self.showNormal(); self.raise_(); self.activateWindow()
    def tray_activate(self,reason):
        if reason==QSystemTrayIcon.ActivationReason.DoubleClick: self.show_normal()
    def closeEvent(self,event):
        if not self.resolve_unsaved(): event.ignore(); return
        if self.settings.get()['minimize_to_tray'] and QSystemTrayIcon.isSystemTrayAvailable(): self.hide(); event.ignore()
        else: self.quit_now(); event.accept()
    def quit(self):
        if not self.resolve_unsaved(): return False
        self.quit_now(); return True
    def quit_now(self):
        from PySide6.QtWidgets import QApplication
        self.source_snapshot.cancel(); self.hotkey.close(); self.runtime.stop()
        self.clear_presentations();self.output.hide();self.output_timer.stop();self.timer.stop()
        for o in self.overlays.values(): o.hide()
        self.tray.hide(); QApplication.instance().quit()

    def save_main(self):
        try:
            if self.settings.get()['ui']['mode']=='streamer':
                if not self.latency_spin.hasAcceptableInput(): raise ValueError('Invalid latency')
                self.latency_spin.interpretText(); self.settings.update({'streamer':{'target_latency_ms':self.latency_spin.value()}})
            c=self.settings.get()
            if not .1<=c['poll_interval_sec']<=1 or not 1<=c['stability_frames']<=5: raise ValueError('Invalid sampling')
            transaction=save_ui.ExternalSave({},self.settings)
            self.settings.save(before_commit=transaction.apply,on_failure=transaction.rollback)
        except (OSError,ValueError) as error:
            save_ui.show_save_error(self,self.tr,save_ui.save_reason(self.tr,error)); return False
        save_ui.mark_dirty(self.save_button,False); save_ui.show_saved(self,self.tr,'main'); return True

    def resolve_unsaved(self):
        if not self.settings.dirty: return True
        choice=save_ui.ask_unsaved(self,self.tr)
        if choice=='cancel': return False
        if choice=='save': return self.save_main()
        self.source_snapshot.cancel(); self.editor_action=None
        c=self.settings.discard(); self.tr.set_language(c['ui_language'])
        __import__('logging').getLogger().setLevel(c['log_level']); self.rebuild(); return True
    def check_updates(self):
        if not dev_enabled() or self.update_busy: return
        repo=self.settings.get()['update_repo']
        if not repo: self.runtime.update(warning='repo_missing'); return
        self.update_busy=True
        def work():
            from .updates import check_release,error_reason
            try: self.update_result.emit(('release',check_release(repo)))
            except Exception as e: self.update_result.emit(('error',error_reason(e)))
        threading.Thread(target=work,daemon=True).start()
    def update_finished(self,result):
        self.update_busy=False; kind,value=result
        if kind=='release' and value:
            self.release=value; self.update_banner.setText(self.tr('update_available',version=value['tag_name'])); self.update_banner.show()
        elif kind=='error':
            self.update_feedback=self.tr('update_failed_reason',reason=value)
            logging=__import__('logging'); logging.getLogger(__name__).warning('Update failed: %s',value)
        elif kind=='installed':
            from .updates import launch_updater
            try: launch_updater(value,self.settings.home,self.release['tag_name']); self.quit()
            except Exception as e: self.update_feedback=self.tr('update_failed_reason',reason=type(e).__name__)
    def install_update(self):
        if not dev_enabled() or not self.release or self.update_busy: return
        self.update_busy=True; self.update_banner.setText(self.tr('updating'))
        def work():
            from .updates import download_release,error_reason
            try: self.update_result.emit(('installed',download_release(self.release,self.settings.home)))
            except Exception as e: self.update_result.emit(('error',error_reason(e)))
        threading.Thread(target=work,daemon=True).start()
