"""Lightweight native Qt visuals; no web engine, no external graphics assets."""
import math
from PySide6.QtCore import (Qt, QRectF, QRect, QPointF, QVariantAnimation,
                            QPropertyAnimation, QEasingCurve, QTimer)
from PySide6.QtGui import (QPainter, QColor, QRadialGradient, QPen,
                           QLinearGradient, QPainterPath, QFont, QIcon)
from PySide6.QtWidgets import QWidget, QFrame, QProgressBar
import theme as t

def color(value, alpha=None):
    c = QColor(value)
    if alpha is not None:
        c.setAlpha(max(0, min(255, int(alpha))))
    return c

def radial(painter, rect, x, y, radius, hue, alpha):
    g = QRadialGradient(QPointF(x, y), max(1., radius))
    g.setColorAt(0., color(hue, alpha))
    g.setColorAt(1., color(hue, 0))
    painter.fillRect(rect, g)

class Ambient(QWidget):
    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), color(t.BG))
        w, h = self.width(), self.height()
        radial(p, self.rect(), w*.87, h*.04, max(w,h)*.70, t.ELEKTRA_GREEN, 43)
        radial(p, self.rect(), w*.13, h*.93, max(w,h)*.62, t.ELEKTRA_BLUE, 95)
        p.end()

class GlowCard(QFrame):
    def __init__(self, motion=True):
        super().__init__()
        self.motion = motion
        self.level = 0.
        self.setObjectName("glowCard")
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._level)

    def _level(self, value):
        self.level = float(value)
        self.update()

    def _hover(self, value):
        self.anim.stop()
        if not self.motion:
            self._level(value)
            return
        self.anim.setStartValue(self.level)
        self.anim.setEndValue(float(value))
        self.anim.start()

    def enterEvent(self, event):
        self._hover(1.)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover(0.)
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5,1.5,-1.5,-1.5)
        p.setBrush(color(t.CARD))
        p.setPen(QPen(color(t.BORDER),1))
        p.drawRoundedRect(r, 12, 12)
        if self.level:
            # Layered soft halo, clipped to card bounds, without expensive shadow effects.
            p.setBrush(Qt.BrushStyle.NoBrush)
            for width, alpha in ((8,12),(5,20),(3,40),(1.5,170)):
                p.setPen(QPen(color(t.ACCENT_LIGHT,alpha*self.level),width))
                p.drawRoundedRect(r.adjusted(width/2,width/2,-width/2,-width/2), 11, 11)
        p.end()

class NavIndicator(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setObjectName("navIndicator")
        self.anim = QPropertyAnimation(self, b"geometry", self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hide()

    def move_to(self, button, motion):
        r = button.geometry()
        target = QRect(r.x()+3, r.y()+6, 3, max(3,r.height()-12))
        valid = not self.isHidden()
        self.anim.stop()
        if motion and valid and target != self.geometry():
            self.anim.setStartValue(self.geometry())
            self.anim.setEndValue(target)
            self.anim.start()
        else:
            self.setGeometry(target)
        self.show()
        self.raise_()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color(t.ACCENT_LIGHT))
        p.drawRoundedRect(QRectF(self.rect()), 1.5,1.5)

class SmoothProgress(QProgressBar):
    def __init__(self, motion=True, parent=None):
        super().__init__(parent)
        self.motion = motion
        self.target = 0
        self.setRange(0,1000)
        self.setTextVisible(False)
        self.setValue(0)
        self.anim = QPropertyAnimation(self,b"value",self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def fraction(self, fraction, immediate=False):
        if fraction is None:
            self.anim.stop()
            if self.motion:
                self.setRange(0,0)
            else:
                self.setRange(0,1000)
                self.setValue(self.target)
            return
        v = max(0,min(1000,round(fraction*1000)))
        if self.maximum() == 0:
            self.setRange(0,1000)
            self.setValue(self.target)
        if v == self.target and not immediate and self.anim.state() == self.anim.State.Running:
            return
        self.target = v
        self.anim.stop()
        if self.motion and not immediate and v != self.value() and v >= self.value():
            self.anim.setStartValue(max(0,self.value()))
            self.anim.setEndValue(v)
            self.anim.start()
        else:
            self.setValue(v)

class UpdateBadge(QWidget):
    def __init__(self, motion=True):
        super().__init__()
        self.setFixedHeight(24)
        self.setMinimumWidth(125)
        self.setToolTip("En nyere versjon er tilgjengelig")
        self.setAccessibleName("Oppdatering tilgjengelig")
        self.motion = motion
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.setInterval(80)
        self.timer.timeout.connect(self.tick)
    def showEvent(self,event):
        if self.motion:
            self.timer.start()
        super().showEvent(event)
    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)
    def tick(self):
        self.phase = (self.phase + .19) % (2*math.pi)
        self.update()
    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base=QRectF(0,1,self.width()-1,22)
        p.setBrush(color(t.UPDATE_BG))
        p.setPen(QPen(color(t.UPDATE_BORDER),1))
        p.drawRoundedRect(base,7,7)
        f=.5+.5*math.sin(self.phase) if self.motion else .5
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color(t.YELLOW,40+60*f))
        p.drawEllipse(QPointF(12,12), 6+f,6+f)
        p.setBrush(color(t.YELLOW))
        p.drawEllipse(QPointF(12,12),3,3)
        font=QFont(t.FONT);font.setPixelSize(11);font.setBold(True)
        p.setFont(font)
        p.setPen(color(t.YELLOW))
        p.drawText(QRectF(23,0,self.width()-25,24),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft,"Oppdatering")

class SpeedGraph(QWidget):
    def __init__(self):
        super().__init__()
        self.samples=[]
        self.setMinimumHeight(116)
        self.setAccessibleName("Graf over nedlastingshastighet")
    def set_samples(self, samples):
        values=list(samples[-180:])
        if values != self.samples:
            self.samples=values
            self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r=QRectF(self.rect()).adjusted(5,7,-50,-25)
        p.setFont(QFont(t.FONT,8))
        max_y=max(1.,max(self.samples,default=0.))
        for f in (0,.5,1):
            y=r.bottom()-r.height()*f
            p.setPen(QPen(color(t.BORDER,145),1))
            p.drawLine(QPointF(r.left(),y),QPointF(r.right(),y))
            p.setPen(color(t.MUTED))
            p.drawText(QRectF(r.right()+5,y-8,43,16),Qt.AlignmentFlag.AlignVCenter,f"{max_y*f:.1f}")
        if len(self.samples)>1:
            path=QPainterPath()
            for i,s in enumerate(self.samples):
                pt=QPointF(r.left()+r.width()*i/max(1,len(self.samples)-1),r.bottom()-r.height()*s/max_y)
                if i==0:path.moveTo(pt)
                else:path.lineTo(pt)
            fill=QPainterPath(path)
            fill.lineTo(r.bottomRight());fill.lineTo(r.bottomLeft());fill.closeSubpath()
            gradient=QLinearGradient(r.topLeft(),r.bottomLeft())
            gradient.setColorAt(0,color(t.ACCENT_LIGHT,90))
            gradient.setColorAt(1,color(t.ACCENT_LIGHT,0))
            p.fillPath(fill,gradient)
            p.setPen(QPen(color(t.ACCENT_LIGHT),2))
            p.drawPath(path)
        else:
            p.setPen(color(t.MUTED))
            p.drawText(r,Qt.AlignmentFlag.AlignCenter,"Venter på hastighetsmålinger" if not self.samples else "Samler målinger …")
        p.setPen(color(t.MUTED))
        p.drawText(QRectF(r.right()+5,r.bottom()+10,45,15),Qt.AlignmentFlag.AlignLeft,"MB/s")

class StartupOverlay(QWidget):
    """Brief logo reveal inside the real window; no blocking event loop."""
    def __init__(self,parent,icon_path):
        super().__init__(parent)
        self.icon=QIcon(str(icon_path))
        self.phase=0.
        self.anim=QVariantAnimation(self)
        self.anim.setDuration(1250)
        self.anim.setStartValue(0.)
        self.anim.setEndValue(1.)
        self.anim.valueChanged.connect(self._phase)
        self.anim.finished.connect(self.finish)
    def start(self):
        self.setGeometry(self.parentWidget().rect())
        self.show();self.raise_()
        self.anim.start()
    def finish(self):
        self.hide()
        self.deleteLater()
    def _phase(self,phase):
        self.phase=float(phase)
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(),color(t.BG))
        x,y=self.width()/2,self.height()/2-36
        phase=self.phase
        ease=1-(1-min(1,phase*2.5))**3
        radial(p,self.rect(),x,y,220+ease*45,t.ELEKTRA_GREEN,50+ease*45)
        p.setOpacity(min(1,phase*6))
        size=round(74+34*ease)
        pix=self.icon.pixmap(size,size)
        p.drawPixmap(round(x-size/2),round(y-size/2),pix)
        font=QFont(t.FONT);font.setPixelSize(30);font.setBold(True)
        p.setFont(font);p.setPen(color(t.TEXT))
        p.drawText(QRectF(0,y+66,self.width(),42),Qt.AlignmentFlag.AlignCenter,"ELEKTRA")
        font.setPixelSize(13);font.setBold(False);p.setFont(font);p.setPen(color(t.MUTED))
        p.drawText(QRectF(0,y+110,self.width(),25),Qt.AlignmentFlag.AlignCenter,"LAUNCHER")
        bar=QRectF(x-75,y+159,150,3)
        p.fillRect(bar,color(t.BORDER))
        p.fillRect(QRectF(bar.x(),bar.y(),bar.width()*phase,bar.height()),color(t.ACCENT_LIGHT))
        if phase>.85:
            p.setOpacity((phase-.85)/.15)
            p.fillRect(self.rect(),color(t.BG))
    def mousePressEvent(self,event):
        self.anim.stop()
        self.finish()
