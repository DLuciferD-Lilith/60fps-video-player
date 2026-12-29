"""Özel çizilen kontroller: ilerleme çubuğu (tıklanan yere atlar, üzerinde zaman balonu gösterir)."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QWidget

from ui.tema import CIZGI, PANEL_ACIK, TURUNCU, YAZI, YAZI_TIPI


def zaman_yazi(s):
    if s is None:
        return "--:--"
    s = max(0, int(s))
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


class ZamanCubugu(QWidget):
    atla = Signal(float)   # saniye

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.konum, self.sure = 0.0, 0.0
        self.fare_x = None          # üzerindeyken imleç konumu
        self.surukle = False

    def guncelle(self, konum, sure):
        if self.surukle:
            return
        self.konum, self.sure = konum or 0.0, sure or 0.0
        self.update()

    def _oran(self, x):
        kenar = 8
        return min(max((x - kenar) / max(1, self.width() - 2 * kenar), 0.0), 1.0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        kenar, w = 8, self.width() - 16
        etkin = self.fare_x is not None or self.surukle
        kalinlik = 6 if etkin else 4
        y = self.height() - 9
        ray = QRectF(kenar, y - kalinlik / 2, w, kalinlik)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(CIZGI))
        p.drawRoundedRect(ray, kalinlik / 2, kalinlik / 2)
        oran = self.konum / self.sure if self.sure else 0
        if self.fare_x is not None and not self.surukle:   # imlecin göstereceği yer (soluk)
            p.setBrush(QColor(255, 255, 255, 40))
            p.drawRoundedRect(QRectF(kenar, ray.y(), w * self._oran(self.fare_x), kalinlik), kalinlik / 2, kalinlik / 2)
        p.setBrush(QColor(TURUNCU))
        p.drawRoundedRect(QRectF(kenar, ray.y(), w * oran, kalinlik), kalinlik / 2, kalinlik / 2)
        if etkin:
            p.setBrush(QColor(YAZI))
            p.drawEllipse(QPointF(kenar + w * oran, y), 7, 7)
        if self.fare_x is not None and self.sure:            # zaman balonu
            metin = zaman_yazi(self._oran(self.fare_x) * self.sure)
            yazi = QFont(YAZI_TIPI.split(",")[0])
            yazi.setPointSizeF(8.5)
            yazi.setWeight(QFont.Weight.DemiBold)
            p.setFont(yazi)
            fm = QFontMetricsF(yazi)
            bw, bh = fm.horizontalAdvance(metin) + 14, fm.height() + 4
            bx = min(max(self.fare_x - bw / 2, 0), self.width() - bw)
            p.setBrush(QColor(PANEL_ACIK))
            p.drawRoundedRect(QRectF(bx, 0, bw, bh), 5, 5)
            p.setPen(QColor(YAZI))
            p.drawText(QRectF(bx, 0, bw, bh), Qt.AlignmentFlag.AlignCenter, metin)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.sure:
            self.surukle = True
            self.konum = self._oran(e.position().x()) * self.sure
            self.update()

    def mouseMoveEvent(self, e):
        self.fare_x = e.position().x()
        if self.surukle and self.sure:
            self.konum = self._oran(self.fare_x) * self.sure
        self.update()

    def mouseReleaseEvent(self, e):
        if self.surukle:
            self.surukle = False
            self.atla.emit(self._oran(e.position().x()) * self.sure)

    def leaveEvent(self, _):
        self.fare_x = None
        self.update()
