COLORS={'bg':'#05080D','panel':'#0B1424','border':'#14305A','accent':'#1E7BFF','glow':'#4DA3FF',
        'success':'#3DFFA0','danger':'#EF4444','text':'#E8F1FF','muted':'#7D8FA8','neutral':'#D8DEE8',
        'field':'#0E1A2B','field_border':'#1F3558','check_border':'#3A5A8A'}

# Dialog-only presentation: the main window and all callbacks keep their behaviour.
DIALOG_FORM_SPACING=10
DIALOG_SLIDER_GAP=12
DIALOG_CHECKBOX_GAP=24
WARNING_STYLES='''
QFrame#WarningCard {background:#35151D;border:1px solid #A54354;border-left:4px solid #EF6673;border-radius:10px;}
QFrame#WarningCard QLabel {background:transparent;border:0;color:#FFF3F4;}
QFrame#WarningCard QLabel#WarningTitle {color:#FFD1D6;font-weight:700;font-size:14px;}
QFrame#WarningCard QLabel#WarningDetail {color:#FFE1A8;font-weight:600;}
'''
DIALOG_STYLES='''
QWidget {background:transparent;color:#E8F1FF;font-size:11px;}
QDialog {background:#05080D;}
QGroupBox {background:#0B1424;border:1px solid #14305A;border-radius:12px;margin-top:16px;padding:12px 14px;}
QGroupBox::title {subcontrol-origin:margin;left:14px;padding:0 8px;color:#4DA3FF;}
QLabel {background:transparent;}
QLabel[role="hint"] {color:#7D8FA8;margin-top:8px;margin-bottom:10px;}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QPlainTextEdit,QFontComboBox {
    background:#0E1A2B;border:1px solid #1F3558;border-radius:6px;padding:2px;min-height:0px;
    selection-background-color:#1E7BFF;
}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus,QPlainTextEdit:focus {border-color:#4DA3FF;}
QComboBox QAbstractItemView {background:#0B1424;selection-background-color:#1E7BFF;}
QPushButton {background:#0B1424;border:1px solid #14305A;padding:3px 6px;}
QPushButton:hover {border-color:#4DA3FF;}
QCheckBox {background:transparent;spacing:8px;padding:2px;color:#E8F1FF;}
QCheckBox::indicator {width:18px;height:18px;border:1px solid #3A5A8A;border-radius:4px;background:#0E1A2B;}
QCheckBox::indicator:hover {border-color:#4DA3FF;}
QCheckBox::indicator:checked {background:#1E7BFF;border-color:#1E7BFF;}
QCheckBox::indicator:checked:hover {border-color:#4DA3FF;}
'''


# QSS custom indicator backgrounds suppress the native tick on some Windows
# styles. Paint only the tick and focus ring; QCheckBox owns input/state/signals.
from PySide6.QtCore import Qt,QPointF
from PySide6.QtGui import QPainter,QPen,QPolygonF,QColor
from PySide6.QtWidgets import QCheckBox,QStyle,QStyleOptionButton

class ReadableCheckBox(QCheckBox):
    def indicator_rect(self):
        option=QStyleOptionButton(); self.initStyleOption(option)
        return self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator,option,self)

    def paintEvent(self,event):
        super().paintEvent(event)
        rect=self.indicator_rect(); painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isChecked():
            pen=QPen(Qt.GlobalColor.white,2); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(QPolygonF([QPointF(rect.x()+rect.width()*x,rect.y()+rect.height()*y)
                for x,y in ((.22,.50),(.43,.71),(.79,.29))]))
        if self.hasFocus():
            painter.setPen(QPen(QColor(COLORS['glow']),1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-2,-2,2,2),5,5)
        painter.end()

STYLES='''
QWidget {background:#05080D;color:#E8F1FF;font-family:Inter,"Segoe UI";font-size:12px;}
QMainWindow,QDialog {background:#05080D;}
QLabel {background:transparent;}
QLabel#BrandTitle {color:#4DA3FF;font-family:Orbitron;font-size:27px;font-weight:700;}
QLabel#Kicker {color:#7D8FA8;font-family:"JetBrains Mono";font-size:10px;}
QLabel#Section {font-weight:600;font-size:14px;color:#4DA3FF;}
QLabel#Muted {color:#7D8FA8;}
QFrame#Card,QGroupBox {background:#0B1424;border:1px solid #14305A;border-radius:12px;}
QGroupBox {margin-top:12px;padding:22px 15px 15px 15px;font-weight:600;}
QGroupBox::title {subcontrol-origin:margin;left:15px;padding:0 8px;color:#4DA3FF;}
QPushButton {background:#0B1424;border:1px solid #14305A;padding:10px 16px;border-radius:7px;font-weight:500;}
QPushButton:hover {border-color:#4DA3FF;background:#102241;}
QPushButton:pressed {background:#14305A;}
QPushButton:disabled {color:#7D8FA8;background:#0B1424;}
QPushButton#Primary {background:#1E7BFF;border-color:#1E7BFF;color:white;font-weight:600;}
QPushButton#Primary:hover {background:#2988FF;}
QPushButton#Stop {color:#EF4444;}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QPlainTextEdit,QFontComboBox {background:#05080D;border:1px solid #14305A;border-radius:6px;padding:7px;selection-background-color:#1E7BFF;}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QPlainTextEdit:focus {border-color:#4DA3FF;}
QComboBox {min-height:22px;padding-right:24px;}
QComboBox QAbstractItemView {background:#0B1424;selection-background-color:#1E7BFF;}
QComboBox::drop-down {width:23px;border:0;}
QTabWidget::pane {border:0;padding-top:16px;}
QTabBar::tab {background:#05080D;color:#7D8FA8;padding:13px 21px;border-bottom:2px solid #14305A;}
QTabBar::tab:selected {color:#4DA3FF;border-bottom:2px solid #1E7BFF;}
QTabBar::tab:hover {color:#E8F1FF;}
QCheckBox {spacing:9px;background:transparent;padding:5px 0;}
QCheckBox::indicator {width:17px;height:17px;border:1px solid #14305A;border-radius:4px;background:#05080D;}
QCheckBox::indicator:checked {background:#1E7BFF;border-color:#4DA3FF;}
QSlider::groove:horizontal {height:5px;background:#14305A;border-radius:2px;}
QSlider::handle:horizontal {width:14px;background:#4DA3FF;margin:-5px 0;border-radius:7px;}
QScrollArea {border:0;background:transparent;}
QScrollBar:vertical {background:#05080D;width:9px;}
QScrollBar::handle:vertical {background:#14305A;min-height:25px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QStatusBar {background:#0B1424;border-top:1px solid #14305A;color:#7D8FA8;}
QMenu {background:#0B1424;border:1px solid #14305A;padding:5px;}
QMenu::item {padding:8px 24px;}
QMenu::item:selected {background:#1E7BFF;}
QToolTip {color:#E8F1FF;background:#0B1424;border:1px solid #4DA3FF;}
'''
