"""Offline health and launch interlock; no provider/OBS/credential access."""
from pathlib import Path
import json,sys
from .update_package import UpdateError,atomic_json,sha,read_manifest
from .update_install import Mutex,plan_paths

def acquire_launch(home):
    # Hold App for the process lifetime. Update serializes the gap while the
    # installer waits for the previous App owner to exit.
    with Mutex(home,'Update'):
        lock=Mutex(home,'App');lock.__enter__();return lock

def health(plan_path,nonce):
    from .version import VERSION
    home,tx,plan=plan_paths(plan_path)
    if Path(sys.executable).absolute()!=home/'DragonLens.exe' or nonce!=plan['nonce'] or VERSION!=plan['new_version']:raise UpdateError('invalid_health')
    read_manifest(home,VERSION)
    if sha(home/'application-manifest.json')!=plan['new_manifest_sha']:raise UpdateError('invalid_health')
    from PySide6.QtWidgets import QApplication,QWidget,QLabel,QVBoxLayout
    from PySide6.QtGui import QIcon,QImage,QPainter,QFontDatabase
    from PySide6.QtCore import Qt,QTimer
    from .paths import ASSETS,LOCALES
    # Import real application modules to exercise their frozen DLL/import path,
    # but never construct DesktopRuntime or look up provider credentials.
    from .desktop_ui import MainWindow
    from .update_ui import UpdatePanel
    from .i18n import I18n
    app=QApplication([]);app.setWindowIcon(QIcon(str(ASSETS/'dragonlens.ico')))
    if app.windowIcon().isNull():raise UpdateError('health_failed')
    for font in ASSETS.glob('*.ttf'):
        if QFontDatabase.addApplicationFont(str(font))<0:raise UpdateError('health_failed')
    for language in ('hu','en','zh','es','fr','de','pt','ru','ja','ar','hi'):
        if I18n(language)('release.check')=='release.check':raise UpdateError('health_failed')
    widget=QWidget();layout=QVBoxLayout(widget);layout.addWidget(QLabel('DragonLens '+VERSION))
    widget.resize(320,120);image=QImage(widget.size(),QImage.Format.Format_ARGB32_Premultiplied);image.fill(Qt.GlobalColor.transparent)
    widget.render(image)
    def acknowledge():
        atomic_json(tx/'health.json',dict(nonce=nonce,version=VERSION,manifest_sha256=plan['new_manifest_sha'],healthy=True));app.quit()
    QTimer.singleShot(100,acknowledge)
    return app.exec()
