"""Bounded dialog geometry and small, reusable Qt form controls."""
from PySide6.QtCore import Qt,QTimer,QEvent,QSortFilterProxyModel
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QSlider,QSpinBox,QDoubleSpinBox,QLineEdit,
 QComboBox,QStylePainter,QStyleOptionComboBox,QStyleOptionFrame,QStyle,QApplication,QFormLayout,QLabel)

class SourceCombo(QComboBox):
    def paintEvent(self,event):
        painter=QStylePainter(self); option=QStyleOptionComboBox(); self.initStyleOption(option)
        rect=self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox,option,QStyle.SubControl.SC_ComboBoxEditField,self)
        option.currentText=self.fontMetrics().elidedText(option.currentText,Qt.TextElideMode.ElideMiddle,max(0,rect.width()-4))
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox,option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel,option)

class RecommendedFonts(QSortFilterProxyModel):
    names=('Inter','Segoe UI','Arial','Verdana','Tahoma','Trebuchet MS','Georgia','Times New Roman','Impact','Consolas')
    def lessThan(self,left,right):
        def rank(index):
            name=str(index.data())
            return (self.names.index(name) if name in self.names else len(self.names),name.casefold())
        return rank(left)<rank(right)

class EndpointEdit(QLineEdit):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs); self.setToolTip(self.text()); self.textChanged.connect(self.setToolTip)
    def paintEvent(self,event):
        if self.hasFocus(): super().paintEvent(event); return
        option=QStyleOptionFrame(); self.initStyleOption(option); painter=QStylePainter(self)
        painter.drawPrimitive(QStyle.PrimitiveElement.PE_PanelLineEdit,option)
        rect=self.style().subElementRect(QStyle.SubElement.SE_LineEditContents,option,self).adjusted(5,0,-5,0)
        painter.setPen(self.palette().text().color())
        painter.drawText(rect,Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeading,
                         self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideMiddle,rect.width()))
    def setText(self,value): super().setText(value); self.setToolTip(value)
    def focusOutEvent(self,event): self.setToolTip(self.text()); super().focusOutEvent(event)

def number_slider(value,lo,hi,step,callback,decimal=False):
    row=QWidget(); layout=QHBoxLayout(row); layout.setContentsMargins(0,0,0,0); layout.setSpacing(8)
    slider=QSlider(Qt.Orientation.Horizontal); factor=100 if decimal else 1
    slider.setRange(round(lo*factor),round(hi*factor)); slider.setSingleStep(round(step*factor))
    spin=QDoubleSpinBox() if decimal else QSpinBox(); spin.setRange(lo,hi); spin.setSingleStep(step); spin.setMinimumWidth(90)
    if decimal: spin.setDecimals(2)
    spin.setValue(value); slider.setValue(round(value*factor))
    slider.valueChanged.connect(lambda v:spin.setValue(v/factor if decimal else v))
    spin.valueChanged.connect(lambda v:slider.setValue(round(v*factor)))
    spin.valueChanged.connect(callback); layout.addWidget(slider,1); layout.addWidget(spin)
    return row,slider,spin

def wrap_form(form):
    form.setHorizontalSpacing(10); form.setVerticalSpacing(4)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    for i in range(form.rowCount()):
        item=form.itemAt(i,QFormLayout.ItemRole.LabelRole)
        if item and isinstance(item.widget(),QLabel):
            item.widget().setWordWrap(True); item.widget().setFixedWidth(150)

class DialogGeometry:
    def size_dialog(self,name,preferred):
        self.geometry_name=name; self.geometry_ready=False
        screen=self.screen().availableGeometry()
        maximum=(round(screen.width()*.9),round(screen.height()*.9))
        self.setMinimumSize(min(520,maximum[0]),min(460,maximum[1]))
        self.setMaximumSize(*maximum)
        saved=self.settings.get()['ui']['dialog_geometry'].get(name)
        if saved:
            x,y,w,h=saved
            from PySide6.QtCore import QRect
            rect=QRect(x,y,w,h)
            if any(s.availableGeometry().contains(rect) for s in QApplication.screens()):
                self.setGeometry(rect); self.geometry_ready=True; return
        self.resize(min(preferred[0],maximum[0]),min(preferred[1],maximum[1]))
        self.move(screen.center()-self.rect().center()); self.geometry_ready=True
    def done(self,result):
        if getattr(self,'geometry_ready',False):
            rect=self.geometry()
            if any(s.availableGeometry().contains(rect) for s in QApplication.screens()):
                c=self.settings.get()['ui']['dialog_geometry']; c[self.geometry_name]=list(rect.getRect())
                self.settings.update({'ui':{'dialog_geometry':c}})
        super().done(result)
