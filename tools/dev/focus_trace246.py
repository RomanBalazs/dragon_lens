"""Offline focused pytest with Qt diagnostics to identify a native abort."""
from pathlib import Path
import sys,faulthandler
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));faulthandler.enable()
from PySide6.QtCore import qInstallMessageHandler
def message(kind,context,text):
    print('QT246',str(kind),text,file=sys.stderr,flush=True)
qInstallMessageHandler(message)
import pytest
raise SystemExit(pytest.main(sys.argv[1:]))
