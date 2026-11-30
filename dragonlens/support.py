"""Optional developer QR and build-supplied issue URL; no payment/network logic."""
from pathlib import Path
from PySide6.QtCore import Qt,QUrl,QSize
from PySide6.QtGui import QDesktopServices,QPixmap,QPainter
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QPushButton,QSizePolicy
from .paths import ASSETS
from . import build_info
from .release_config import SUPPORT_URL

def issues_url():
    value=getattr(build_info,'SUPPORT_ISSUES_URL','')
    if not isinstance(value,str) or not value.startswith('https://'): return None
    url=QUrl(value)
    if not url.isValid() or not url.host() or url.userInfo(): return None
    return url

def open_issues():
    url=issues_url()
    return bool(url is not None and QDesktopServices.openUrl(url))

class OneLineLabel(QLabel):
    """Keep full accessible text/tooltip while eliding only the painted line."""
    def setText(self,text):
        super().setText(text); self.setToolTip(text)
    def minimumSizeHint(self): return QSize(0,self.fontMetrics().height()+8)
    def sizeHint(self): return QSize(160,self.fontMetrics().height()+8)
    def paintEvent(self,event):
        painter=QPainter(self); painter.setPen(self.palette().windowText().color())
        text=self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideRight,self.contentsRect().width())
        painter.drawText(self.contentsRect(),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeading,text)

class SupportDialog(QDialog):
    def __init__(self,tr,parent=None,asset_path=None):
        super().__init__(parent); self.setWindowTitle(tr('support.revolut_title')); self.setModal(True)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if tr.code=='ar' else Qt.LayoutDirection.LeftToRight)
        layout=QVBoxLayout(self); layout.setContentsMargins(18,18,18,18); layout.setSpacing(12)
        body=QLabel(tr('support.body')); body.setWordWrap(True); layout.addWidget(body)
        self.qr=QLabel(); self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        path=Path(asset_path) if asset_path is not None else ASSETS/'support/revolut_qr.png'
        self.original=QPixmap(str(path)) if path.is_file() else QPixmap()
        if self.original.isNull(): self.qr.setText(tr('support.qr_missing')); self.qr.setWordWrap(True)
        layout.addWidget(self.qr,0,Qt.AlignmentFlag.AlignHCenter)
        self.link=QLabel(SUPPORT_URL);self.link.setTextFormat(Qt.TextFormat.PlainText)
        self.link.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse|Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.link.setFocusPolicy(Qt.FocusPolicy.StrongFocus);self.link.setAlignment(Qt.AlignmentFlag.AlignCenter);layout.addWidget(self.link)
        close=QPushButton(tr('support.close')); close.clicked.connect(self.reject); layout.addWidget(close)
        screen=(parent.screen() if parent else self.screen()).availableGeometry()
        self.resize(min(440,screen.width()-24),min(560,screen.height()-48));self.move(screen.center()-self.rect().center())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        side=max(100,min(360,self.width()-40,self.height()-170));self.qr.setFixedSize(side,side)
        if not self.original.isNull():self.qr.setPixmap(self.original.scaled(side,side,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
