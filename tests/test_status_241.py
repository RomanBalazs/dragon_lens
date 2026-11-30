"""UI status/tooltip tests with a fixture runtime, injected source probe and clock."""
from types import SimpleNamespace
import pytest
from PySide6.QtWidgets import QApplication
from test_compact_ui import make_window
from dragonlens.streamer import SubtitleQueue
from dragonlens import desktop_ui as ui
from dragonlens.translation_errors import TranslationError


@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])


@pytest.fixture
def window(manager,qt,monkeypatch):
    manager.update({'ui_language':'en'})
    monkeypatch.setattr(ui,'available',lambda *a:True)
    monkeypatch.setattr(ui,'probe',lambda record:'' if record else 'no_source')
    widget=make_window(manager); widget.show(); qt.processEvents()
    yield widget
    widget.timer.stop(); widget.output_timer.stop(); widget.hotkey.close(); widget.tray.hide(); widget.hide(); widget.output.hide()


def select_fixture(window,count=1):
    window.settings.update({'selected_window':'fixture','window_sources':{'fixture':dict(
        hwnd=101,pid=1,process='fixture.exe',title='private fixture',
        regions=[dict(id=str(i+1),active=True,x=0.,y=.8,w=1.,h=.2) for i in range(count)])}})
    window.fill_regions()


@pytest.mark.parametrize('reason',['no_source','hwnd_missing','window_minimized','window_hidden','no_frame_yet','capture_error','region_limit_reached','select_region'])
def test_disabled_region_states_have_concrete_tooltips(window,monkeypatch,reason):
    if reason!='no_source': select_fixture(window,3 if reason=='region_limit_reached' else 0 if reason=='select_region' else 1)
    condition=reason if reason in ('hwnd_missing','window_minimized','window_hidden') else ''
    monkeypatch.setattr(ui,'probe',lambda record:condition or ('' if record else 'no_source'))
    window.preview_error='TIMEOUT' if reason=='no_frame_yet' else '0x80004005' if reason=='capture_error' else ''
    window.region_buttons()
    button=window.edit if reason=='select_region' else window.add
    assert not button.isEnabled() and button.toolTip().strip()
    assert button.toolTip()!=reason


def test_other_disabled_controls_and_monitor_missing_have_reasons(window):
    window.tick()
    assert not window.start.isEnabled() and window.start.toolTip()
    assert not window.remove.isEnabled() and window.remove.toolTip()
    window.editor_open=True; window.tick()
    assert not window.capture_mode.isEnabled() and 'editor' in window.capture_mode.toolTip()
    window.editor_open=False
    window.settings.update({'capture_mode':'monitor','selected_monitor':'missing','monitors':{'missing':dict(
        name='Missing',device='fixture',rect=[0,0,800,600],regions=[dict(id='1',active=True,x=0.,y=.8,w=1.,h=.2)])}})
    window.fill_regions(); window.region_buttons()
    assert not window.edit.isEnabled() and window.edit.toolTip()
    assert not window.add.isEnabled() and window.add.toolTip()


def test_status_composed_once_and_duplicates_not_reemitted(window,monkeypatch):
    window.settings.update({'translate_backend':'auto'})
    window.runtime.router.active_provider=lambda c:'deepl'
    calls=[]; original=window.status.setText
    monkeypatch.setattr(window.status,'setText',lambda text:calls.append(text) or original(text))
    window.tick(); window.tick(); window.tick()
    assert len(calls)==1 and calls[0].startswith('● Auto → DeepL · ')
    assert calls[0].count('Auto →')==1
    window.runtime.router.active_provider=lambda c:'google'
    window.tick(); assert len(calls)==2 and 'Google' in calls[-1]


@pytest.mark.parametrize('measured,slow',[(2500.,True),(500.,False),(2000.,False)])
def test_streamer_warning_uses_details_p95_and_latency_stays_visible(window,measured,slow):
    select_fixture(window)
    window.mode_tabs.setCurrentIndex(1)
    window.workspace.navigate(3)  # Approved2.4.9: L controls live on Settings.
    now=[10.]; window.stream_queue=SubtitleQueue(lambda:now[0]); window.stream_epoch=(1,window.routing_generation)
    window.stream_queue.samples.extend([measured]*20)
    state=window.runtime.snapshot(); state.update(running=True,status='running',epoch=1)
    window.tick()
    warning=window.tr('stream.processing_slow')
    assert (warning in window.latency_recommendation.text())==slow
    assert (warning in window.status.text())==slow
    assert window.latency_spin.isVisible() and window.latency_spin.value()==2000 and window.latency_spin.suffix()==' ms'


def test_google_two_failures_countdown_reason_and_no_repeated_status(window,monkeypatch):
    select_fixture(window); state=window.runtime.snapshot(); state.update(running=True,status='running')
    error=TranslationError('google','public','rate_limit',429)
    window.runtime.router.active='google'
    window.runtime.router.status=lambda:dict(failures=2,remaining=59,error=error)
    window.tick(); text=window.status.text()
    assert 'Google is not responding right now. Add a Google Cloud or DeepL key, or wait.' in text
    assert '59 s' in text and 'HTTP 429' in text
    window.tick(); assert window.status.text()==text
