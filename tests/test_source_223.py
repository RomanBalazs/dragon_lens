import time,threading,json
from types import SimpleNamespace
import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from dragonlens.source_state import evaluate,Snapshot
from dragonlens.windows import Window,selected_window
from dragonlens.settings import Settings

@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])

def test_gate_is_start_independent_and_reports_all_causes():
    record={'hwnd':9,'pid':1}
    assert evaluate(record,'',0,False)['add']==[]
    assert evaluate(None,'no_source',0,False)['add']==['no_source']
    for reason in ('hwnd_missing','window_minimized','window_hidden'):
        assert reason in evaluate(record,reason,0,True)['edit']
    assert evaluate(record,'',3,True)['add']==['region_limit_reached']
    assert evaluate(record,'',0,False,'TIMEOUT')['add']==['no_frame_yet']
    assert evaluate(record,'',1,True,'0x80070005')['edit']==['capture_error']

def test_hwnd_survives_title_resize_but_never_changes_window(manager):
    w=Window(9,'private title A','fixture.exe',5,(0,0,900,600)); sid=manager.select_window(w); manager.add_source_region()
    before=manager.get()['window_sources'][sid]['regions']
    changed=Window(9,'private title B','fixture.exe',5,(10,20,1400,800))
    assert selected_window(manager.get()['window_sources'][sid],[changed])==changed
    assert manager.select_window(changed)==sid
    assert manager.get()['window_sources'][sid]['regions']==before
    assert selected_window(manager.get()['window_sources'][sid],[Window(19,changed.title,'fixture.exe',5,changed.rect)]) is None
    assert selected_window(manager.get()['window_sources'][sid],[Window(9,changed.title,'fixture.exe',6,changed.rect)]) is None

def test_snapshot_timeout_and_no_start_dependency(qt,monkeypatch):
    import dragonlens.source_state as source
    monkeypatch.setattr(source,'probe',lambda _: '')
    closed=[]
    class Empty:
        error=''
        def __init__(self,*a): pass
        def start(self): pass
        def latest(self): return None,0,0
        def close(self): closed.append(True)
    snapshot=Snapshot(factory=Empty); results=[]; snapshot.finished.connect(results.append)
    snapshot.request({'hwnd':9,'pid':1},timeout=.08)
    for _ in range(30):
        if results: break
        QTest.qWait(10)
    assert results and results[0][-1]=='TIMEOUT' and not snapshot.loading
    QTest.qWait(30); assert closed

def test_stopped_title_change_add_uses_preview_and_esc_does_not_save(manager,qt,monkeypatch):
    from test_compact_ui import make_window
    import dragonlens.desktop_ui as ui
    import dragonlens.source_state as source
    w=Window(9,'old private title','fixture.exe',1,(0,0,800,600)); sid=manager.select_window(w)
    window=make_window(manager)
    monkeypatch.setattr(ui,'probe',lambda record:'' if record else 'no_source')
    monkeypatch.setattr(source,'probe',lambda record:'')
    monkeypatch.setattr(ui,'client_rect',lambda hwnd:(10,20,800,600))
    state=window.runtime.snapshot(); state['windows']=[Window(9,'changed private title','fixture.exe',1,w.rect)]
    window.show(); qt.processEvents(); window.tick()
    assert window.add.isEnabled() and window.monitor.currentData()==9
    images=[]
    class Editor:
        def __init__(self,monitor,region,tr,parent,**kw): self.region=region; images.append(kw['image'])
        def exec(self): return 0
    class Capture:
        error=''
        def __init__(self,*a): pass
        def start(self): pass
        def latest(self): return Image.new('RGB',(800,600)),1,time.monotonic()
        def close(self): pass
    monkeypatch.setattr(ui,'RegionEditor',Editor); window.source_snapshot.factory=Capture
    window.add_region()
    for _ in range(30):
        if images: break
        QTest.qWait(10)
    assert images and images[0].size==(800,600)
    assert manager.get()['window_sources'][sid]['regions']==[]
    window.source_snapshot.cancel(); window.timer.stop(); window.hotkey.close(); window.tray.hide(); window.hide()

@pytest.mark.parametrize('bold,weight',[(True,700),(False,400),(None,400)])
def test_bold_and_invalid_numeric_migration(tmp_path,bold,weight):
    folder=tmp_path/'user_data'; folder.mkdir()
    data={'overlay':{'outline_width_px':99},'style_size_ratio':8}
    if bold is not None: data['overlay']['bold']=bold
    (folder/'settings.json').write_text(json.dumps(data),encoding='utf-8')
    settings=Settings(tmp_path); c=settings.get()
    assert c['overlay']['font_weight']==weight and c['overlay']['outline_width_px']==2
    assert c['style_size_ratio']==.6 and list(folder.glob('settings.migrated-*.json'))

def test_style_sliders_hex_and_cancel(manager,qt):
    from dragonlens.dialogs import StyleDialog
    from dragonlens.i18n import I18n
    dialog=StyleDialog(manager,I18n('hu')); original=manager.get()
    dialog.size_slider.setValue(56); assert dialog.size_spin.value()==56
    dialog.outline_spin.setValue(4); assert dialog.outline_slider.value()==4
    dialog.ratio_slider.setValue(72); assert dialog.ratio_spin.value()==.72
    dialog.hex_fields['text_color'].setText('invalid'); dialog.hex_changed('text_color')
    for _ in range(100):
        QTest.qWait(10)
        if manager.get()['overlay']['font_size_px']==56: break
    assert dialog.preview_timer.interval()==50
    assert manager.get()['overlay']['text_color']==original['overlay']['text_color']
    assert manager.get()['overlay']['font_size_px']==56 and manager.get()['style_size_ratio']==.72
    dialog.reject(); assert manager.get()['overlay']==original['overlay'] and manager.get()['style_size_ratio']==original['style_size_ratio']

def test_delete_and_one_level_undo_preserve_source(manager,qt,monkeypatch):
    from test_compact_ui import make_window
    import dragonlens.desktop_ui as ui
    monkeypatch.setattr(ui,'probe',lambda record:'' if record else 'no_source')
    sid=manager.select_window(Window(9,'Fixture','fixture.exe',1,(0,0,1000,600)));manager.add_source_region()
    before=manager.get()['window_sources'][sid]['regions']
    window=make_window(manager);window.fill_regions();window.regions.setCurrentRow(0);window.delete_region()
    assert manager.get()['window_sources'][sid]['regions']==[]
    window.undo_delete();assert manager.get()['window_sources'][sid]['regions']==before
    window.undo_delete();assert manager.get()['window_sources'][sid]['regions']==before
    window.timer.stop();window.source_snapshot.cancel();window.hotkey.close();window.tray.hide();window.hide()
