"""All OBS requests are mocked: no live OBS, network, password or output settings."""
import json
import os
from pathlib import Path
import subprocess,sys
from types import SimpleNamespace

import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget, QMessageBox, QPushButton, QDialog, QLabel

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dragonlens import obs_ready as obs


def test_close_during_preflight_does_not_destroy_running_worker():
    env=dict(os.environ,PYTHONFAULTHANDLER='1')
    result=subprocess.run([sys.executable,__file__,'--close-crash-repro'],env=env,
        cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stdout+'\n'+result.stderr


@pytest.mark.parametrize('stage',['preflight','connect','run'])
@pytest.mark.parametrize('action',['accept','esc','window'])
def test_close_cancels_in_flight_work_and_reports_only_to_owner(owner,qt,monkeypatch,stage,action):
    import threading
    from PySide6.QtCore import QCoreApplication,QEvent
    import shiboken6
    entered=threading.Event(); release=threading.Event(); server=FakeOBS(); connections=[]; errors=[]
    monkeypatch.setattr(sys,'excepthook',lambda kind,error,tb:errors.append(error))
    monkeypatch.setattr(obs,'read_key',lambda _: 'dummy-private-password')
    monkeypatch.setattr(obs.QMessageBox,'warning',lambda *a:pytest.fail('Message box after cancellation'))
    class Connection:
        def __init__(self): self.closed=False; connections.append(self)
        def request(self,kind,**data):
            if stage=='run' and kind=='CreateSourceFilter' and not entered.is_set():
                entered.set(); assert release.wait(4)
            if self.closed: raise obs.ObsError(key='error_lost')
            return server.request(kind,**data)
        def close(self):
            self.closed=True
            if stage=='run': release.set()
    def running():
        if stage=='preflight': entered.set(); assert release.wait(4)
        return True
    def connect(password):
        if stage=='connect' and not entered.is_set(): entered.set(); assert release.wait(4)
        return Connection()
    dialog=obs.ObsReadyDialog(owner,client_factory=connect,running=running,
        resolver=lambda record: GAME if record['hwnd']==101 else OUTPUT)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.show()
    if stage=='run':
        wait(qt,lambda:dialog.run_button.isEnabled()); dialog.run_plan()
    wait(qt,entered.is_set)
    operation=dialog.operation
    if action=='accept': dialog.accept()
    elif action=='esc': QTest.keyClick(dialog,Qt.Key.Key_Escape)
    else: dialog.close()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert not shiboken6.isValid(dialog)
    release.set()
    wait(qt,lambda:operation.reported and operation.active is None and bool(owner.status.text()))
    assert errors==[] and operation.password=='' and all(c.closed for c in connections)
    assert 'dummy-private-password' not in owner.status.text()
    if stage=='run':
        assert len(connections)==2  # Cancelled connection plus fresh Undo connection.
        assert server.collection=='Original' and server.scene=='Original Scene'
        assert 'restored' in owner.status.text() and 'DragonLens – Stream' in server.names
        assert not any(kind.startswith('Remove') for kind,_ in server.calls)
    else:
        assert 'no scene changes' in owner.status.text()
        assert server.calls==[]


@pytest.mark.parametrize('language',['hu','en','ar'])
def test_plan_and_bottom_controls_follow_opening_language(owner,qt,monkeypatch,language):
    from dragonlens.i18n import I18n
    owner.tr=I18n(language); monkeypatch.setattr(obs,'read_key',lambda _: 'dummy')
    dialog=obs.ObsReadyDialog(owner,client_factory=lambda _:FakeOBS(),running=lambda:True,resolver=lambda _:GAME)
    dialog.show(); wait(qt,lambda:dialog.run_button.isEnabled())
    if language=='hu':
        assert dialog.guide_button.text()=='Segítség' and dialog.run_button.text()=='Végrehajtás'
        assert 'ÚJ gyűjtemény létrehozása' in dialog.actions.toPlainText()
        assert 'Create NEW collection' not in dialog.actions.toPlainText()
    else:
        assert dialog.guide_button.text()=='Help' and 'Create NEW collection' in dialog.actions.toPlainText()
    close_dialog(qt,dialog)


def test_cancelled_run_reports_failed_undo_to_owner(owner,qt,monkeypatch):
    import threading
    entered=threading.Event(); release=threading.Event(); server=FakeOBS(); connected=[]
    monkeypatch.setattr(obs,'read_key',lambda _: 'dummy-private-password')
    monkeypatch.setattr(obs.QMessageBox,'warning',lambda *a:pytest.fail('Message after closing'))
    class Connection:
        def request(self,kind,**data):
            if kind=='CreateInput': entered.set(); assert release.wait(4)
            return server.request(kind,**data)
        def close(self): release.set()
    def connect(password):
        connected.append(1)
        if len(connected)>1: raise obs.ObsError(key='error_password')
        return Connection()
    dialog=obs.ObsReadyDialog(owner,client_factory=connect,running=lambda:True,resolver=lambda record:GAME if record['hwnd']==101 else OUTPUT)
    dialog.show(); wait(qt,lambda:dialog.run_button.isEnabled()); dialog.run_plan(); wait(qt,entered.is_set)
    dialog.close(); wait(qt,lambda:dialog.operation.reported and dialog.operation.active is None and bool(owner.status.text()))
    assert 'Restore the previous selection manually' in owner.status.text() and '4009' in owner.status.text()
    assert 'dummy-private-password' not in owner.status.text() and dialog.operation.password==''
    assert server.collection!='Original' and not any(k.startswith('Remove') for k,_ in server.calls)


def test_owner_deletion_during_worker_does_not_update_deleted_widgets(manager,qt,monkeypatch):
    import threading,shiboken6
    from PySide6.QtCore import QCoreApplication,QEvent
    from dragonlens.i18n import I18n
    entered=threading.Event(); release=threading.Event(); errors=[]
    owner=QWidget(); owner.settings=manager; owner.tr=I18n('en'); owner.status=QLabel(owner)
    monkeypatch.setattr(sys,'excepthook',lambda kind,error,tb:errors.append(error))
    monkeypatch.setattr(obs,'read_key',lambda _:pytest.fail('Read vault after owner destruction'))
    def checking(): entered.set(); assert release.wait(4); return True
    dialog=obs.ObsReadyDialog(owner,running=checking); operation=dialog.operation
    dialog.show(); wait(qt,entered.is_set)
    owner.deleteLater(); QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert not shiboken6.isValid(dialog)
    release.set(); wait(qt,lambda:operation.reported and operation.active is None)
    assert errors==[]


def test_closing_failed_partial_run_retries_undo_on_fresh_connection(owner,qt,monkeypatch):
    server=FakeOBS(); connections=[]
    monkeypatch.setattr(obs,'read_key',lambda _: 'dummy')
    class Connection:
        def __init__(self): self.index=len(connections); connections.append(self)
        def request(self,kind,**data):
            if self.index==0 and (kind=='CreateInput' or (kind=='SetCurrentSceneCollection' and data.get('sceneCollectionName')=='Original')):
                raise obs.ObsError(key='error_lost')
            return server.request(kind,**data)
        def close(self): pass
    dialog=obs.ObsReadyDialog(owner,client_factory=lambda _:Connection(),running=lambda:True,resolver=lambda record:GAME if record['hwnd']==101 else OUTPUT)
    dialog.show(); wait(qt,lambda:dialog.run_button.isEnabled()); dialog.run_plan()
    wait(qt,lambda:not dialog.busy())
    assert dialog.session.changed and server.collection!='Original'
    close_dialog(qt,dialog)
    wait(qt,lambda:bool(owner.status.text()))
    assert len(connections)==2 and server.collection=='Original' and server.scene=='Original Scene'
    assert 'restored' in owner.status.text()


@pytest.mark.native_timing
def test_worker_retirement_stress_in_separate_process():
    result=subprocess.run([sys.executable,__file__,'--retirement-stress'],cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ,PYTHONFAULTHANDLER='1'),capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stdout+'\n'+result.stderr


class FakeOBS:
    def __init__(self, names=(), fail=None):
        self.names = ['Original', *names]; self.collection = 'Original'; self.scene = 'Original Scene'
        self.calls = []; self.fail = fail; self.closed = False; self.serial = 0;self.filters={}
        self.items={};self.transforms={};self.capture_sizes={obs.GAME_INPUT:(1280,720),obs.OUTPUT_INPUT:(1280,144)}
    def request(self, kind, **data):
        assert kind in obs.ALLOWED_REQUESTS
        self.calls.append((kind, data))
        if kind == self.fail: raise obs.ObsError('OBS rejected operation (code 500).')
        if kind == 'GetSceneCollectionList':
            return dict(sceneCollections=list(self.names), currentSceneCollectionName=self.collection)
        if kind == 'GetCurrentProgramScene': return dict(currentProgramSceneName=self.scene)
        if kind in ('GetStreamStatus', 'GetRecordStatus'): return dict(outputActive=False)
        if kind == 'GetVideoSettings': return dict(baseWidth=1920, baseHeight=1080)
        if kind == 'GetInputList': return dict(inputs=[dict(inputName=obs.GAME_INPUT,inputKind='window_capture')])
        if kind == 'GetInputSettings': return dict(inputKind='window_capture',inputSettings=obs.capture_settings(GAME))
        if kind == 'GetSourceActive': return dict(videoActive=True,videoShowing=True)
        if kind == 'GetSceneItemList': return dict(sceneItems=[dict(sourceName=obs.GAME_INPUT,sceneItemId=1)])
        if kind == 'GetSceneItemTransform':
            key=(data['sceneName'],data['sceneItemId']);name=self.items.get(key,obs.GAME_INPUT)
            size=self.capture_sizes.get(name,(1920,1080))
            return dict(sceneItemTransform=dict(self.transforms.get(key,{}),sourceWidth=size[0],sourceHeight=size[1]))
        if kind == 'GetSourceScreenshot':
            import base64,io
            from PIL import Image,ImageDraw
            image=Image.new('RGB',(160,90),'#123456');ImageDraw.Draw(image).rectangle((10,10,60,60),fill='white')
            data=io.BytesIO();image.save(data,format='PNG')
            return {'imageData':'data:image/png;base64,'+base64.b64encode(data.getvalue()).decode()}
        if kind == 'GetSourceFilterList':
            return {'filters':[dict(filterName=d['filterName'],filterKind=d['filterKind'],filterEnabled=True) for d in self.filters.get(self.collection,[]) if d['sourceName']==data['sourceName']]}
        if kind == 'GetSourceFilter':
            return next({'filterSettings':d['filterSettings']} for d in self.filters.get(self.collection,[]) if d['filterName']==data['filterName'])
        if kind == 'CreateSourceFilter':self.filters.setdefault(self.collection,[]).append(dict(data))
        if kind == 'CreateSceneCollection':
            assert data['sceneCollectionName'] not in self.names
            self.names.append(data['sceneCollectionName']); self.collection = data['sceneCollectionName']
        if kind == 'SetCurrentSceneCollection': self.collection = data['sceneCollectionName']
        if kind == 'SetCurrentProgramScene': self.scene = data['sceneName']
        if kind in ('CreateInput', 'CreateSceneItem'):
            self.serial += 1;self.items[(data['sceneName'],self.serial)]=data.get('inputName',data.get('sourceName'));return dict(sceneItemId=self.serial)
        if kind=='SetSceneItemTransform':self.transforms[(data['sceneName'],data['sceneItemId'])]=dict(data['sceneItemTransform'])
        return {}
    def close(self): self.closed = True


GAME = obs.CaptureTarget(101, 11, 'game.exe', 'private-game:class:game.exe', (10, 20, 1280, 720))
OUTPUT = obs.CaptureTarget(202, 22, 'DragonLens.exe', 'DragonLens Output:class:DragonLens.exe', (0, 0, 1280, 144))


def plan(latency=2000, name='DragonLens – Stream'):
    return dict(collection=name, latency=latency, width=1920, height=1080, output_rect=(0, 576, 1280, 144))


@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])


@pytest.fixture
def owner(manager, qt):
    manager.update({'selected_window': 'game', 'window_sources': {'game': dict(
        hwnd=101, pid=11, process='game.exe', title='private-game',
        regions=[dict(id='1', active=True, x=0., y=.8, w=1., h=.2)])}})
    class Owner(QWidget):
        def __init__(self):
            super().__init__(); self.settings = manager; self.output = QWidget(); self.opened = 0
            from dragonlens.i18n import I18n
            self.tr=I18n('en'); self.status=QLabel(self)
        def open_output(self): self.opened += 1; self.output.show()
    widget = Owner()
    yield widget
    widget.output.hide(); widget.hide(); widget.deleteLater()


def wait(qt, predicate, timeout=4000):
    import time
    deadline = time.monotonic() + timeout/1000
    while not predicate() and time.monotonic() < deadline: qt.processEvents(); QTest.qWait(5)
    assert predicate(), 'Qt worker did not finish'
    qt.processEvents()


def close_dialog(qt, dialog):
    wait(qt, lambda: not dialog.busy())
    dialog.reject(); wait(qt, lambda: not dialog.busy() and not dialog.isVisible() and dialog.operation.reported and dialog.operation.active is None)
    dialog.deleteLater(); qt.processEvents()


@pytest.fixture
def gui(monkeypatch, owner, qt):
    messages = []
    monkeypatch.setattr(obs, 'read_key', lambda target: 'test-credential')
    monkeypatch.setattr(obs, 'save_key', lambda *args: pytest.fail('Unexpected credential write'))
    monkeypatch.setattr(obs.QMessageBox, 'warning', lambda parent, title, text, *args:
                        messages.append(text) or QMessageBox.StandardButton.Cancel)
    client = FakeOBS()
    dialog = obs.ObsReadyDialog(owner, client_factory=lambda password: client,
        running=lambda: True, resolver=lambda record: GAME if record['hwnd'] == 101 else OUTPUT)
    dialog.show()
    yield dialog, client, messages
    close_dialog(qt, dialog)


def test_obs_not_running_retry_never_connects_until_running(monkeypatch, owner, qt):
    running = iter([False, True, True]); calls = []
    monkeypatch.setattr(obs, 'read_key', lambda _: 'test-credential')
    def connect(password): calls.append(1); return FakeOBS()
    dialog = obs.ObsReadyDialog(owner, client_factory=connect, running=lambda: next(running), resolver=lambda _: GAME)
    dialog.show()
    wait(qt,lambda:dialog.help_dialog is not None and dialog.help_dialog.isVisible())
    assert dialog.missing_box is not None and not calls
    assert obs.NOT_RUNNING in dialog.missing_box.findChild(QLabel).text()
    dialog.help_dialog.retry_button.click()
    wait(qt, lambda: dialog.run_button.isEnabled())
    assert calls == [1]
    close_dialog(qt, dialog)


def test_obs_not_running_cancel_has_no_websocket_or_vault_access(monkeypatch, owner, qt):
    monkeypatch.setattr(obs, 'read_key', lambda _: pytest.fail('Vault read without OBS'))
    dialog = obs.ObsReadyDialog(owner, client_factory=lambda _: pytest.fail('WebSocket called'), running=lambda: False)
    dialog.show(); wait(qt,lambda:dialog.help_dialog is not None and dialog.help_dialog.isVisible())
    assert dialog.missing_box.findChild(QLabel).text()==obs.NOT_RUNNING
    dialog.help_dialog.reject(); dialog.missing_box.cancel_button.click()
    wait(qt,lambda:not dialog.isVisible() and dialog.operation.reported)


def test_retry_stays_accessible_when_obs_is_still_missing(owner,qt,monkeypatch):
    states=iter([False,False,True,True]); connected=[]
    monkeypatch.setattr(obs,'read_key',lambda _: 'dummy')
    dialog=obs.ObsReadyDialog(owner,running=lambda:next(states),resolver=lambda _:GAME,
        client_factory=lambda _:connected.append(1) or FakeOBS())
    dialog.show(); wait(qt,lambda:dialog.help_dialog is not None and dialog.help_dialog.isVisible())
    previous=dialog.missing_box; dialog.help_dialog.retry_button.click()
    wait(qt,lambda:dialog.missing_box is not None and dialog.missing_box is not previous and dialog.help_dialog.isVisible())
    assert qt.activeModalWidget() is dialog.help_dialog and connected==[]
    dialog.help_dialog.retry_button.click(); wait(qt,lambda:dialog.run_button.isEnabled())
    assert connected==[1]; close_dialog(qt,dialog)


@pytest.mark.parametrize('error', [ConnectionRefusedError(10061, 'private-response'), obs.ObsError('OBS rejected the password (4009).')])
def test_connection_failure_shows_hint_and_never_secret(monkeypatch, owner, qt, error, caplog):
    messages = []
    monkeypatch.setattr(obs, 'read_key', lambda _: 'private-test-password')
    monkeypatch.setattr(obs.QMessageBox, 'warning', lambda p, t, text, *a: messages.append(text) or QMessageBox.StandardButton.Cancel)
    def failed(password): raise error
    dialog = obs.ObsReadyDialog(owner, client_factory=failed, running=lambda: True)
    dialog.show(); wait(qt, lambda: bool(messages))
    assert obs.SETUP_HINT in messages[0]
    assert dialog.help_dialog is None
    assert 'private-test-password' not in str(messages) + caplog.text
    assert 'private-response' not in str(messages) + caplog.text
    close_dialog(qt, dialog)


def test_password_prompt_persists_only_with_explicit_checkbox(monkeypatch, owner, qt):
    monkeypatch.setattr(obs, 'read_key', lambda _: '')
    saves = []; clients = []
    monkeypatch.setattr(obs, 'save_key', lambda secret, target: saves.append((secret, target)))
    checked = [False]
    def accept_password(dialog):
        from PySide6.QtWidgets import QLineEdit, QCheckBox
        dialog.findChild(QLineEdit).setText('dummy-obs-password')
        dialog.findChild(QCheckBox).setChecked(checked[0])
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog, 'exec', accept_password)
    for remember in (False, True):
        checked[0] = remember
        def connect(secret): clients.append(secret); return FakeOBS()
        dialog = obs.ObsReadyDialog(owner, client_factory=connect, running=lambda: True, resolver=lambda _: GAME)
        dialog.show(); wait(qt, lambda: dialog.run_button.isEnabled())
        assert dialog.secret == ''
        close_dialog(qt, dialog)
    assert clients == ['dummy-obs-password']*2 and saves == [('dummy-obs-password', obs.PASSWORD_TARGET)]


def test_plan_cancel_is_read_only_and_names_follow_radio(gui, qt, owner):
    dialog, client, _ = gui
    previous = owner.settings.path.read_bytes()
    wait(qt, lambda: dialog.run_button.isEnabled())
    assert dialog.plan['collection'] == 'DragonLens – Stream'
    dialog.recording.setChecked(True)
    assert dialog.plan['collection'] == 'DragonLens – Recording'
    assert obs.OUTPUT_WARNING in dialog.actions.toPlainText()
    assert obs.TITLE_WARNING in dialog.actions.toPlainText()
    assert 'ABOVE' in dialog.actions.toPlainText()
    assert all(kind.startswith('Get') for kind, _ in client.calls)
    assert dialog.help_dialog is None
    close_dialog(qt, dialog)
    assert owner.opened == 0 and client.closed
    assert owner.settings.path.read_bytes() == previous


@pytest.mark.parametrize('latency,delays', [(0, []), (2000, [500]*4), (1200, [500, 500, 200]), (5000, [500]*10)])
def test_confirmed_setup_filters_composition_and_undo(latency, delays):
    client = FakeOBS(); lines = []; session = obs.SetupSession(client, lines.append)
    session.execute(plan(latency), GAME, OUTPUT)
    filters = [d for k, d in client.calls if k == 'CreateSourceFilter']
    assert [d['filterSettings']['delay_ms'] for d in filters] == delays
    assert all(d['filterKind'] == 'gpu_delay' for d in filters)
    assert client.scene == obs.GAME_SCENE and client.collection == 'DragonLens – Stream'
    nested = [d for k,d in client.calls if k == 'CreateSceneItem']
    assert nested == [dict(sceneName=obs.GAME_SCENE, sourceName=obs.OVERLAY_SCENE, sceneItemEnabled=True)]
    transforms = [d['sceneItemTransform'] for k,d in client.calls if k == 'SetSceneItemTransform']
    assert transforms[1]['positionY'] == 864 and transforms[1]['scaleX']==transforms[1]['scaleY']==1.5
    assert OUTPUT.rect[3]*transforms[1]['scaleY']==216 and transforms[1]['boundsType']=='OBS_BOUNDS_NONE'
    session.undo()
    assert client.collection == 'Original' and client.scene == 'Original Scene'
    assert 'DragonLens – Stream' in client.names and not session.changed
    assert any('nothing deleted' in line for line in lines)
    assert not any('Remove' in k or 'Profile' in k or 'Service' in k or 'Directory' in k for k,_ in client.calls)


def test_existing_collection_is_suggested_never_overwritten(gui, qt):
    dialog, client, _ = gui
    client.names.extend(['DragonLens – Stream', 'DragonLens – Stream 2'])
    wait(qt, lambda: dialog.run_button.isEnabled())
    assert dialog.plan['collection'] == 'DragonLens – Stream 3'
    assert obs.collection_name('recording', ['dragonlens – recording']) == 'DragonLens – Recording 2'
    client.names.append(dialog.plan['collection'])
    session = obs.SetupSession(client)
    with pytest.raises(obs.ObsError, match='now taken'): session.execute(dialog.plan, GAME, OUTPUT)
    assert all(k.startswith('Get') for k,_ in client.calls)


@pytest.mark.parametrize('failed', ['CreateSceneCollection', 'CreateScene', 'CreateInput', 'CreateSourceFilter',
                                  'SetSceneItemTransform', 'SetSceneItemIndex', 'SetCurrentProgramScene'])
def test_partial_failure_restores_previous_selection_without_deleting(failed):
    client = FakeOBS(fail=failed); lines = []; session = obs.SetupSession(client, lines.append)
    # Fail only the first request of that kind, allowing restoration of the old scene.
    request = client.request
    def fail_once(kind, **data):
        try: return request(kind, **data)
        finally:
            if kind == failed: client.fail = None
    client.request = fail_once
    with pytest.raises(obs.ObsError): session.execute(plan(), GAME, OUTPUT)
    assert client.collection == 'Original' and client.scene == 'Original Scene'
    assert any(s.startswith('FAILED:') for s in lines)
    assert not any(k.startswith('Remove') for k,_ in client.calls)


def test_restore_failure_is_visible_and_can_be_retried():
    client = FakeOBS(); lines = []; session = obs.SetupSession(client, lines.append)
    session.execute(plan(), GAME, OUTPUT)
    client.fail = 'SetCurrentSceneCollection'
    with pytest.raises(obs.ObsError): session.undo()
    assert session.changed
    client.fail = None; session.undo()
    assert not session.changed and client.scene == 'Original Scene'


def test_active_recording_prevents_all_mutations():
    client = FakeOBS(); request = client.request
    client.request = lambda kind, **data: dict(outputActive=True) if kind == 'GetRecordStatus' else request(kind, **data)
    with pytest.raises(obs.ObsError, match='streaming or recording'): obs.SetupSession(client).execute(plan(), GAME, OUTPUT)
    assert all(kind.startswith('Get') for kind,_ in client.calls)


def test_gui_run_and_undo_stay_responsive(gui, qt, owner):
    dialog, client, _ = gui
    wait(qt, lambda: dialog.run_button.isEnabled())
    QTest.mouseClick(dialog.run_button, Qt.MouseButton.LeftButton)
    wait(qt, lambda: dialog.undo_button.isEnabled())
    assert owner.opened == 1 and client.collection == dialog.plan['collection']
    dialog.undo_button.click(); wait(qt, lambda: not dialog.busy())
    assert client.collection == 'Original' and 'restored' in dialog.status.text()


def test_changed_source_rejected_before_obs_mutation(gui, qt):
    dialog, client, _ = gui
    wait(qt, lambda: dialog.run_button.isEnabled())
    dialog.resolver = lambda _: obs.CaptureTarget(101, 11, 'game.exe', 'different:class:game.exe', GAME.rect)
    dialog.run_plan(); wait(qt, lambda: not dialog.busy())
    assert 'changed' in dialog.status.text()
    assert all(kind.startswith('Get') for kind,_ in client.calls)


def test_relative_output_bounds_and_fixed_canvas(owner):
    config = owner.settings.get()
    assert obs.output_rect(config, GAME) == (0, 576, 1280, 144)
    config['streamer']['output_size'] = '1080p'
    assert obs.output_rect(config, GAME) == (0, 0, 1280, 720)


def test_selected_hwnd_is_resolved_without_excluding_own_output(qt):
    from dragonlens.windows import process_name
    window = QWidget(); window.setWindowTitle('DragonLens OBS mock target : # unique')
    window.resize(640, 360); window.show(); qt.processEvents()
    try:
        record = dict(hwnd=int(window.winId()), pid=os.getpid(), process=process_name(os.getpid()))
        target = obs.resolve_target(record)
        assert target.hwnd == record['hwnd'] and '#3A' in target.selector and '#22' in target.selector
        with pytest.raises(obs.ObsError, match='different process'): obs.resolve_target(dict(record, pid=-1))
        window.hide(); qt.processEvents()
        with pytest.raises(obs.ObsError, match='unavailable'): obs.resolve_target(record)
    finally: window.hide(); window.deleteLater()


class FakeSocket:
    def __init__(self, wrong=False): self.sent = []; self.closed = False; self.wrong = wrong; self.count = 0
    def send(self, value): self.sent.append(json.loads(value))
    def recv_data(self):
        self.count += 1
        if self.count == 1: return 1, json.dumps(dict(op=0, d={'authentication':dict(salt='salt', challenge='challenge')}))
        if self.count == 2:
            if self.wrong: return 8, (4009).to_bytes(2, 'big') + b'private-server-reason'
            return 1, json.dumps(dict(op=2, d={}))
        request = self.sent[-1]['d']
        return 1, json.dumps(dict(op=7, d=dict(requestId=request['requestId'], requestStatus=dict(result=False, code=601,
            comment='private-server-response-with-password'))))
    def close(self, **kwargs): self.closed = True


def test_wire_handshake_and_server_error_redaction(caplog):
    wire = FakeSocket(); connects = []
    def connect(url, **options): connects.append((url, options)); return wire
    client = obs.ObsClient('private-test-password', connect=connect)
    assert connects[0][0] == 'ws://localhost:4455' and len(connects) == 1
    assert wire.sent[0]['op'] == 1 and 'authentication' in wire.sent[0]['d']
    with pytest.raises(obs.ObsError, match='code 601') as caught: client.request('GetSceneCollectionList')
    assert 'private' not in str(caught.value) + caplog.text
    with pytest.raises(obs.ObsError, match='not permitted'): client.request('GetStreamServiceSettings')
    assert len(wire.sent) == 2
    client.close(); assert wire.closed


def test_wrong_password_close_code_is_sanitized():
    wire = FakeSocket(wrong=True)
    with pytest.raises(obs.ObsError, match='4009') as caught: obs.ObsClient('private-test-password', connect=lambda *a, **k:wire)
    assert wire.closed and 'private' not in str(caught.value)


def test_capture_check_is_read_only_and_title_change_is_reported():
    client=FakeOBS()
    assert obs.check_capture(client,GAME)==obs.CAPTURE_OK
    changed=obs.CaptureTarget(GAME.hwnd,GAME.pid,GAME.process,'new-title:class:game.exe',GAME.rect)
    assert obs.check_capture(client,changed)==obs.CAPTURE_MISSING
    assert all(kind.startswith('Get') for kind,_ in client.calls)


@pytest.mark.parametrize('case',['missing_input','wrong_kind','inactive','zero_size','missing_item'])
def test_capture_check_reports_unavailable_source(case):
    client=FakeOBS(); original=client.request
    def read(kind,**data):
        result=original(kind,**data)
        if kind=='GetInputList' and case=='missing_input': return dict(inputs=[])
        if kind=='GetInputSettings' and case=='wrong_kind': return dict(inputKind='other')
        if kind=='GetSourceActive' and case=='inactive': return dict(videoActive=False,videoShowing=False)
        if kind=='GetSceneItemTransform' and case=='zero_size': return dict(sceneItemTransform=dict(sourceWidth=0,sourceHeight=0))
        if kind=='GetSceneItemList' and case=='missing_item': return dict(sceneItems=[])
        return result
    client.request=read
    assert obs.check_capture(client,GAME)==obs.CAPTURE_MISSING
    assert all(kind.startswith('Get') for kind,_ in client.calls)


def test_executable_priority_only_for_unambiguous_window():
    unique=obs.CaptureTarget(GAME.hwnd,GAME.pid,GAME.process,GAME.selector,GAME.rect,True)
    assert obs.capture_settings(unique)['priority']==2
    assert obs.capture_settings(GAME)['priority']==1


@pytest.mark.parametrize('title_changed',[False,True])
def test_check_capture_dialog_cannot_make_changes(monkeypatch,owner,qt,title_changed):
    monkeypatch.setattr(obs,'read_key',lambda _: 'dummy')
    client=FakeOBS()
    target=obs.CaptureTarget(GAME.hwnd,GAME.pid,GAME.process,'changed-title' if title_changed else GAME.selector,GAME.rect)
    dialog=obs.ObsReadyDialog(owner,client_factory=lambda _:client,running=lambda:True,resolver=lambda _:target,check_only=True)
    dialog.show(); wait(qt,lambda:dialog.status.text()==(obs.CAPTURE_MISSING if title_changed else obs.CAPTURE_OK))
    assert not dialog.run_button.isVisible() and not dialog.undo_button.isVisible()
    assert all(kind.startswith('Get') for kind,_ in client.calls) and not owner.opened
    close_dialog(qt,dialog)


def test_check_capture_missing_scene_is_recoverable():
    client=FakeOBS(); original=client.request
    def read(kind,**data):
        if kind=='GetSceneItemList': raise obs.ObsError('OBS resource not found (600).',code=600)
        return original(kind,**data)
    client.request=read
    assert obs.check_capture(client,GAME)==obs.CAPTURE_MISSING


def test_wire_timeout_does_not_expose_exception_payload():
    from websocket import WebSocketTimeoutException
    wire = FakeSocket(); client = obs.ObsClient('dummy', connect=lambda *a, **k:wire)
    def timeout(): raise WebSocketTimeoutException('private-error-payload')
    wire.recv_data = timeout
    with pytest.raises(obs.ObsError, match='timed out') as caught: client.request('GetSceneCollectionList')
    assert 'private' not in str(caught.value)
    client.close()


def test_ready_button_only_visible_in_streamer_and_no_background_obs(manager, qt, monkeypatch):
    from test_compact_ui import make_window
    monkeypatch.setattr(obs, 'obs_running', lambda: pytest.fail('OBS accessed without user action'))
    window = make_window(manager); window.show(); qt.processEvents()
    try:
        window.workspace.navigate(4)
        assert window.obs_ready_button.text() == window.tr('help.obs.ready.title') and not window.obs_ready_button.isEnabled()
        window.mode_tabs.setCurrentIndex(1); qt.processEvents()
        assert window.obs_ready_button.isVisible()
        window.fit_compact(); qt.processEvents()
        assert window.centralWidget().rect().contains(window.start.geometry())
        assert window.centralWidget().rect().contains(window.status.geometry())
        assert window.obs_ready_button.isEnabled()
    finally:
        window.timer.stop(); window.output_timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide(); window.output.hide()


if __name__=='__main__' and '--retirement-stress' in sys.argv:
    import threading,time
    from PySide6.QtCore import QCoreApplication,QEvent
    from dragonlens.settings import DEFAULTS
    from dragonlens.i18n import I18n
    app=QApplication([]); app.setQuitOnLastWindowClosed(False)
    owner=QWidget(); owner.settings=SimpleNamespace(get=lambda:dict(DEFAULTS)); owner.tr=I18n('en'); owner.status=QLabel(owner)
    for index in range(100):
        entered=threading.Event(); release=threading.Event()
        def checking(entered=entered,release=release): entered.set(); release.wait(3); return True
        dialog=obs.ObsReadyDialog(owner,running=checking); dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        operation=dialog.operation; dialog.show(); until=time.monotonic()+3
        while not entered.is_set() and time.monotonic()<until: app.processEvents()
        assert entered.is_set(); dialog.accept(); QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete); release.set()
        until=time.monotonic()+3
        while not operation.reported and time.monotonic()<until: app.processEvents()
        assert operation.reported
    until=time.monotonic()+5
    while obs._workers and time.monotonic()<until: app.processEvents(); time.sleep(.001)
    assert not obs._workers
    print('100 close/delete/worker-retirement cycles passed.',flush=True)


if __name__=='__main__' and '--close-crash-repro' in sys.argv:
    import faulthandler,threading,time
    from PySide6.QtCore import QCoreApplication,QEvent,qInstallMessageHandler
    from PySide6.QtWidgets import QLabel
    from dragonlens.settings import DEFAULTS
    from dragonlens.i18n import I18n
    faulthandler.enable()
    def qt_message(kind,context,message):
        sys.stderr.write(message+'\n'); sys.stderr.flush()
    qInstallMessageHandler(qt_message)
    app=QApplication([]); owner=QWidget(); owner.settings=SimpleNamespace(get=lambda:dict(DEFAULTS))
    owner.tr=I18n('en'); owner.status=QLabel(owner)
    entered=threading.Event(); release=threading.Event()
    obs.read_key=lambda _: 'dummy'
    def checking(): entered.set(); release.wait(3); return True
    dialog=obs.ObsReadyDialog(owner,running=checking)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.show()
    deadline=time.monotonic()+3
    while not entered.is_set() and time.monotonic()<deadline: app.processEvents()
    assert entered.is_set()
    threading.Timer(.1,release.set).start()
    dialog.accept()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    deadline=time.monotonic()+4
    while time.monotonic()<deadline and not owner.status.text(): app.processEvents(); time.sleep(.005)
    assert owner.status.text(), 'No final cancellation result was delivered to the owner'
    print('Close while preflight is running: clean exit; owner received result.',flush=True)
