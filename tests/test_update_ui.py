"""Production updater controls: no real HTTP, credentials or OBS."""
import json,threading,time
from pathlib import Path
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from test_compact_ui import make_window
from test_streamer_246 import qt,dispose
from dragonlens.i18n import I18n
from dragonlens.release_config import VERSION,CHANNEL

@pytest.mark.parametrize('language',['hu','en','zh','es','fr','de','pt','ru','ja','ar','hi'])
def test_all_update_labels_are_localized_and_no_hidden_startup_request(manager,qt,language):
    manager.update({'ui_language':language});w=make_window(manager)
    try:
        en=I18n('en');keys=[k for k in en.english if k.startswith('release.')]
        assert len(keys)>=35 and all(k in w.tr.values and w.tr(k,version='x',channel='beta',current='x',new='y',size='1',code='500')!=k for k in keys)
        w.workspace.navigate(5);QTest.qWait(20)
        c=w.production_updates;p=c.panel
        assert VERSION=='2.5.0-beta' and CHANNEL=='beta'
        assert p.auto.isChecked() and p.channel.currentData()=='beta'
        assert p.notes.isReadOnly() and not c.working and not c.service.loaded
        assert not c.service.path.exists()
    finally:dispose(w)

def test_manual_check_is_async_single_flight_and_ui_remains_responsive(manager,qt):
    w=make_window(manager);entered=threading.Event();release=threading.Event();threads=[];ticks=[]
    def check(**kw):
        threads.append(threading.get_ident());assert kw['manual'] is True
        entered.set();assert release.wait(3);return dict(status='no_update')
    w.production_updates.service.check=check
    try:
        w.production_updates.panel.check.click();assert entered.wait(2)
        QTimer.singleShot(0,lambda:ticks.append(1));QTest.qWait(30);assert ticks
        w.production_updates.check();assert w.production_updates.status=='check_busy'
        release.set();deadline=time.monotonic()+3
        while w.production_updates.working and time.monotonic()<deadline:QTest.qWait(10)
        assert not w.production_updates.working and threads==[threads[0]] and threads[0]!=threading.get_ident()
    finally:release.set();w.production_updates.shutdown();dispose(w)

def test_active_translation_and_download_cancel_make_no_request(manager,qt,monkeypatch):
    w=make_window(manager);c=w.production_updates;calls=[]
    c.service.check=lambda **kw:calls.append(kw) or dict(status='no_update')
    try:
        w.runtime.snapshot()['running']=True;c.check();assert not calls and c.status=='session_busy'
        w.runtime.snapshot()['running']=False;c.release=dict(version='2.5.1-beta',zip=dict(size=100))
        monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:QMessageBox.StandardButton.Cancel)
        c.confirm_download();assert not c.working and not (manager.home/'.runtime/updates').exists()
        c.finished(('check',dict(status='available',release=dict(version='2.5.1-beta',notes='<script>alert(1)</script>'))))
        assert c.panel.notes.toPlainText()=='<script>alert(1)</script>'
    finally:c.shutdown();dispose(w)
