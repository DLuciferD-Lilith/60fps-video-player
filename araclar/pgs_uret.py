"""Test için küçük bir PGS (Blu-ray resim altyazısı, .sup) dosyası üretir.

İki altyazı: 125-140 sn alt-orta sarı "PGS ALTYAZI TESTİ", 141-150 sn sol üst beyaz "SOL ÜST".
Tuval 1920x1080 (Blu-ray'lerdeki gibi); oynatıcı bunu videonun boyutuna ölçekler.
    python araclar/pgs_uret.py cikti.sup
"""
import struct
import sys

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication

TW, TH = 1920, 1080
# Palet (Y, Cr, Cb, Alfa), BT.709: 0 şeffaf, 1 siyah kontur, 2 sarı, 3 beyaz
PALET = [(16, 128, 128, 0), (16, 128, 128, 255), (198, 152, 28, 255), (235, 128, 128, 255)]


def bitmap(metin, renk_no):
    """Metni konturlu çizip palet numaralarından oluşan satırlar döndürür."""
    yazi = QFont("Segoe UI", 1)
    yazi.setPixelSize(64)
    yazi.setBold(True)
    yol = QPainterPath()
    yol.addText(QPointF(12, 76), yazi, metin)
    w = int(yol.boundingRect().right()) + 16
    img = QImage(w, 96, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setPen(QPen(QColor(0, 0, 255), 10, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(yol)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 0, 0))
    p.drawPath(yol)
    p.end()
    satirlar = []
    for y in range(img.height()):
        satir = []
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            satir.append(renk_no if c.red() > 128 else (1 if c.blue() > 128 else 0))
        satirlar.append(satir)
    return img.width(), img.height(), satirlar


def rle(satirlar):
    b = bytearray()
    for satir in satirlar:
        i = 0
        while i < len(satir):
            c, n = satir[i], 1
            while i + n < len(satir) and satir[i + n] == c and n < 16383:
                n += 1
            if c == 0:
                b += bytes([0, n]) if n < 64 else bytes([0, 0x40 | n >> 8, n & 0xFF])
            elif n < 3:
                b += bytes([c] * n)
            elif n < 64:
                b += bytes([0, 0x80 | n, c])
            else:
                b += bytes([0, 0xC0 | n >> 8, n & 0xFF, c])
            i += n
        b += b"\x00\x00"
    return bytes(b)


def segment(pts, tur, veri):
    return b"PG" + struct.pack(">IIBH", int(pts * 90000), 0, tur, len(veri)) + veri


def goster(pts, no, x, y, w, h, veri):
    pcs = struct.pack(">HHBHBBBB", TW, TH, 0x10, no, 0x80, 0, 0, 1) + struct.pack(">HBBHH", 0, 0, 0, x, y)
    wds = struct.pack(">BBHHHH", 1, 0, x, y, w, h)
    pds = struct.pack(">BB", 0, 0) + b"".join(struct.pack(">BBBBB", i, *e) for i, e in enumerate(PALET))
    ods = struct.pack(">HBB", 0, 0, 0xC0) + struct.pack(">I", len(veri) + 4)[1:] + struct.pack(">HH", w, h) + veri
    return (segment(pts, 0x16, pcs) + segment(pts, 0x17, wds) + segment(pts, 0x14, pds)
            + segment(pts, 0x15, ods) + segment(pts, 0x80, b""))


def temizle(pts, no, x, y, w, h):
    pcs = struct.pack(">HHBHBBBB", TW, TH, 0x10, no, 0x00, 0, 0, 0)
    wds = struct.pack(">BBHHHH", 1, 0, x, y, w, h)
    return segment(pts, 0x16, pcs) + segment(pts, 0x17, wds) + segment(pts, 0x80, b"")


def main():
    app = QApplication([])  # noqa: F841 (silinirse Qt çöker)
    cikti = bytearray()
    for no, (bas, son, metin, renk, konum) in enumerate((
            (125.0, 140.0, "PGS ALTYAZI TESTİ", 2, "alt"),
            (141.0, 150.0, "SOL ÜST", 3, "ust"))):
        w, h, satirlar = bitmap(metin, renk)
        x, y = ((TW - w) // 2, TH - h - 60) if konum == "alt" else (60, 60)
        cikti += goster(bas, no * 2, x, y, w, h, rle(satirlar))
        cikti += temizle(son, no * 2 + 1, x, y, w, h)
    open(sys.argv[1], "wb").write(cikti)
    print(f"{sys.argv[1]}: {len(cikti)} bayt")


if __name__ == "__main__":
    main()
