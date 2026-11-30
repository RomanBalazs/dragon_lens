"""Portable DXGI desktop entry point; developer tools are separate source scripts."""
import argparse
import logging
from logging.handlers import RotatingFileHandler
import sys
from .version import VERSION


def setup_logging(home,level='INFO'):
    from .monitor_runtime import LogTail
    tail=LogTail(); formatter=logging.Formatter('%(asctime)s · %(levelname)s · %(message)s','%H:%M:%S')
    file=RotatingFileHandler(home/'logs/dragonlens.log',maxBytes=2_000_000,backupCount=3,encoding='utf-8')
    handlers=[file,tail]
    if sys.stderr is not None: handlers.append(logging.StreamHandler())
    for handler in handlers: handler.setFormatter(formatter)
    logging.basicConfig(level=level,handlers=handlers,force=True)
    # HTTP wire diagnostics could include Authorization headers or URL parameters.
    for name in ('urllib3','requests','httpx','comtypes','dxcam'): logging.getLogger(name).setLevel(logging.WARNING)
    return tail


def main():
    if len(sys.argv)==4 and sys.argv[1]=='--update-health':
        from .update_bootstrap import health
        return health(__import__('pathlib').Path(sys.argv[2]).absolute(),sys.argv[3])
    parser=argparse.ArgumentParser(description='DragonLens '+VERSION)
    parser.add_argument('--tray',action='store_true'); args=parser.parse_args()
    from .paths import prepare_paths,ASSETS
    home=prepare_paths()
    from .update_bootstrap import acquire_launch
    launch_lock=acquire_launch(home) if getattr(sys,'frozen',False) else None
    from PySide6.QtGui import QFontDatabase,QFont,QIcon
    from PySide6.QtWidgets import QApplication,QMessageBox
    app=QApplication(sys.argv[:1]); app.setApplicationName('DragonLens'); app.setOrganizationName('Dragon989 Labs')
    app.setWindowIcon(QIcon(str(ASSETS/'dragonlens.ico')))
    for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
    QFont.insertSubstitutions('Inter',['Noto Sans Arabic','Noto Sans Devanagari','Segoe UI','Microsoft YaHei UI','Yu Gothic UI'])
    app.setFont(QFont('Inter',10))
    from .settings import Settings
    from .monitor_runtime import DesktopRuntime
    from .desktop_ui import MainWindow
    settings=Settings(home); tail=setup_logging(home,settings.get()['log_level']); runtime=None; window=None
    try:
        runtime=DesktopRuntime(settings); window=MainWindow(settings,runtime,tail)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1500,lambda:window.production_updates.check(manual=False))
        logging.info('DragonLens %s · DXGI portable',VERSION)
        if not args.tray or not window.tray.isSystemTrayAvailable(): window.show()
        from .mode import dev_enabled
        status=home/'user_data/update-result.json'
        if dev_enabled() and status.exists():
            import json
            result=json.loads(status.read_text(encoding='utf-8-sig'))
            window.update_status=window.tr('update_success',version=result.get('version','')) if result.get('success') else window.tr('update_failed')
            import os
            os.replace(status,status.with_name('update-result.last.json'))
        app.aboutToQuit.connect(runtime.stop)
        return app.exec()
    except Exception as exc:
        logging.error('Desktop startup failed: %s',type(exc).__name__)
        QMessageBox.critical(None,'DragonLens',type(exc).__name__+'\n'+str(home/'logs/dragonlens.log')); return 1
    finally:
        if window:
            window.hotkey.close(); window.tray.hide()
            for overlay in window.overlays.values(): overlay.hide()
        if runtime: runtime.shutdown()
        if launch_lock:launch_lock.__exit__(None,None,None)
