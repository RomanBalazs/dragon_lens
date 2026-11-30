import copy
import hashlib
import json
import logging
from pathlib import Path
import pytest
import requests
from dragonlens.monitors import Monitor,pixel_rect,relative_rect
from dragonlens.providers import PROVIDERS,PRESETS,badge,label,available
from dragonlens.translation_errors import ErrorLimiter,TranslationError,sanitize
from dragonlens.translation_router import TranslationRouter
from dragonlens.settings import Settings
from dragonlens.region_editor import beside_rect,intersects


def test_region_limit_is_per_monitor_and_deletion_reuses_id(manager):
    manager.remember_monitors([Monitor('a','A','A',(0,0,1920,1080)),Monitor('b','B','B',(-1000,0,1000,800))])
    for mid in ('a','b'):
        assert [manager.add_region(mid) for _ in range(3)]==['1','2','3']
        with pytest.raises(ValueError): manager.add_region(mid)
    manager.change_region('a','2',delete=True); assert manager.add_region('a')=='2'
    manager.remember_monitors([])
    manager.save()
    assert len(Settings(manager.home).get()['monitors']['b']['regions'])==3


def test_relative_region_resizes_and_supports_negative_monitor_coordinates():
    r={'x':.1,'y':.8,'w':.8,'h':.2}
    assert pixel_rect(r,(0,0,1920,1080))==(192,864,1536,216)
    assert pixel_rect(r,(-2560,0,2560,1440))==(-2304,1152,2048,288)
    assert relative_rect((-2304,1152,2048,288),(-2560,0,2560,1440))==pytest.approx(r)


def test_beside_mode_never_covers_any_sampling_region():
    rois=[(0,800,1000,200),(0,0,1000,200),(0,300,1000,200)]
    result=beside_rect(rois[0],(0,0,1000,1000),rois)
    assert result and not any(intersects(result,r) for r in rois)
    assert beside_rect((0,0,100,100),(0,0,100,100),[(0,0,100,100)]) is None


@pytest.mark.parametrize('preset',list(PRESETS))
def test_provider_labels_for_every_preset(manager,preset):
    p=manager.get()['providers']; p['llm_preset']=preset
    assert len(PROVIDERS)==5 and badge('google',p)==('free','warning','slow')
    assert badge('llm',p)==(PRESETS[preset][3],)
    from dragonlens.i18n import I18n
    assert '[' in label('llm',p,I18n('hu'))


def test_keyless_selection_explains_without_network_or_plaintext(manager,monkeypatch):
    from dragonlens import credentials
    monkeypatch.setattr(credentials,'read_key',lambda target:None)
    assert not available('deepl',manager.get()['providers'])
    assert available('google',manager.get()['providers'])
    assert available('llm',{**manager.get()['providers'],'llm_preset':'ollama'})
    from dragonlens.i18n import I18n
    assert 'Beállítások' in I18n('hu')('key_required')
    assert 'nem hivatalos' in I18n('hu')('google_warning')
    assert 'key_required' not in manager.path.read_text(encoding='utf-8')


@pytest.mark.parametrize('status',[429,403,500])
def test_http_error_is_sanitized_and_logged_once_per_minute(status,caplog):
    response=requests.Response(); response.status_code=status
    error=sanitize(requests.HTTPError('secret-must-not-appear',response=response),'google','JSON')
    clock=[0]; limiter=ErrorLimiter(lambda:clock[0])
    with caplog.at_level(logging.WARNING):
        for _ in range(12): limiter.report(error)
        assert len(caplog.records)==1 and str(status) in caplog.text
        assert 'secret-must-not-appear' not in caplog.text
        clock[0]=61; assert limiter.report(error)==(13,True)
        assert len(caplog.records)==2 and '13' in caplog.text


def test_dev_mode_closed_for_frozen_user_build(monkeypatch):
    import dragonlens.mode as m
    monkeypatch.setattr(m.sys,'frozen',True,raising=False); monkeypatch.setattr(m,'DEV_BUILD',False); monkeypatch.setenv('DRAGONLENS_DEV','1')
    assert not m.dev_enabled()
    monkeypatch.setattr(m,'DEV_BUILD',True); assert m.dev_enabled()
    monkeypatch.setattr(m.sys,'frozen',False); assert m.dev_enabled()


def test_update_hash_rejects_corruption_and_semver(tmp_path):
    from dragonlens.updates import verify_checksum,semver
    path=tmp_path/'DragonLens.zip'; path.write_bytes(b'valid')
    sums=hashlib.sha256(b'valid').hexdigest()+'  DragonLens.zip'
    assert verify_checksum(path,sums)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError,match='SHA256'): verify_checksum(path,sums)
    assert semver('2.1.0')>semver('2.1.0-rc.1')>semver('2.1.0-beta.2')
    assert semver('v2.10.0')>semver('2.9.9')


def test_settings_never_accept_secret_fields_or_url_credentials(manager):
    for patch in ({'providers':{'api_key':'secret'}},{'providers':{'llm_url':'https://user:password@example.com/v1'}}, # pragma: allowlist secret -- invalid URL fixture
                  {'providers':{'llm_url':'https://example.com/v1?key=secret'}},{'clear_after_sec':3}):
        with pytest.raises(ValueError): manager.update(patch)
    assert 'clear_after_sec' not in manager.get()


@pytest.fixture
def qt():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_style_save_and_cancel_restore_actual_settings(manager,qt):
    manager.update({'capture_mode':'monitor'})
    from dragonlens.dialogs import StyleDialog
    from dragonlens.i18n import I18n
    old=manager.get()['overlay']; dialog=StyleDialog(manager,I18n('hu'))
    dialog.change(font_size_px=54,mode='beside',italic=True)
    assert manager.get()['overlay']['mode']=='beside'
    dialog.reject(); assert manager.get()['overlay']==old
    dialog=StyleDialog(manager,I18n('hu')); dialog.change(font_size_px=52); dialog.accept()
    manager.save()
    assert Settings(manager.home).get()['overlay']['font_size_px']==52


def test_capture_guard_restores_on_read_failure_and_never_accepts_cached_frame(qt,monkeypatch):
    from dragonlens import capture_guard as module
    guard=module.CaptureGuard({}); calls=[]
    monkeypatch.setattr(guard,'handshake',lambda ids,hide:calls.append(hide) or ids)
    monkeypatch.setattr(module,'compositor_flush',lambda:None)
    class Camera:
        def discard(self): calls.append('discard')
        def grab(self,**kw): assert kw['fresh']; return None
    with pytest.raises(TimeoutError): guard.capture(Camera(),['one'])
    assert calls==['discard',True,False]


def test_overlay_feedback_detects_hungarian_but_accepts_original_english():
    from dragonlens.feedback import looks_like_overlay
    english='We need to find a way out of here.'; hungarian='Meg kell találnunk a kiutat innen.'
    assert looks_like_overlay(hungarian,hungarian,english)
    assert not looks_like_overlay(english,hungarian,english)
    assert not looks_like_overlay(english,english,english)


def test_monitor_resolution_change_persists_without_losing_regions(manager):
    manager.remember_monitors([Monitor('a','A','A',(0,0,1920,1080))]); manager.add_region('a')
    manager.remember_monitors([Monitor('a','A','A',(0,0,2560,1440))])
    manager.save()
    saved=Settings(manager.home).get()['monitors']['a']
    assert saved['rect']==[0,0,2560,1440] and len(saved['regions'])==1


def test_failed_overlay_hide_is_not_treated_as_a_clean_frame(qt):
    from dragonlens.capture_guard import CaptureGuard
    calls=[]
    class Overlay:
        def isVisible(self): return True
        def capture_hidden(self,hide):
            calls.append(hide)
            if hide: raise OSError('alpha failed')
    guard=CaptureGuard({'one':Overlay()})
    with pytest.raises(RuntimeError,match='alpha update'): guard.handshake(['one'],True)
    guard.handshake(['one'],False); assert calls==[True,False]


def test_guard_failure_warns_without_changing_cover_mode(manager):
    from types import SimpleNamespace
    from dragonlens.desktop_ui import MainWindow
    state={}; owner=SimpleNamespace(settings=manager,runtime=SimpleNamespace(update=lambda **kw:state.update(kw)))
    MainWindow.guard_failed(owner,'capture_guard_failed')
    assert manager.get()['overlay']['mode']=='cover' and state['warning']=='capture_guard_failed'


@pytest.mark.parametrize('dev',[False,True])
def test_settings_updates_section_is_dev_only_and_language_is_immediate(manager,qt,monkeypatch,dev):
    from types import SimpleNamespace
    import threading
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget,QGroupBox
    from dragonlens.dialogs import SettingsDialog
    from dragonlens.i18n import I18n
    from dragonlens import mode,dialogs
    monkeypatch.setattr(mode,'dev_enabled',lambda:dev)
    monkeypatch.setattr(dialogs,'read_key',lambda target:None)
    owner=QWidget(); owner.tail=SimpleNamespace(snapshot=lambda:[]); owner.refresh_labels=lambda:None
    owner.rebuild=lambda:None; owner.check_updates=lambda:None
    owner.error_text=lambda e:e.safe_message
    runtime=SimpleNamespace(clear_cache_event=threading.Event())
    dialog=SettingsDialog(manager,I18n('hu'),runtime,owner)
    assert (dialog.tr('updates') in [w.title() for w in dialog.findChildren(QGroupBox)])==dev
    dialog.language('ar'); assert dialog.layoutDirection()==Qt.LayoutDirection.RightToLeft
    assert manager.get()['ui_language']=='ar'
    dialog.language('en'); assert dialog.layoutDirection()==Qt.LayoutDirection.LeftToRight
    monkeypatch.setattr(dialogs,'ask_unsaved',lambda *a:'discard')
    dialog.close()
