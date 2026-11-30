"""Synthetic visible desktop content; not packaged into the user application."""
from PySide6.QtCore import Qt,QRectF,QTimer
from PySide6.QtGui import QPainter,QColor,QFont
from PySide6.QtWidgets import QWidget
from dragonlens.windows import position_overlay

TEXTS=['We need to find a way out of here.','Stay close and follow my lead.','The next adventure starts here.']
TRANSLATIONS=['Meg kell találnunk a kiutat innen.','Maradj közel, és kövess engem.','Itt kezdődik a következő kaland.']

class Source(QWidget):
    def __init__(self,monitor):
        super().__init__(None,Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle('DragonLens DXGI Test Source'); self.monitor=monitor
        self.rectangle=(monitor.rect[0]+20,monitor.rect[1]+20,min(1200,monitor.rect[2]-40),min(700,monitor.rect[3]-40))
        self.rois=[]
        x,y,w,h=self.rectangle
        for i in range(3): self.rois.append((x+15,y+30+i*210,w-30,125))
    def showEvent(self,event):
        super().showEvent(event); QTimer.singleShot(0,lambda:position_overlay(int(self.winId()),self.rectangle))
    def paintEvent(self,event):
        p=QPainter(self); p.fillRect(self.rect(),QColor('#132030')); font=QFont('Arial'); font.setPixelSize(34); p.setFont(font); p.setPen(QColor('white'))
        ratio=self.devicePixelRatioF()
        for i,text in enumerate(TEXTS): p.drawText(QRectF(15/ratio,(30+i*210)/ratio,self.width()-30/ratio,125/ratio),Qt.AlignmentFlag.AlignCenter,text)
