"""Style values and deterministic preview dispatch; no capture/translation work."""
import json
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QCheckBox
import pytest
from dragonlens.dialogs import StyleDialog
from dragonlens.i18n import I18n
from dragonlens.settings import Settings


@pytest.fixture
def qt(): return QApplication.instance() or QApplication([])


def dispatch(dialog):
    assert dialog.preview_timer.interval()<=50
    assert dialog.preview_timer.timerType()==Qt.TimerType.PreciseTimer
    dialog.preview_timer.stop(); dialog.preview_timer.timeout.emit()


def test_style_controls_mapping_linked_sliders_preview_and_roundtrip(manager,qt):
    dialog=StyleDialog(manager,I18n('en'))
    assert dialog.font.count()>0 and [dialog.weight.itemData(i) for i in range(dialog.weight.count())]==[200,400,500,700,800,900]
    assert dialog.ratio_spin.value()==.6 and dialog.ratio_spin.singleStep()==.01
    dialog.font.setCurrentFont(QFont('Arial')); dispatch(dialog)
    assert dialog.preview.options['font_family']=='Arial'
    dialog.weight.setCurrentIndex(dialog.weight.findData(200)); dispatch(dialog)
    assert dialog.preview.options['font_weight']==200
    italic=next(box for box in dialog.findChildren(QCheckBox) if box.text()==I18n('en')('italic'))
    italic.setChecked(True); dispatch(dialog); assert dialog.preview.options['italic']
    dialog.outline_slider.setValue(8); dispatch(dialog)
    assert dialog.outline_spin.value()==8 and dialog.preview.options['outline_width_px']==8
    dialog.outline_spin.setValue(3); dispatch(dialog); assert dialog.outline_slider.value()==3
    before=dialog.preview.grab().toImage()
    dialog.ratio_slider.setValue(80); dispatch(dialog)
    assert dialog.ratio_spin.value()==.8 and dialog.preview.options['font_size_px']==dialog.draft['font_size_px']
    assert dialog.preview.grab().toImage()==before # Ratio applies to game-derived sizing only.
    dialog.ratio_spin.setValue(.43); dispatch(dialog); assert dialog.ratio_slider.value()==43
    dialog.accept(); manager.save()
    loaded=Settings(manager.home).get()
    assert loaded['overlay']['font_weight']==200 and loaded['overlay']['italic'] and loaded['overlay']['outline_width_px']==3
    assert loaded['overlay']['font_family']=='Arial' and loaded['style_size_ratio']==.43


@pytest.mark.parametrize('field,bad',[('outline_spin','99'),('ratio_spin','9.99'),('ratio_spin','invalid'),('size_spin','9999')])
def test_invalid_style_entry_restores_previous_number(manager,qt,field,bad):
    dialog=StyleDialog(manager,I18n('en')); spin=getattr(dialog,field); previous=spin.value()
    spin.lineEdit().setText(bad)
    QApplication.sendEvent(spin.lineEdit(),QEvent(QEvent.Type.FocusOut))
    assert spin.value()==previous and spin.hasAcceptableInput()
    spin.interpretText(); assert spin.value()==previous
    dialog.reject()


def test_old_boolean_bold_load_and_cancel_preserve_style(manager,qt):
    raw=json.loads(manager.path.read_text(encoding='utf-8'))
    raw['overlay'].pop('font_weight'); raw['overlay']['bold']=True
    manager.path.write_text(json.dumps(raw),encoding='utf-8')
    loaded=Settings(manager.home); assert loaded.get()['overlay']['font_weight']==700
    before=loaded.get(); dialog=StyleDialog(loaded,I18n('en'))
    dialog.weight.setCurrentIndex(dialog.weight.findData(900)); dispatch(dialog)
    dialog.reject()
    assert loaded.get()['overlay']==before['overlay'] and loaded.get()['style_size_ratio']==before['style_size_ratio']


def test_disabled_style_controls_explain_reason(manager,qt):
    dialog=StyleDialog(manager,I18n('en'))
    assert not dialog.mode_box.isEnabled() and dialog.mode_box.toolTip().strip()
    for widget in (dialog.opacity,dialog.opacity_slider):
        assert widget.isEnabled() and widget.toolTip().strip()
    dialog.reject()
