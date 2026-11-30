"""OBS help: native Qt widgets, no live OBS, network or persistent help state."""
from pathlib import Path
import os,re,subprocess,sys

import pytest
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QDesktopServices,QTextTable
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialogButtonBox,QWidget

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dragonlens.dialogs import HelpDialog
from dragonlens.i18n import I18n


@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])


def retire_help_owner(owner,qt):
    """Retire this test-owned window tree before a non-GUI worker can collect it."""
    import time,shiboken6
    from PySide6.QtCore import QCoreApplication,QEvent
    from dragonlens import obs_ready
    dialogs=owner.findChildren(obs_ready.ObsReadyDialog)
    operations={dialog.operation for dialog in dialogs}
    for dialog in dialogs:dialog.reject()
    deadline=time.monotonic()+3
    while any(worker.operation in operations for worker in obs_ready._workers) and time.monotonic()<deadline:
        qt.processEvents();QTest.qWait(1)
    assert not any(worker.operation in operations for worker in obs_ready._workers),'Owned OBS test worker did not retire'
    # Operations deliberately have no QObject parent while a worker is active.
    # This test also owns their lifetime: after native worker retirement, do
    # not leave those wrappers to an unrelated later worker's Python GC.
    for operation in operations:operation.deleteLater()
    owner.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);qt.processEvents()
    assert not shiboken6.isValid(owner)
    assert all(not shiboken6.isValid(operation) for operation in operations)


@pytest.fixture
def help_owner(qt):
    owner=QWidget()
    yield owner
    retire_help_owner(owner,qt)


@pytest.mark.parametrize('language',['hu','en','de','ar','hi','zh','es','fr','pt','ru','ja'])
def test_modal_help_title_language_sections_and_error_table(qt,language):
    dialog=HelpDialog(I18n(language)); dialog.show(); qt.processEvents()
    try:
        hu=language=='hu'
        assert dialog.isVisible() and dialog.isModal()
        assert dialog.windowTitle()==('OBS beállítás súgó' if hu else 'OBS setup help')
        assert dialog.layoutDirection()==Qt.LayoutDirection.LeftToRight
        expected=(['WebSocket-szerver bekapcsolása','Port','Hitelesítés','A jelszó megkeresése','Jelszó megadása a DragonLensben','Gyakori hibák'] if hu else
                  ['Enable the WebSocket server','Port','Authentication','Find the password','Enter the password in DragonLens','Common errors'])
        headings=[]; block=dialog.browser.document().begin()
        while block.isValid():
            if block.blockFormat().headingLevel()==2: headings.append(block.text())
            block=block.next()
        assert headings==expected
        tables=[frame for frame in dialog.browser.document().rootFrame().childFrames() if isinstance(frame,QTextTable)]
        assert len(tables)==1 and tables[0].rows()==3 and tables[0].columns()==2
        assert [tables[0].cellAt(i,0).firstCursorPosition().block().text() for i in range(3)]==[
            'OBS Studio is not running','OBS WebSocket is not reachable','Connection/authentication failed']
        assert all(tables[0].cellAt(i,1).firstCursorPosition().block().text() for i in range(3))
    finally: dialog.reject()


@pytest.mark.parametrize('action',['esc','close'])
def test_esc_and_close_button_close_dialog(qt,action):
    dialog=HelpDialog(I18n('en')); dialog.show(); qt.processEvents()
    if action=='esc': QTest.keyClick(dialog,Qt.Key.Key_Escape)
    else: QTest.mouseClick(dialog.buttons.button(QDialogButtonBox.StandardButton.Close),Qt.MouseButton.LeftButton)
    assert not dialog.isVisible()


def test_read_only_scrollable_rich_text_has_no_links_or_secret_values(qt,monkeypatch):
    monkeypatch.setattr(QDesktopServices,'openUrl',lambda *_:pytest.fail('External browser opened'))
    for language in ('hu','en'):
        dialog=HelpDialog(I18n(language)); dialog.show(); dialog.resize(dialog.minimumSize()); qt.processEvents()
        browser=dialog.browser
        assert browser.isReadOnly() and not browser.openLinks() and not browser.openExternalLinks()
        assert browser.horizontalScrollBarPolicy()==Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert browser.horizontalScrollBar().maximum()==0 and not browser.horizontalScrollBar().isVisible()
        # Short content may fit at the preferred size. Verify real scrolling by
        # limiting the viewport, without altering the document or application UI.
        browser.setMaximumHeight(200); qt.processEvents()
        assert browser.verticalScrollBar().maximum()>0
        browser.verticalScrollBar().setValue(browser.verticalScrollBar().maximum())
        assert browser.verticalScrollBar().value()>0
        text=browser.toPlainText()
        assert '4455' in text and 'localhost:4455' in text
        assert not re.search(r'(?i)password\s*[:=]\s*\S+|(?:https?|wss?)://|\b[A-Z]:[\\/]',text)
        block=browser.document().begin()
        while block.isValid():
            fragments=block.begin()
            while not fragments.atEnd():
                assert not fragments.fragment().charFormat().isAnchor()
                fragments+=1
            block=block.next()
        dialog.reject()


def test_help_open_close_does_not_access_disk_network_or_credentials(qt,monkeypatch,tmp_path):
    import builtins,socket
    from dragonlens import credentials,obs_ready
    translation=I18n('hu')  # Locale data already loaded before help opens.
    before=set(tmp_path.rglob('*')); monkeypatch.chdir(tmp_path)
    def forbidden(*args,**kwargs): pytest.fail('Help attempted I/O or credential access')
    monkeypatch.setattr(builtins,'open',forbidden)
    monkeypatch.setattr(Path,'open',forbidden)
    monkeypatch.setattr(Path,'write_text',forbidden); monkeypatch.setattr(Path,'write_bytes',forbidden)
    monkeypatch.setattr(socket,'create_connection',forbidden)
    monkeypatch.setattr(QDesktopServices,'openUrl',forbidden)
    monkeypatch.setattr(credentials,'read_key',forbidden); monkeypatch.setattr(credentials,'save_key',forbidden)
    monkeypatch.setattr(obs_ready.ObsClient,'__init__',forbidden)
    dialog=HelpDialog(translation); dialog.show(); qt.processEvents(); dialog.reject()
    assert set(tmp_path.rglob('*'))==before


@pytest.mark.parametrize('language',['hu','en'])
def test_existing_manual_guide_button_opens_new_help(manager,qt,monkeypatch,language):
    from test_compact_ui import make_window
    from dragonlens import obs_ready
    from PySide6.QtWidgets import QPushButton
    manager.update({'ui_language':language}); window=make_window(manager)
    # The enclosing OBS dialog is only a widget fixture: no preflight or OBS I/O.
    monkeypatch.setattr(obs_ready.ObsReadyDialog,'preflight',lambda self:None)
    ready=obs_ready.ObsReadyDialog(window); ready.show(); qt.processEvents()
    button=ready.guide_button
    assert button.text()==('Segítség' if language=='hu' else 'Help')
    observed=[]; before=manager.path.read_bytes()
    def inspect_and_close():
        modal=qt.activeModalWidget()
        observed.append((isinstance(modal,HelpDialog),modal.windowTitle(),modal.isModal()))
        modal.reject()
    try:
        QTimer.singleShot(0,inspect_and_close)
        QTest.mouseClick(button,Qt.MouseButton.LeftButton)
        qt.processEvents()
        assert observed==[(True,'OBS beállítás súgó' if language=='hu' else 'OBS setup help',True)]
        assert manager.path.read_bytes()==before
    finally:
        ready.reject(); window.timer.stop(); window.output_timer.stop(); window.hotkey.close()
        window.tray.hide(); window.hide(); window.output.hide()


@pytest.mark.parametrize('language',['hu','en'])
def test_streamer_help_button_works_without_obs(manager,qt,monkeypatch,language):
    from test_compact_ui import make_window
    from dragonlens import obs_ready
    manager.update({'ui_language':language})
    monkeypatch.setattr(obs_ready,'obs_running',lambda:pytest.fail('Help checked OBS process'))
    monkeypatch.setattr(obs_ready.ObsClient,'__init__',lambda *a,**k:pytest.fail('Help opened a connection'))
    window=make_window(manager); window.show(); window.mode_tabs.setCurrentIndex(1); window.workspace.navigate(4); qt.processEvents()
    observed=[]
    def inspect():
        modal=qt.activeModalWidget(); observed.append(isinstance(modal,HelpDialog)); modal.reject()
    try:
        assert window.obs_help_button.isVisible() and window.obs_help_button.text()==('Segítség' if language=='hu' else 'Help')
        QTimer.singleShot(0,inspect); QTest.mouseClick(window.obs_help_button,Qt.MouseButton.LeftButton)
        assert observed==[True]
    finally:
        window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide(); window.output.hide()


@pytest.mark.parametrize('language',['hu','en'])
def test_obs_not_running_opens_help_automatically(manager,qt,monkeypatch,language,help_owner):
    from dragonlens import obs_ready
    from PySide6.QtWidgets import QLabel
    owner=help_owner; owner.settings=manager; owner.tr=I18n(language); owner.status=QLabel(owner)
    monkeypatch.setattr(obs_ready,'read_key',lambda *a:pytest.fail('Vault read without OBS'))
    dialog=obs_ready.ObsReadyDialog(owner,running=lambda:False,client_factory=lambda *a:pytest.fail('Connected without OBS'))
    dialog.show()
    import time
    until=time.monotonic()+3
    while (dialog.help_dialog is None or not dialog.help_dialog.isVisible()) and time.monotonic()<until: qt.processEvents()
    assert isinstance(dialog.help_dialog,HelpDialog) and dialog.help_dialog.isVisible() and dialog.help_dialog.isModal()
    assert dialog.missing_box.help_button.text()==('Segítség' if language=='hu' else 'Help')
    assert dialog.help_dialog.windowTitle()==('OBS beállítás súgó' if language=='hu' else 'OBS setup help')
    dialog.help_dialog.reject(); dialog.missing_box.cancel_button.click()
    until=time.monotonic()+3
    while not dialog.operation.reported and time.monotonic()<until: qt.processEvents()
    assert not dialog.isVisible() and dialog.operation.reported
    owner.hide()


@pytest.mark.parametrize('scale',[1.,1.25,1.5])
def test_help_fits_effective_dpi_without_horizontal_scroll(scale,tmp_path):
    env=dict(os.environ,QT_SCALE_FACTOR='1',PYTHONDONTWRITEBYTECODE='1')
    probe=subprocess.run([sys.executable,'-B',__file__,'--probe'],cwd=ROOT,env=env,capture_output=True,text=True)
    assert probe.returncode==0,probe.stderr
    env['QT_SCALE_FACTOR']=str(scale/float(probe.stdout.strip()))
    result=subprocess.run([sys.executable,'-B',__file__,'--layout',str(scale),str(tmp_path)],cwd=ROOT,env=env,capture_output=True,text=True)
    assert result.returncode==0,result.stdout+'\n'+result.stderr


if __name__=='__main__':
    app=QApplication([])
    if '--probe' in sys.argv: print(app.primaryScreen().devicePixelRatio()); raise SystemExit()
    parent=QWidget(); parent.resize(300,200)
    parent.move(app.primaryScreen().availableGeometry().center()-parent.rect().center()); parent.show(); app.processEvents()
    for language in ('hu','en'):
        dialog=HelpDialog(I18n(language),parent); dialog.show(); app.processEvents()
        assert dialog.screen().availableGeometry().contains(dialog.frameGeometry()),(dialog.frameGeometry().getRect(),dialog.screen().availableGeometry().getRect())
        if float(sys.argv[sys.argv.index('--layout')+1])==1.: assert dialog.minimumWidth()>=560 and dialog.minimumHeight()>=600
        for size in (dialog.size(),dialog.minimumSize()):
            dialog.resize(size); app.processEvents()
            assert dialog.rect().contains(dialog.buttons.geometry()) and dialog.buttons.isVisible()
            assert not dialog.browser.horizontalScrollBar().isVisible() and dialog.browser.horizontalScrollBar().maximum()==0
        dialog.reject()
    parent.hide()
    from test_compact_ui import make_window
    from dragonlens.settings import Settings
    from PySide6.QtWidgets import QScrollArea
    settings=Settings(Path(sys.argv[-1])); settings.update({'ui_language':'hu','ui':{'mode':'streamer'}})
    window=make_window(settings); window.move(app.primaryScreen().availableGeometry().center()-window.rect().center())
    window.show(); app.processEvents(); window.fit_compact(); app.processEvents()
    assert window.screen().availableGeometry().contains(window.frameGeometry()),window.frameGeometry().getRect()
    assert len(window.workspace.pages)==6
    window.workspace.navigate(4); app.processEvents()
    assert window.obs_help_button.isVisible() and window.start.isVisible() and window.status.isVisible()
    assert window.centralWidget().rect().contains(window.start.geometry()) and window.centralWidget().rect().contains(window.status.geometry())
    window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide(); window.output.hide()
