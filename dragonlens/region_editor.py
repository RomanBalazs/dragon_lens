"""Interactive monitor-space region editor: drag body/edges/corners; Enter/Esc."""
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer
from PySide6.QtGui import QPainter,QPen,QColor,QImage
from PySide6.QtWidgets import QDialog
from .windows import position_overlay,client_rect


class RegionEditor(QDialog):
    def __init__(self,monitor,region,tr,parent=None,image=None,hwnd=None,draw_new=False):
        super().__init__(parent,Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.Tool)
        self.monitor=monitor; self.region=dict(region); self.tr=tr; self.drag=None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.hwnd=hwnd; self.draw_new=draw_new; self.has_drawn=False; self.background=None
        if image is not None:
            image=image.convert('RGB'); self.background=QImage(image.tobytes(),image.width,image.height,image.width*3,QImage.Format.Format_RGB888).copy()
        self.follow_timer=QTimer(self); self.follow_timer.timeout.connect(self.follow); self.follow_timer.start(100)
        self.setMouseTracking(True); self.setWindowTitle('DragonLens · '+tr('edit_region'))
    def showEvent(self,event):
        super().showEvent(event); QTimer.singleShot(0,lambda:position_overlay(int(self.winId()),self.monitor.rect))
        self.activateWindow(); self.setFocus()
    def follow(self):
        if self.hwnd:
            rect=client_rect(self.hwnd)
            if not rect: self.reject(); return
            if rect!=self.monitor.rect:
                self.monitor.rect=rect; position_overlay(int(self.winId()),rect); self.update()
    def box(self):
        r=self.region; return QRectF(r['x']*self.width(),r['y']*self.height(),r['w']*self.width(),r['h']*self.height())
    def hit(self,p):
        b=self.box(); edges=''
        if b.adjusted(-12,-12,12,12).contains(p):
            if abs(p.x()-b.left())<12: edges+='l'
            elif abs(p.x()-b.right())<12: edges+='r'
            if abs(p.y()-b.top())<12: edges+='t'
            elif abs(p.y()-b.bottom())<12: edges+='b'
            if not edges and b.contains(p): edges='move'
        return edges
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            hit='new' if self.draw_new and not self.has_drawn else self.hit(e.position())
            if hit: self.drag=(hit,e.position(),self.box())
    def mouseMoveEvent(self,e):
        if self.drag:
            hit,start,original=self.drag; delta=e.position()-start; b=QRectF(original)
            if hit=='new': b=QRectF(start,e.position()).normalized().intersected(QRectF(self.rect()))
            elif hit=='move':
                b.moveTo(max(0,min(self.width()-b.width(),original.x()+delta.x())),max(0,min(self.height()-b.height(),original.y()+delta.y())))
            else:
                if 'l' in hit: b.setLeft(max(0,min(original.right()-35,original.left()+delta.x())))
                if 'r' in hit: b.setRight(min(self.width(),max(original.left()+35,original.right()+delta.x())))
                if 't' in hit: b.setTop(max(0,min(original.bottom()-30,original.top()+delta.y())))
                if 'b' in hit: b.setBottom(min(self.height(),max(original.top()+30,original.bottom()+delta.y())))
            if b.width()<2 or b.height()<2 or self.width()<=0 or self.height()<=0: return
            self.region.update(x=b.x()/self.width(),y=b.y()/self.height(),w=b.width()/self.width(),h=b.height()/self.height()); self.update()
        else:
            hit=self.hit(e.position())
            cursor=Qt.CursorShape.SizeAllCursor if hit=='move' else (Qt.CursorShape.SizeFDiagCursor if hit in ('lt','rb') else Qt.CursorShape.SizeBDiagCursor if hit in ('rt','lb') else Qt.CursorShape.SizeHorCursor if hit in ('l','r') else Qt.CursorShape.SizeVerCursor if hit else Qt.CursorShape.ArrowCursor)
            self.setCursor(cursor)
    def mouseReleaseEvent(self,e): self.drag=None; self.has_drawn=True
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter): self.accept()
        elif e.key()==Qt.Key.Key_Escape: self.reject()
        else: super().keyPressEvent(e)
    def paintEvent(self,e):
        p=QPainter(self)
        if self.background is not None: p.drawImage(self.rect(),self.background)
        p.fillRect(self.rect(),QColor(5,8,13,38)); b=self.box()
        p.fillRect(b,QColor(30,123,255,20)); p.setPen(QPen(QColor('#4DA3FF'),3)); p.drawRect(b)
        for point in (b.topLeft(),b.topRight(),b.bottomLeft(),b.bottomRight(),QPointF(b.center().x(),b.top()),QPointF(b.center().x(),b.bottom()),QPointF(b.left(),b.center().y()),QPointF(b.right(),b.center().y())):
            p.fillRect(QRectF(point.x()-5,point.y()-5,10,10),QColor('#4DA3FF'))
        p.fillRect(QRectF(b.left(),max(0,b.top()-34),250,30),QColor('#0B1424'))
        p.setPen(QColor('white')); p.drawText(QPointF(b.left()+10,max(22,b.top()-12)),self.region['id']+' · Enter ✓   Esc ×')


def intersects(a,b):
    return a[0]<b[0]+b[2] and a[0]+a[2]>b[0] and a[1]<b[1]+b[3] and a[1]+a[3]>b[1]

def beside_rect(region,monitor_rect,all_regions):
    """Never cover any OCR region, even when there are three independent overlays."""
    x,y,w,h=region; mx,my,mw,mh=monitor_rect; height=min(h,max(90,mh//5)); gap=8
    candidates=[(x,y-height-gap,w,height),(x,y+h+gap,w,height),
                (mx,my,mw,height),(mx,my+mh-height,mw,height),
                (mx,my,min(w,mw//2),mh),(mx+mw-min(w,mw//2),my,min(w,mw//2),mh)]
    for candidate in candidates:
        cx,cy,cw,ch=candidate
        if cx>=mx and cy>=my and cx+cw<=mx+mw and cy+ch<=my+mh and not any(intersects(candidate,r) for r in all_regions): return candidate
    return None
