"""Six native pages retain one runtime and existing save/region controllers."""
import json
from pathlib import Path
import pytest
from PySide6.QtCore import Qt,QPoint
from PySide6.QtWidgets import QPushButton,QLabel
from PySide6.QtTest import QTest
from test_compact_ui import make_window
from test_streamer_246 import qt,dispose
from dragonlens.i18n import I18n
from dragonlens.support import SupportDialog
from dragonlens.workspace_ui import WEBSITE,PAGES
from dragonlens import obs_ready as obs


def test_navigation_is_presentation_only_and_footer_is_persistent(manager,qt,monkeypatch):
    monkeypatch.setattr(obs,'obs_running',lambda:pytest.fail('Unexpected OBS access'))
    w=make_window(manager);w.show();qt.processEvents();w.tick()
    try:
        runtime=w.runtime;route=w.routing_generation;before=manager.get()
        for mode in (0,1):
            w.mode_tabs.setCurrentIndex(mode);route=w.routing_generation;before=manager.get()
            for i,b in enumerate(w.workspace.nav_buttons):
                b.click();qt.processEvents()
                assert w.workspace.stack.currentIndex()==i and b.isChecked()
                assert w.runtime is runtime and w.routing_generation==route and manager.get()==before
                assert w.start.isVisible() and w.save_button.isVisible() and w.status.isVisible()
        assert not w.platform.isVisible() and not w.capture_mode.isVisible()
        assert w.capture_source_label.text()==w.tr('workspace.source_window')
        w.workspace.navigate(4);assert w.obs_ready_button.isVisible() and w.obs_ready_button.isEnabled()
        w.mode_tabs.setCurrentIndex(0);assert not w.obs_ready_button.isEnabled()
        w.workspace.navigate(0)
        assert any(x.text()==w.tr('workspace.advisory_body') and x.isVisible() for x in w.workspace.findChildren(QLabel))
    finally:dispose(w)


@pytest.mark.parametrize('count',[0,1,2,3])
def test_region_cards_use_saved_geometry_and_existing_delete_undo(manager,qt,monkeypatch,count):
    c=manager.get();c['capture_mode']='monitor';c['selected_monitor']='owned'
    regions=[dict(id=str(i+1),active=True,x=.1,y=.8,w=.8,h=.2) for i in range(count)]
    c['monitors']={'owned':dict(name='Synthetic',device='owned-interface',rect=[-1366,0,1366,768],regions=regions)};manager.update(c)
    w=make_window(manager)
    try:
        w.runtime.snapshot()['monitors']=[__import__('types').SimpleNamespace(id='owned',rect=(-1366,0,1366,768))]
        w.fill_regions();w.workspace.decorate_regions(regions,(-1366,0,1366,768));w.workspace.navigate(1)
        assert w.regions.count()==count
        if count==3:assert not w.add.isEnabled() and w.add.toolTip()
        if count:
            widget=w.regions.itemWidget(w.regions.item(0));assert widget
            assert any('1093' in x.text() for x in widget.findChildren(QLabel))
            checkbox=widget.findChildren(__import__('dragonlens.theme',fromlist=['ReadableCheckBox']).ReadableCheckBox)[0]
            checkbox.setChecked(False);assert not w.selected_regions(manager.get())[1][0]['active']
            buttons=widget.findChildren(QPushButton);next(b for b in buttons if b.text()==w.tr('delete')).click()
            assert w.regions.count()==count-1
            w.undo_delete();assert w.regions.count()==count and w.selected_regions(manager.get())[1][0]['id']=='1'
    finally:dispose(w)


@pytest.mark.parametrize('language',['hu','en','ar'])
def test_revolut_is_local_selectable_unchanged_asset_and_closes(qt,monkeypatch,language):
    from dragonlens import support
    monkeypatch.setattr(support.QDesktopServices,'openUrl',lambda _:pytest.fail('Support must not browse'))
    d=SupportDialog(I18n(language));d.show();qt.processEvents()
    try:
        assert d.windowTitle()==I18n(language)('support.revolut_title')
        assert d.link.text()=='https://revolut.me/balzstl0y'
        assert d.link.textInteractionFlags()&Qt.TextInteractionFlag.TextSelectableByKeyboard
        assert not d.original.isNull() and d.qr.width()==d.qr.height() and d.qr.width()>=300
        assert d.layoutDirection()==(Qt.LayoutDirection.RightToLeft if language=='ar' else Qt.LayoutDirection.LeftToRight)
        QTest.keyClick(d,Qt.Key.Key_Escape);assert not d.isVisible()
        d.show();next(b for b in d.findChildren(QPushButton)).click();assert not d.isVisible()
    finally:d.hide();d.deleteLater()


def test_website_and_confirmed_repository_links_open_only_on_click(manager,qt,monkeypatch):
    from dragonlens import workspace_ui
    calls=[];monkeypatch.setattr(workspace_ui.QDesktopServices,'openUrl',lambda u:calls.append(u.toString()))
    w=make_window(manager)
    try:
        w.workspace.navigate(5);assert calls==[] and w.workspace.github.isEnabled()
        from dragonlens.release_config import REPOSITORY_URL,RELEASES_URL,PROFILE_URL
        assert w.workspace.github.toolTip()==REPOSITORY_URL
        w.workspace.website.click();assert calls==[WEBSITE] and WEBSITE=='https://dragon989.hu/'
        w.workspace.github.click();w.workspace.releases.click();w.workspace.profile.click()
        assert calls==[WEBSITE,REPOSITORY_URL,RELEASES_URL,PROFILE_URL]
    finally:dispose(w)


def test_all_eleven_locales_have_every_new_key_and_no_mockup_domains():
    folder=Path(__file__).resolve().parents[1]/'dragonlens/locales'
    files=list(folder.glob('*.json'));assert len(files)==11
    keys={k for k in json.loads((folder/'en.json').read_text(encoding='utf-8')) if k.startswith('workspace.') or k=='support.revolut_title'}
    for file in files:
        d=json.loads(file.read_text(encoding='utf-8'));assert keys<=d.keys()
        assert all(d[k].strip() and d[k]!=k for k in keys)
        assert all('workspace.'+p in d for p in PAGES)


@pytest.mark.parametrize('language',['hu','en','zh','es','fr','de','pt','ru','ja','ar','hi'])
def test_localized_navigation_and_advisory_render_in_both_modes(manager,qt,language):
    manager.update({'ui_language':language});w=make_window(manager);w.show();qt.processEvents()
    try:
        for mode in (0,1):
            w.mode_tabs.setCurrentIndex(mode);w.workspace.navigate(0);qt.processEvents()
            assert [b.accessibleName() for b in w.workspace.nav_buttons]==[w.tr('workspace.'+p) for p in PAGES]
            assert any(x.text()==w.tr('workspace.advisory_body') and x.isVisible() for x in w.workspace.findChildren(QLabel))
        assert w.layoutDirection()==(Qt.LayoutDirection.RightToLeft if language=='ar' else Qt.LayoutDirection.LeftToRight)
    finally:dispose(w)


def test_capture_and_profile_relocation_preserves_saved_monitor_and_discard(manager,qt,monkeypatch):
    from dragonlens import dialogs
    c=manager.get();c['capture_mode']='monitor';c['platform_profile']='playstation'
    c['selected_monitor']='owned';c['monitors']={'owned':dict(name='Synthetic',device='owned-interface',rect=[0,0,1366,768],regions=[dict(id='1',active=True,x=.2,y=.8,w=.6,h=.1)])}
    manager.update(c);manager.save();w=make_window(manager);w.runtime.clear_cache_event=__import__('threading').Event()
    original=manager.path.read_bytes();d=dialogs.SettingsDialog(manager,w.tr,w.runtime,w)
    try:
        assert d.capture_choice.currentData()=='monitor' and d.platform_choice.currentData()=='playstation'
        d.platform_choice.setCurrentIndex(d.platform_choice.findData('xbox'))
        d.capture_choice.setCurrentIndex(d.capture_choice.findData('window'))
        assert manager.get()['monitors']['owned']['regions']==c['monitors']['owned']['regions']
        assert manager.path.read_bytes()==original
        monkeypatch.setattr(dialogs,'ask_unsaved',lambda *a:'discard');d.reject()
        assert manager.get()['capture_mode']=='monitor' and manager.get()['platform_profile']=='playstation'
        assert manager.get()['monitors']['owned']['regions']==c['monitors']['owned']['regions']
    finally:d.hide();d.deleteLater();dispose(w)


def test_rebuild_retires_old_presentation_on_gui_thread_without_replacing_runtime(manager,qt):
    from PySide6.QtCore import QCoreApplication,QEvent
    from shiboken6 import isValid
    w=make_window(manager);runtime=w.runtime
    try:
        for _ in range(8):
            previous=w.workspace;output=w.output;w.rebuild()
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);qt.processEvents()
            assert not isValid(previous) and w.runtime is runtime and w.output is output
            assert len(w.workspace.pages)==6 and w.workspace.owner is w
    finally:dispose(w)


def test_transform_402_diagnostics_are_allowlisted_and_keep_exact_zero(caplog):
    data=dict(sceneName='private-title',sceneItemId=77,sceneItemTransform=dict(positionX=0,positionY=30,boundsWidth=0,boundsHeight=0,boundsType='OBS_BOUNDS_NONE',secret='private-key',scaleX=float('nan')))
    class Wire:
        def send(self,message):self.sent=json.loads(message)
    client=obs.ObsClient.__new__(obs.ObsClient);client.ws=Wire()
    client._receive=lambda:dict(op=7,d=dict(requestId=client.ws.sent['d']['requestId'],requestStatus=dict(result=False,code=402,comment='Field `boundsWidth` rejected private-title private-key')))
    with pytest.raises(obs.ObsError) as caught:client.request('SetSceneItemTransform',**data)
    diag=caught.value.geometry
    assert diag['code']==402 and diag['fields']==['boundsWidth'] and diag['transform']['boundsWidth']==0
    assert 'scaleX' not in diag['transform'] and diag['transform']['boundsType']=='OBS_BOUNDS_NONE'
    assert all(value not in caplog.text+str(caught.value)+json.dumps(diag) for value in ('private-title','private-key','secret'))


@pytest.mark.parametrize('width,height',[(1100,650),(880,570),(850,460),(640,400)])
def test_compact_pages_keep_essential_footer_in_bounds(manager,qt,width,height):
    w=make_window(manager);w.show();qt.processEvents();w.resize(width,height);qt.processEvents()
    try:
        for i in range(6):
            w.workspace.navigate(i);qt.processEvents()
            assert w.workspace.rect().contains(w.status.mapTo(w.workspace,w.status.rect().bottomRight()))
            assert w.start.isVisible() and w.save_button.isVisible()
            page=w.workspace.pages[i];assert not page.horizontalScrollBar().isVisible()
            assert page.widget().width()<=page.viewport().width()
    finally:dispose(w)
