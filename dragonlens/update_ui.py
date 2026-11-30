"""Asynchronous, explicit production update controls confined to About."""
from pathlib import Path
import subprocess,sys,threading
from PySide6.QtCore import QObject,Signal,Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QCheckBox,QComboBox,
    QPlainTextEdit,QProgressBar,QMessageBox,QDialog,QDialogButtonBox)
from .release_service import ReleaseService
from .release_config import VERSION,CHANNEL,RELEASES_URL
from .update_package import UpdateError

class UpdateController(QObject):
    completed=Signal(object)
    progressed=Signal(int,int)
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.service=ReleaseService(owner.settings.home)
        self.panel=None;self.release=None;self.package=None;self.working=False;self.closed=False
        self.status='idle';self.completed.connect(self.finished);self.progressed.connect(self.progress)
        from PySide6.QtWidgets import QApplication
        QApplication.instance().aboutToQuit.connect(self.shutdown)
    def busy(self):
        from PySide6.QtWidgets import QApplication
        return bool(self.owner.runtime.snapshot().get('running') or getattr(self.owner,'editor_open',False)
            or getattr(self.owner.output,'native_open',False) or QApplication.activeModalWidget())
    def shutdown(self):self.closed=True;self.service.cancel.set()
    def active_changed(self):
        if self.working and self.busy():self.service.cancel.set();self.show_status('session_busy')
    def message(self,code):
        if code.startswith('http_') and code[5:].isdigit():return self.owner.tr('release.http',code=code[5:])
        text=self.owner.tr('release.'+code)
        return text if text!='release.'+code else self.owner.tr('release.failed')+' ('+code+')'
    def show_status(self,code):
        self.status=code
        if self.panel:self.panel.status.setText(self.message(code));self.panel.check.setEnabled(not self.working);self.panel.download.setEnabled(bool(self.release or self.package) and not self.working)
        if self.panel:self.panel.download.setText(self.owner.tr('release.install' if self.package else 'release.download'))
        if self.panel:self.panel.auto.setEnabled(not self.working);self.panel.channel.setEnabled(not self.working)
    def work(self,fn,kind):
        if self.working:self.show_status('check_busy');return
        self.service.cancel.clear();self.working=True;self.show_status('checking' if kind=='check' else 'downloading')
        def execute():
            try:result=fn();value=(kind,result)
            except UpdateError as e:value=('error',e.code)
            except Exception:value=('error','failed')
            if not self.closed:
                try:self.completed.emit(value)
                except RuntimeError:pass
        threading.Thread(target=execute,name='DragonLens release '+kind,daemon=True).start()
    def check(self,manual=True):
        if self.busy():self.show_status('session_busy');return
        self.work(lambda:self.service.check(manual=manual,busy=False),'check')
    def finished(self,value):
        if self.closed:return
        self.working=False;kind,result=value
        if self.busy():self.show_status('session_busy');return
        if kind=='error':self.show_status(result);return
        if kind=='plan':self.launch_plan(result);return
        if kind=='preference':
            self.release=None;self.package=None;self.show_status('saved');return
        if kind=='check':
            self.package=None
            if self.panel:
                from PySide6.QtCore import QSignalBlocker
                a=QSignalBlocker(self.panel.auto);b=QSignalBlocker(self.panel.channel)
                self.panel.auto.setChecked(self.service.prefs['enabled']);self.panel.channel.setCurrentIndex(self.panel.channel.findData(self.service.prefs['channel']))
            if result['status']=='available':
                self.release=result['release']
                if self.panel:self.panel.notes.setPlainText(self.release['notes'])
            else:self.release=None
            self.show_status(result['status']);return
        if kind=='download':
            self.package=Path(result);self.show_status('download_ready');self.confirm_install()
    def progress(self,current,total):
        if self.panel:self.panel.progress.setRange(0,1000);self.panel.progress.setValue(round(current/max(1,total)*1000))
    def confirm_download(self):
        if self.busy():self.show_status('session_busy');return
        if not self.release or self.working:return
        r=self.release
        body=self.owner.tr('release.confirm_download',current=VERSION,new=r['version'],channel=self.owner.tr('release.'+self.service.prefs['channel']),size=f"{r['zip']['size']/1024**2:.1f}")
        if QMessageBox.question(self.owner,self.owner.tr('release.title'),body,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        if self.busy():self.show_status('session_busy');return
        self.work(lambda:self.service.download(r,progress=lambda n,t:self.progressed.emit(n,t)),'download')
    def confirm_install(self):
        if self.busy():self.show_status('session_busy');return
        if not self.package:return
        if not getattr(sys,'frozen',False):self.show_status('manual_install');return
        d=QDialog(self.owner);d.setWindowTitle(self.owner.tr('release.title'));lay=QVBoxLayout(d)
        info=QLabel(self.owner.tr('release.confirm_install'));info.setWordWrap(True);info.setTextFormat(Qt.TextFormat.PlainText);lay.addWidget(info)
        stopped=QCheckBox(self.owner.tr('release.stopped'));lay.addWidget(stopped)
        restart=QCheckBox(self.owner.tr('release.restart'));restart.setChecked(True);lay.addWidget(restart)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        stopped.toggled.connect(buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);lay.addWidget(buttons)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        if self.busy():self.show_status('session_busy');return
        if not self.owner.resolve_unsaved():return
        self.working=True;self.show_status('preparing')
        restart_after=restart.isChecked()
        # Disk/hash validation and helper copying run off the UI thread.
        def prepare():
            from .update_install import prepare_plan
            import os
            return prepare_plan(self.owner.settings.home,self.package,os.getpid(),restart_after)
        self.working=False;self.work(prepare,'plan')
    def launch_plan(self,path):
        if self.service.cancel.is_set():self.show_status('cancelled');return
        if self.busy():self.show_status('session_busy');return
        if not self.owner.resolve_unsaved():return
        helper=Path(path).parent/'DragonLensUpdater.exe'
        try:
            subprocess.Popen([str(helper),'--install',str(path)],cwd=helper.parent,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except OSError:self.show_status('manual_install');return
        self.owner.quit_now()

class UpdatePanel(QWidget):
    def __init__(self,controller,parent=None):
        super().__init__(parent);self.controller=controller;controller.panel=self;t=controller.owner.tr
        lay=QVBoxLayout(self);lay.setContentsMargins(0,0,0,0);lay.setSpacing(10)
        version=QLabel(t('release.current',version=VERSION,channel=t('release.'+CHANNEL)));version.setWordWrap(True);lay.addWidget(version)
        self.auto=QCheckBox(t('release.auto'));self.auto.setChecked(controller.service.prefs['enabled']);lay.addWidget(self.auto)
        self.channel=QComboBox();self.channel.addItem(t('release.beta'),'beta');self.channel.addItem(t('release.stable'),'stable');self.channel.setCurrentIndex(self.channel.findData(controller.service.prefs['channel']));lay.addWidget(self.channel)
        def preference():
            enabled=self.auto.isChecked();channel=self.channel.currentData()
            controller.work(lambda:controller.service.configure(enabled,channel),'preference')
        self.auto.toggled.connect(preference);self.channel.currentIndexChanged.connect(preference)
        row=QVBoxLayout();self.check=QPushButton(t('release.check'));self.check.clicked.connect(lambda _:controller.check(manual=True));row.addWidget(self.check)
        self.download=QPushButton(t('release.download'));self.download.clicked.connect(lambda:controller.confirm_install() if controller.package else controller.confirm_download());self.download.setEnabled(False);row.addWidget(self.download)
        cancel=QPushButton(t('release.cancel'));cancel.clicked.connect(controller.service.cancel.set);row.addWidget(cancel);lay.addLayout(row)
        self.status=QLabel(controller.message(controller.status));self.status.setWordWrap(True);self.status.setTextFormat(Qt.TextFormat.PlainText);lay.addWidget(self.status)
        self.progress=QProgressBar();self.progress.setRange(0,1000);self.progress.setValue(0);lay.addWidget(self.progress)
        self.notes=QPlainTextEdit();self.notes.setReadOnly(True);self.notes.setMaximumHeight(140);self.notes.setPlainText(controller.release['notes'] if controller.release else t('release.notes'));lay.addWidget(self.notes)
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        manual=QPushButton(t('release.manual'));manual.clicked.connect(lambda:QDesktopServices.openUrl(QUrl(RELEASES_URL)));lay.addWidget(manual)
        risk=QLabel(t('release.trust'));risk.setWordWrap(True);risk.setTextFormat(Qt.TextFormat.PlainText);lay.addWidget(risk)
        controller.owner.start.clicked.connect(controller.active_changed)
