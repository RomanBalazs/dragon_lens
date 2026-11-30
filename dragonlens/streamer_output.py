"""Streamer OBS guide; output-window imports retained for existing callers."""
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QPainter,QColor
from PySide6.QtWidgets import QWidget,QDialog,QVBoxLayout,QLabel,QDialogButtonBox,QApplication
from .output_window import OutputWindow,OUTPUT_TITLE,union_rect
from .streamer import render_delay_parts


class ObsDiagram(QWidget):
    def __init__(self,tr,latency,parent=None):
        super().__init__(parent); self.tr=tr; self.latency=latency; self.setMinimumHeight(155)
    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor('#0B1424')); p.setPen(QColor('#4DA3FF'))
        w=self.width(); boxes=[QRectF(12,18,w*.35,46),QRectF(12,90,w*.35,46),QRectF(w*.66,50,w*.31-12,60)]
        labels=[self.tr('stream.game')+' → '+str(self.latency)+' ms',OUTPUT_TITLE,'OBS']
        for box,label in zip(boxes,labels):
            p.drawRoundedRect(box,6,6); p.drawText(box,Qt.AlignmentFlag.AlignCenter,label)
        for box in boxes[:2]:
            p.drawLine(box.right(),box.center().y(),boxes[2].left(),boxes[2].center().y())
        p.end()


class ObsHelpDialog(QDialog):
    def __init__(self,tr,latency,size_mode,parent=None):
        super().__init__(parent); self.tr=tr; self.latency=latency; self.size_mode=size_mode
        self.setWindowTitle(tr('stream.obs_help')); self.resize(620,610)
        layout=QVBoxLayout(self); layout.addWidget(ObsDiagram(tr,latency))
        self.instructions=QLabel(self.config_text()); self.instructions.setWordWrap(True)
        self.instructions.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.instructions)
        buttons=QDialogButtonBox(); copy=buttons.addButton(tr('stream.copy'),QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda:QApplication.clipboard().setText(self.config_text()))
        buttons.addButton(tr('cancel'),QDialogButtonBox.ButtonRole.RejectRole); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def config_text(self):
        parts=render_delay_parts(self.latency)
        chain=' + '.join(str(n) for n in parts)+' ms' if parts else '0 ms'
        return self.tr('stream.obs_steps',latency=self.latency,title=OUTPUT_TITLE,chain=chain)+ '\n\n'+self.tr('stream.obs_canvas_'+self.size_mode)
