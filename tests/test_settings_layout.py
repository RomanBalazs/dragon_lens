"""Presentation-only regression checks and owned Qt screenshots at effective DPI."""
from pathlib import Path
import json,os,subprocess,sys,threading
from types import SimpleNamespace
import pytest

ROOT=Path(__file__).resolve().parents[1]


def layout_case(scale,home,output):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFontDatabase,QTextDocument
    from PySide6.QtWidgets import QApplication,QWidget,QFormLayout,QLabel,QGroupBox
    from PySide6.QtTest import QTest
    from dragonlens.paths import ASSETS
    from dragonlens.settings import Settings
    from dragonlens.i18n import I18n
    from dragonlens import dialogs
    from dragonlens.theme import STYLES,ReadableCheckBox
    app=QApplication([])
    for font in ASSETS.glob('*.ttf'): QFontDatabase.addApplicationFont(str(font))
    settings=Settings(home); settings.update({'ui_language':'hu'})
    dialogs.read_key=lambda _:''  # Key placeholders only; no Credential Manager write.
    owner=QWidget(); owner.setStyleSheet(STYLES); owner.tail=SimpleNamespace(snapshot=lambda:[])
    owner.refresh_labels=lambda:None; owner.check_updates=lambda:None; owner.show_previews=lambda:None
    # Every subprocess measures the same primary monitor. An unshown parent can
    # otherwise place the second dialog on the small secondary monitor.
    owner.resize(400,300); owner.move(app.primaryScreen().availableGeometry().center()-owner.rect().center())
    owner.show(); app.processEvents()
    dialog=dialogs.SettingsDialog(settings,I18n('hu'),SimpleNamespace(clear_cache_event=threading.Event()),owner)
    dialog.show(); app.processEvents(); QTest.qWait(100)
    forms=dialog.findChildren(QFormLayout)
    assert forms and all(form.verticalSpacing()==10 for form in forms)
    for form in forms:
        group=form.parentWidget()
        if not isinstance(group,QGroupBox): continue
        bounds=form.geometry()
        assert bounds.left()>=14 and group.width()-bounds.right()-1>=14
        assert bounds.top()>=12 and group.height()-bounds.bottom()-1>=12
        previous_bottom=None
        for row in range(form.rowCount()):
            widgets=[]
            for role in (QFormLayout.ItemRole.LabelRole,QFormLayout.ItemRole.FieldRole,QFormLayout.ItemRole.SpanningRole):
                item=form.itemAt(row,role); widget=item.widget() if item else None
                if widget and widget.isVisible(): widgets.append(widget)
            if not widgets: continue
            top=min(w.geometry().top() for w in widgets); bottom=max(w.geometry().bottom() for w in widgets)
            if previous_bottom is not None: assert top-previous_bottom-1>=10
            previous_bottom=bottom
    assert not dialog.scroll.verticalScrollBar().isVisible()
    assert not dialog.scroll.horizontalScrollBar().isVisible()
    assert dialog.close_button.isVisible() and dialog.rect().contains(dialog.close_button.geometry())
    assert dialog.screen().availableGeometry().contains(dialog.frameGeometry())
    assert abs(dialog.devicePixelRatioF()-scale)<.01
    boxes=dialog.findChildren(ReadableCheckBox)
    assert boxes and all(b.indicator_rect().width()>=18 and b.indicator_rect().height()>=18 for b in boxes)
    startup=boxes[0].parentWidget(); assert startup.layout().spacing()>=24
    assert dialog.interval_spin.minimumWidth()>=90 and dialog.interval_spin.parentWidget().layout().spacing()==12
    # Qt's rich-text engine must actually retain proportional line height.
    hints=[w for w in dialog.findChildren(QLabel) if w.property('role')=='hint']
    assert hints
    for hint in hints:
        doc=QTextDocument(); doc.setHtml(hint.text())
        assert doc.begin().blockFormat().lineHeight()==140
        assert hint.contentsMargins().top()>=8 and hint.contentsMargins().bottom()>=10
    # Test the real checkbox's existing signals/interaction without OS autostart.
    checkbox=boxes[1]; checkbox.setChecked(True); checkbox.setFocus(Qt.FocusReason.TabFocusReason)
    dialog.activateWindow(); QTest.qWait(50); app.processEvents()
    image=checkbox.grab().toImage(); ratio=image.devicePixelRatio()
    rect=checkbox.indicator_rect(); whites=0; blues=0
    for y in range(round(rect.top()*ratio),round((rect.bottom()+1)*ratio)):
        for x in range(round(rect.left()*ratio),round((rect.right()+1)*ratio)):
            color=image.pixelColor(x,y)
            whites+=min(color.red(),color.green(),color.blue())>220
            blues+=color.blue()>180 and color.red()<100
    assert whites>10 and blues>20
    assert checkbox.hasFocus()
    dialog.close_button.setFocus(); app.processEvents(); unfocused=checkbox.grab().toImage()
    changed_ring=0
    for y in range(image.height()):
        for x in range(image.width()):
            if not rect.contains(round(x/ratio),round(y/ratio)) and image.pixel(x,y)!=unfocused.pixel(x,y): changed_ring+=1
    assert changed_ring>10
    checkbox.setFocus(Qt.FocusReason.TabFocusReason); app.processEvents()
    full=dialog.grab().toImage()
    # The blank gap between the startup checkboxes must match the group panel.
    first,second=startup.layout().itemAt(0).widget(),startup.layout().itemAt(1).widget()
    gap=(first.geometry().right()+second.geometry().left())//2
    point=startup.mapTo(dialog,__import__('PySide6.QtCore',fromlist=['QPoint']).QPoint(gap,startup.height()//2))
    color=full.pixelColor(round(point.x()*full.devicePixelRatio()),round(point.y()*full.devicePixelRatio()))
    assert color.name().upper()=='#0B1424'
    output.mkdir(parents=True,exist_ok=True)
    name=f'settings-spacing-{scale}.png'; dialog.grab().save(str(output/name))
    result=dict(scale=scale,dpr=dialog.devicePixelRatioF(),size=[dialog.width(),dialog.height()],
        form_spacing=10,slider_gap=12,checkbox_gap=startup.layout().spacing(),checked_white_pixels=whites,
        focus=checkbox.hasFocus(),focus_ring_changed_pixels=changed_ring,scrollbar=False,footer_visible=True,screenshot=name,passed=True)
    dialog.hide()
    style=dialogs.StyleDialog(settings,I18n('hu'),owner); style.show(); app.processEvents()
    assert style.rect().contains(style.buttons.geometry()) and style.buttons.isVisible()
    assert all(form.verticalSpacing()==10 for form in style.findChildren(QFormLayout))
    assert style.screen().availableGeometry().contains(style.frameGeometry()),(style.frameGeometry().getRect(),style.screen().availableGeometry().getRect())
    style.grab().save(str(output/f'style-spacing-{scale}.png'))
    style.hide(); owner.hide()
    return result


@pytest.mark.parametrize('scale',[1.,1.25,1.5])
def test_settings_layout(scale,tmp_path):
    env=dict(os.environ); env['DRAGONLENS_DEV']='0'; env['QT_SCALE_FACTOR']='1'
    probe=subprocess.run([sys.executable,str(Path(__file__)),'--probe'],cwd=ROOT,env=env,capture_output=True,text=True)
    assert probe.returncode==0,probe.stderr
    native=float(probe.stdout.strip()); env['QT_SCALE_FACTOR']=str(scale/native)
    result=subprocess.run([sys.executable,str(Path(__file__)),'--case',str(scale),str(tmp_path)],
        cwd=ROOT,env=env,capture_output=True,text=True)
    assert result.returncode==0,result.stdout+'\n'+result.stderr


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    from dragonlens.version import VERSION
    if '--probe' in sys.argv:
        from PySide6.QtWidgets import QApplication
        app=QApplication([]); print(app.primaryScreen().devicePixelRatio())
    else:
        print(json.dumps(layout_case(float(sys.argv[2]),Path(sys.argv[3]),ROOT/'.tools/native-verification'/VERSION)))
