import json,threading
from types import SimpleNamespace
from pathlib import Path
import os,sys,subprocess
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
import pytest
from PySide6.QtWidgets import QApplication,QLineEdit
from dragonlens import dialogs,settings as persistence,credentials
from dragonlens.i18n import I18n
from test_compact_ui import make_window

@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])

@pytest.fixture
def notices(monkeypatch):
    events=[]
    monkeypatch.setattr(dialogs,'show_saved',lambda parent,tr,where:events.append(('saved',where)))
    monkeypatch.setattr(dialogs,'show_save_error',lambda parent,tr,reason:events.append(('error',reason)))
    monkeypatch.setattr(dialogs,'ask_unsaved',lambda *a:'cancel')
    return events

@pytest.fixture
def vault(monkeypatch):
    data={}; writes=[]
    def write(value,target): data[target]=value; writes.append(target)
    monkeypatch.setattr(dialogs,'read_key',lambda target:data.get(target,''))
    monkeypatch.setattr(credentials,'read_key',lambda target:data.get(target,''))
    monkeypatch.setattr(dialogs,'save_key',write)
    monkeypatch.setattr(credentials,'delete_key',lambda target:data.pop(target,None))
    return data,writes

def setting_dialog(manager):
    owner=SimpleNamespace(refresh_labels=lambda:None,check_updates=lambda:None,tail=SimpleNamespace(snapshot=lambda:[]))
    # QDialog requires a native QWidget parent.
    from PySide6.QtWidgets import QWidget
    parent=QWidget(); parent.refresh_labels=owner.refresh_labels; parent.check_updates=owner.check_updates; parent.tail=owner.tail; parent.rebuild=lambda:None
    dialog=dialogs.SettingsDialog(manager,I18n('hu'),SimpleNamespace(clear_cache_event=threading.Event()),parent)
    return dialog,parent

def cleanup(window):
    window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide(); window.output.hide()
    for overlay in window.overlays.values(): overlay.hide()

def test_settings_explicit_save_confirms_after_real_write(manager,qt,notices,vault,monkeypatch):
    dialog,parent=setting_dialog(manager); original=manager.path.read_bytes(); dialog.show(); qt.processEvents()
    dialog.interval_spin.setValue(.6); dialog.public_url.setText('https://example.test/translate')
    dialog.glossary.setPlainText('pre|Chief|Master Chief\n')
    assert manager.path.read_bytes()==original and manager.dirty
    checks=[]
    def success(p,tr,where):
        checks.append(json.loads(manager.path.read_text(encoding='utf-8'))['poll_interval_sec'])
        notices.append(('saved',where))
    monkeypatch.setattr(dialogs,'show_saved',success)
    assert dialog.save_settings()
    assert checks==[.6] and notices==[('saved','settings')]
    assert manager.get()['google_public_endpoint']=='https://example.test/translate'
    assert manager.glossary_path().read_text(encoding='utf-8')=='pre|Chief|Master Chief\n'
    assert dialog.isVisible() and not manager.dirty
    dialog.hide(); parent.hide()

def test_write_failure_preserves_old_json_glossary_and_credentials(manager,qt,notices,vault,monkeypatch):
    data,_=vault; target='Dragon989.DragonLens.DeepL'; data[target]='old-owned-fixture'
    dialog,parent=setting_dialog(manager); old=manager.path.read_bytes(); glossary=manager.glossary_path().read_bytes()
    dialog.interval_spin.setValue(.7); dialog.glossary.setPlainText('pre|A|B\n')
    dialog.key_fields[target].setText('new-owned-fixture')
    original=persistence.os.replace
    def replace(src,dst):
        if Path(dst)==manager.path: raise PermissionError(13,'private-path-and-value-must-not-show')
        return original(src,dst)
    monkeypatch.setattr(persistence.os,'replace',replace)
    assert not dialog.save_settings()
    assert manager.path.read_bytes()==old and manager.glossary_path().read_bytes()==glossary
    assert data[target]=='old-owned-fixture'
    assert len(notices)==1 and notices[0][0]=='error' and 'private-path' not in notices[0][1]
    assert manager.dirty and not list(manager.folder.glob('.*.tmp'))
    dialog.hide(); parent.hide()

@pytest.mark.parametrize('field,value,name',[('interval_spin','9.9','Mintavételi'),('public_url','http://example.test','Google'),('stability_spin','9','Stabil')])
def test_invalid_field_blocks_write_and_is_highlighted(manager,qt,notices,vault,field,value,name):
    dialog,parent=setting_dialog(manager); before=manager.path.read_bytes()
    widget=getattr(dialog,field)
    if hasattr(widget,'lineEdit'): widget.lineEdit().setText(value)
    else: widget.setText(value)
    assert not dialog.save_settings()
    assert manager.path.read_bytes()==before and 'EF4444' in widget.styleSheet()
    assert notices[0][0]=='error' and name.casefold() in notices[0][1].casefold()
    dialog.hide(); parent.hide()

def test_empty_key_does_not_delete_and_nonempty_never_goes_to_disk(manager,qt,notices,vault,caplog):
    data,writes=vault; target='Dragon989.DragonLens.DeepL'; data[target]='existing-owned-fixture'
    dialog,parent=setting_dialog(manager)
    assert dialog.save_settings() and data[target]=='existing-owned-fixture' and writes==[]
    dialog.key_fields[target].setText('new-owned-fixture')
    assert dialog.save_settings() and data[target]=='new-owned-fixture'
    assert 'new-owned-fixture' not in manager.path.read_text(encoding='utf-8') and 'new-owned-fixture' not in caplog.text
    assert dialog.key_fields[target].text()==''
    dialog.hide(); parent.hide()

@pytest.mark.parametrize('mode',['user','streamer'])
def test_main_save_both_tabs_keeps_running_and_all_state(manager,qt,notices,vault,mode):
    window=make_window(manager); state=window.runtime.snapshot(); state['running']=True
    calls=[]; window.runtime.stop=lambda:calls.append('stop'); window.runtime.start=lambda:calls.append('start')
    before=manager.path.read_bytes(); window.mode_tabs.setCurrentIndex(1 if mode=='streamer' else 0)
    manager.update({'platform_profile':'other','target_language':'de','translate_backend':'auto','allow_paid_auto':True,
                    'overlay':{'font_size_px':52},'streamer':{'output_size':'1080p'}})
    if mode=='streamer': window.latency_spin.setValue(3456)
    assert manager.path.read_bytes()==before and manager.dirty
    assert window.save_main()
    saved=json.loads(manager.path.read_text(encoding='utf-8'))
    assert saved==manager.get() and saved['ui']['mode']==mode
    assert saved['target_language']=='de' and saved['overlay']['font_size_px']==52
    assert state['running'] and calls==[] and notices==[('saved','main')]
    cleanup(window)

def test_close_discard_restores_saved_state_and_cancel_keeps_draft(manager,qt,notices,vault,monkeypatch):
    window=make_window(manager); old=manager.saved(); manager.update({'target_language':'de'})
    assert not window.resolve_unsaved() and manager.get()['target_language']=='de'
    monkeypatch.setattr(dialogs,'ask_unsaved',lambda *a:'discard')
    assert window.resolve_unsaved() and manager.get()==old and not manager.dirty
    cleanup(window)

def test_settings_discard_removes_pending_key_and_glossary(manager,qt,notices,vault,monkeypatch):
    dialog,parent=setting_dialog(manager); old=manager.saved(); before=manager.path.read_bytes()
    dialog.interval_spin.setValue(.8); dialog.key_fields['Dragon989.DragonLens.DeepL'].setText('owned-draft-fixture')
    dialog.glossary.setPlainText('pre|A|B\n')
    monkeypatch.setattr(dialogs,'ask_unsaved',lambda *a:'discard')
    assert dialog.resolve_unsaved()
    assert manager.get()==old and manager.path.read_bytes()==before and not vault[0]
    dialog.hide(); parent.hide()

def test_settings_update_is_only_live_memory_until_explicit_save(manager):
    old=manager.path.read_bytes(); manager.update({'target_language':'de'})
    assert manager.path.read_bytes()==old and manager.dirty
    assert persistence.Settings(manager.home).get()['target_language']=='hu'
    manager.save()
    assert persistence.Settings(manager.home).get()['target_language']=='de' and not manager.dirty

def test_glossary_only_save_does_not_commit_other_fields(manager,qt,notices,vault):
    dialog,parent=setting_dialog(manager); before=manager.path.read_bytes()
    dialog.interval_spin.setValue(.7); dialog.glossary.setPlainText('pre|A|B\n')
    dialog.save_glossary()
    assert manager.path.read_bytes()==before and manager.dirty
    assert manager.glossary_path().read_text(encoding='utf-8')=='pre|A|B\n' and not notices
    dialog.hide(); parent.hide()

def test_flush_failure_never_updates_vault_or_json(manager,qt,notices,vault,monkeypatch):
    dialog,parent=setting_dialog(manager); old=manager.path.read_bytes()
    dialog.key_fields['Dragon989.DragonLens.DeepL'].setText('owned-fixture-value')
    monkeypatch.setattr(persistence.os,'fsync',lambda fd:(_ for _ in ()).throw(PermissionError(13,'private')))
    assert not dialog.save_settings()
    assert manager.path.read_bytes()==old and vault[1]==[] and notices[0][0]=='error'
    dialog.hide(); parent.hide()

def test_pending_fields_survive_language_rebuild(manager,qt,notices,vault):
    dialog,parent=setting_dialog(manager)
    target='Dragon989.DragonLens.DeepL'
    dialog.key_fields[target].setText('owned-draft-value')
    dialog.public_url.setText('http://invalid.test'); dialog.glossary.setPlainText('pre|A|B\n')
    dialog.language('en')
    assert dialog.key_fields[target].text()=='owned-draft-value'
    assert dialog.public_url.text()=='http://invalid.test' and dialog.glossary.toPlainText()=='pre|A|B\n'
    assert not dialog.save_settings() and not vault[0]
    dialog.hide(); parent.hide()

def test_invalid_number_keeps_raw_text_on_save_click(manager,qt,notices,vault):
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt
    dialog,parent=setting_dialog(manager); dialog.show(); qt.processEvents(); before=manager.path.read_bytes()
    dialog.interval_spin.setFocus(); dialog.interval_spin.lineEdit().setText('9.9')
    QTest.mouseClick(dialog.save_button,Qt.MouseButton.LeftButton)
    assert manager.path.read_bytes()==before and notices[0][0]=='error'
    assert 'EF4444' in dialog.interval_spin.styleSheet()
    dialog.hide(); parent.hide()

def test_main_close_cancel_and_failed_save_keep_window_open(manager,qt,notices,vault,monkeypatch):
    window=make_window(manager); window.show(); qt.processEvents()
    manager.update({'target_language':'de'}); window.close(); assert window.isVisible()
    monkeypatch.setattr(dialogs,'ask_unsaved',lambda *a:'save')
    monkeypatch.setattr(persistence.os,'replace',lambda *a:(_ for _ in ()).throw(PermissionError(13,'private')))
    window.close()
    assert window.isVisible() and notices[-1][0]=='error' and not any(n[0]=='saved' for n in notices)
    cleanup(window)

@pytest.mark.parametrize('location',['main','settings'])
def test_real_save_button_builds_modal_confirmation_after_write(manager,qt,vault,monkeypatch,location):
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt
    manager.update({'ui_language':'hu'}); observed=[]
    def execute(box):
        saved=json.loads(manager.path.read_text(encoding='utf-8'))
        observed.append((box.windowTitle(),box.text(),box.isModal(),saved['target_language']))
        return dialogs.QMessageBox.StandardButton.Ok
    monkeypatch.setattr(dialogs.QMessageBox,'exec',execute)
    if location=='main':
        widget=make_window(manager); parent=None
    else: widget,parent=setting_dialog(manager)
    widget.show(); qt.processEvents(); manager.update({'target_language':'de'})
    QTest.mouseClick(widget.save_button,Qt.MouseButton.LeftButton)
    assert observed==[('Mentve',I18n('hu')('save.ok.'+location),True,'de')]
    assert widget.isVisible()
    if location=='main': cleanup(widget)
    else: widget.hide(); parent.hide()

@pytest.mark.parametrize('scale',[1.,1.25,1.5])
def test_main_save_layout_at_effective_dpi(scale,tmp_path):
    env=dict(os.environ); env['DRAGONLENS_DEV']='0'; env['QT_SCALE_FACTOR']='1'
    probe=subprocess.run([sys.executable,__file__,'--probe'],env=env,cwd=ROOT,text=True,capture_output=True)
    assert probe.returncode==0,probe.stderr
    env['QT_SCALE_FACTOR']=str(scale/float(probe.stdout.strip()))
    result=subprocess.run([sys.executable,__file__,'--layout',str(tmp_path)],env=env,cwd=ROOT,text=True,capture_output=True)
    assert result.returncode==0,result.stdout+'\n'+result.stderr

if __name__=='__main__':
    from PySide6.QtWidgets import QScrollArea
    app=QApplication([])
    if '--probe' in sys.argv: print(app.primaryScreen().devicePixelRatio()); raise SystemExit()
    manager=persistence.Settings(Path(sys.argv[-1])); window=make_window(manager)
    window.move(app.primaryScreen().availableGeometry().center()-window.rect().center()); window.show(); app.processEvents()
    for index in (0,1):
        window.mode_tabs.setCurrentIndex(index); app.processEvents(); window.fit_compact(); app.processEvents()
        assert window.screen().availableGeometry().contains(window.frameGeometry()),window.frameGeometry().getRect()
        assert len(window.workspace.pages)==6
        assert window.save_button.isVisible() and window.save_button.geometry().bottom()<window.start.geometry().top()
        assert window.centralWidget().rect().contains(window.start.geometry()) and window.centralWidget().rect().contains(window.status.geometry())
    cleanup(window)
