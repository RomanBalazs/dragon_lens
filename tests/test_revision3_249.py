"""Revision3 warning guidance and approved icon; existing editor gates retained."""
import hashlib
from types import SimpleNamespace
import pytest
from PIL import Image
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QLabel,QPushButton
from dragonlens.paths import ASSETS
from dragonlens.windows import Window
from dragonlens import desktop_ui as ui,workspace_ui as presentation
from test_compact_ui import make_window
from test_streamer_246 import qt,dispose

LANGUAGES=('hu','en','zh','es','fr','de','pt','ru','ja','ar','hi')


@pytest.mark.parametrize('language',LANGUAGES)
def test_localized_warning_cards_precede_interaction_and_monitor_has_no_foreground_rule(manager,qt,language):
    manager.update({'ui_language':language});w=make_window(manager);w.show();qt.processEvents();w.timer.stop()
    try:
        for mode in (0,1):
            w.mode_tabs.setCurrentIndex(mode);w.workspace.navigate(0);qt.processEvents()
            assert w.workspace.home_warning.isVisible()
            assert w.workspace.home_warning.objectName()=='WarningCard'
            assert any(x.text()==w.tr('workspace.advisory_body') and x.wordWrap() for x in w.workspace.home_warning.findChildren(QLabel))
            w.workspace.navigate(1);qt.processEvents()
            assert w.workspace.foreground_warning.isVisible() and w.workspace.foreground_detail.isHidden()
            assert any(x.text()==w.tr('workspace.foreground_title') for x in w.workspace.foreground_warning.findChildren(QLabel))
            assert any(x.text()==w.tr('workspace.foreground_body') and x.wordWrap() for x in w.workspace.foreground_warning.findChildren(QLabel))
            # Pixels from the actual native widget, not merely CSS text.
            image=w.workspace.foreground_warning.grab().toImage()
            p=image.pixelColor(round(10*image.devicePixelRatio()),round(image.height()/2))
            assert p.red()>p.blue()*1.3 and p.red()>p.green()*1.3
        manager.update({'capture_mode':'monitor'});w.workspace.refresh(w.runtime.snapshot(),manager.get())
        assert not w.workspace.foreground_warning.isVisible()
    finally:dispose(w)


@pytest.mark.parametrize('mode',['user','streamer'])
@pytest.mark.parametrize('entry',['add_button','edit_button','card_edit','hotkey'])
def test_nonforeground_attempt_warns_but_preserves_existing_snapshot_entry(manager,qt,monkeypatch,mode,entry):
    monkeypatch.setattr(ui,'probe',lambda record:'' if record else 'no_source')
    sid=manager.select_window(Window(9,'Owned fixture','fixture.exe',1,(0,0,800,600)));manager.add_source_region()
    manager.update({'ui':{'mode':mode}});w=make_window(manager);w.fill_regions();w.show();w.timer.stop();w.workspace.navigate(1);qt.processEvents()
    calls=[];observed=[];monkeypatch.setattr(presentation,'source_is_foreground',lambda hwnd:observed.append(hwnd) or False)
    monkeypatch.setattr(w.source_snapshot,'request',lambda record:calls.append(record['hwnd']))
    before=manager.get()['window_sources'];route=w.routing_generation
    try:
        if entry=='add_button':w.add.click()
        elif entry=='edit_button':w.edit.click()
        elif entry=='card_edit':
            card=w.regions.itemWidget(w.regions.item(0));next(b for b in card.findChildren(QPushButton) if b.property('region_action')=='edit_region').click()
        else:w.hotkey.callback()
        qt.processEvents()
        assert calls==[9] and observed==[9]  # Guidance must not become a new gate.
        assert w.workspace.foreground_detail.isVisible()
        action=w.tr('add' if entry=='add_button' else 'edit_region')
        assert w.workspace.foreground_detail.text()==w.tr('workspace.foreground_attempt',action=action)
        assert manager.get()['window_sources']==before and w.routing_generation==route
        monkeypatch.setattr(presentation,'source_is_foreground',lambda hwnd:True)
        w.edit_region();assert calls==[9,9] and w.workspace.foreground_detail.isHidden()
    finally:dispose(w)


def test_monitor_editor_paths_never_query_or_require_foreground(manager,qt,monkeypatch):
    c=manager.get();c.update(capture_mode='monitor',selected_monitor='owned',monitors={'owned':dict(name='Owned',device='fixture',rect=[0,0,800,600],regions=[dict(id='1',active=True,x=0.,y=.8,w=1.,h=.2)])});manager.update(c)
    w=make_window(manager);w.runtime.snapshot()['monitors']=[SimpleNamespace(id='owned',rect=(0,0,800,600))];w.fill_regions()
    monkeypatch.setattr(presentation,'source_is_foreground',lambda _:pytest.fail('Monitor mode queried foreground'))
    calls=[];monkeypatch.setattr(w,'open_editor',lambda adding,*a:calls.append(adding))
    try:
        w.add_region();w.edit_region();w.hotkey.callback()
        assert calls==[True,False,False]
    finally:dispose(w)


def test_invalid_window_keeps_original_gate_and_error(manager,qt,monkeypatch):
    w=make_window(manager);requests=[];monkeypatch.setattr(w.source_snapshot,'request',lambda *a:requests.append(a))
    monkeypatch.setattr(presentation,'source_is_foreground',lambda _:pytest.fail('Invalid source was observed'))
    try:
        w.add_region();w.edit_region()
        assert requests==[] and w.mode_notice==w.gate_text('no_source')
    finally:dispose(w)


def test_approved_original_icon_bytes_and_all_windows_sizes():
    assert hashlib.sha256((ASSETS/'dragonlens.ico').read_bytes()).hexdigest()=='acefdcd154abff46b69d9b3af3be95495e79b2d132a5fa81db069d665a5fd1c1'
    assert hashlib.sha256((ASSETS/'avatar.png').read_bytes()).hexdigest()=='dce10f9492f035d1c569ad7fa14a5e97e9d0bf03ada20cc9713a2efd4900e68b'
    assert Image.open(ASSETS/'dragonlens.ico').ico.sizes()=={(n,n) for n in (16,24,32,48,64,128,256)}


@pytest.mark.parametrize('size',[16,24,32,48,64,128,256])
def test_native_window_and_branding_load_approved_icon(manager,qt,size):
    w=make_window(manager)
    try:
        actual=w.windowIcon().pixmap(QSize(size,size)).toImage()
        approved=QIcon(str(ASSETS/'dragonlens.ico')).pixmap(QSize(size,size)).toImage()
        assert not actual.isNull() and actual==approved
        assert not w.workspace.nav_brand.pixmap().isNull() and not w.workspace.about_brand.pixmap().isNull()
    finally:dispose(w)
