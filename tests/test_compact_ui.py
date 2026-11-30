import threading
from types import SimpleNamespace
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QScrollArea
from dragonlens.support import SupportDialog,issues_url,open_issues
from dragonlens.i18n import I18n
from dragonlens import build_info

@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])

def test_missing_qr_and_escape(manager,qt,tmp_path):
    from PySide6.QtTest import QTest
    dialog=SupportDialog(I18n('hu'),asset_path=tmp_path/'missing.png')
    assert dialog.qr.text()==I18n('hu')('support.qr_missing')
    dialog.show(); QTest.keyClick(dialog,Qt.Key.Key_Escape); assert not dialog.isVisible()

@pytest.mark.parametrize('value',['','http://example.com/issues','javascript:alert(1)','https://','https://user:pass@example.com'])  # pragma: allowlist secret -- invalid dummy URL fixture
def test_invalid_issue_urls_never_open(monkeypatch,value):
    from dragonlens import support
    monkeypatch.setattr(build_info,'SUPPORT_ISSUES_URL',value)
    monkeypatch.setattr(support.QDesktopServices,'openUrl',lambda _:pytest.fail('Invalid URL opened'))
    assert issues_url() is None and not open_issues()

def test_https_issue_url_is_opened_only_on_explicit_action(monkeypatch):
    from dragonlens import support
    calls=[]; monkeypatch.setattr(build_info,'SUPPORT_ISSUES_URL','https://example.com/issues')
    monkeypatch.setattr(support.QDesktopServices,'openUrl',lambda url:calls.append(url.toString()) or True)
    assert issues_url() and calls==[]
    assert open_issues() and calls==['https://example.com/issues']

def make_window(manager):
    from dragonlens.desktop_ui import MainWindow
    state={'running':False,'regions':{},'windows':[],'monitors':[],'window_hwnd':0,'window_source':'',
           'error':None,'warning':'','status':'ready','provider_notice':'','repeats':0,'cache_hits':0}
    runtime=SimpleNamespace(snapshot=lambda:state,guard=None,refresh_event=threading.Event(),stop=lambda:None,
                            update=lambda **kw:state.update(kw),router=SimpleNamespace(status=lambda:{'failures':0,'remaining':0},active=None))
    manager.update({'google_notice_seen':True}); window=MainWindow(manager,runtime,SimpleNamespace(snapshot=lambda:[]))
    return window

def test_six_pages_scroll_vertically_with_persistent_footer_and_disabled_issues(manager,qt,monkeypatch):
    monkeypatch.setattr(build_info,'SUPPORT_ISSUES_URL','')
    window=make_window(manager); window.show(); qt.processEvents(); window.tick()
    try:
        assert len(window.workspace.pages)==6
        assert all(s.horizontalScrollBarPolicy()==Qt.ScrollBarPolicy.ScrollBarAlwaysOff for s in window.workspace.pages)
        assert not window.issues_button.isEnabled()
        assert window.minimumHeight()*window.devicePixelRatioF()<=1000
        assert window.workspace.footer.isVisible()
        assert window.start.isVisible() and window.save_button.isVisible() and window.status.isVisible()
        window.resize(window.minimumSize()); qt.processEvents()
        assert window.start.height()==44 and window.support_button.height()>=32
        assert window.workspace.rect().contains(window.status.mapTo(window.workspace,window.status.rect().bottomRight()))
    finally: window.timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide()
