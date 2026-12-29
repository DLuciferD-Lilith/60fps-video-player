"""Çizgi ikonlar (SVG). Her ekran ölçeğinde keskin çizilir: Qt SVG'yi istenen piksel
yoğunluğunda yeniden rasterleştirir, bulanık bit eşlem büyütmesi olmaz."""
from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QIconEngine, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ui.tema import YAZI

_IZLER = {
    "oynat": '<path d="M8 5.5v13l10.5-6.5z" fill="{r}" stroke="none"/>',
    "duraklat": '<rect x="6.5" y="5" width="4" height="14" rx="1.2" fill="{r}" stroke="none"/>'
                '<rect x="13.5" y="5" width="4" height="14" rx="1.2" fill="{r}" stroke="none"/>',
    "geri10": '<path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 4v4h4"/>'
              '<text x="12" y="15.5" font-size="7.5" font-family="Segoe UI" font-weight="700" fill="{r}" '
              'stroke="none" text-anchor="middle">10</text>',
    "ileri10": '<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4v4h-4"/>'
               '<text x="12" y="15.5" font-size="7.5" font-family="Segoe UI" font-weight="700" fill="{r}" '
               'stroke="none" text-anchor="middle">10</text>',
    "onceki": '<path d="M6 5.5v13"/><path d="M18 5.5v13L9 12z" fill="{r}"/>',
    "sonraki": '<path d="M18 5.5v13"/><path d="M6 5.5v13L15 12z" fill="{r}"/>',
    "klasor": '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "altyazi": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 11h4M13 11h4M7 15h7M16 15h1"/>',
    "ses_izi": '<path d="M4 14v-4M8 17V7M12 20V4M16 16V8M20 13v-2"/>',
    "ses": '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z" fill="{r}"/><path d="M15.5 9a4 4 0 0 1 0 6"/>'
           '<path d="M18 6.5a7.5 7.5 0 0 1 0 11"/>',
    "sessiz": '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z" fill="{r}"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>',
    "ayar": '<circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4'
            'M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/>',
    "efekt": '<path d="M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1"/>'
             '<circle cx="15" cy="7" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="17" r="2"/>',
    "tamekran":'<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "kucult": '<path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/>',
}


class _SvgMotoru(QIconEngine):
    def __init__(self, svg: bytes):
        super().__init__()
        self.svg = svg

    def paint(self, painter, rect, mode, state):
        QSvgRenderer(QByteArray(self.svg)).render(painter, QRectF(rect))

    def pixmap(self, size, mode, state):
        # size zaten aygıt pikseli cinsinden gelir (yüksek DPI'de büyük): keskin çizim
        pm = QPixmap(size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint(p, pm.rect(), mode, state)
        p.end()
        return pm

    def clone(self):
        return _SvgMotoru(self.svg)


def ikon(ad: str, renk: str = YAZI) -> QIcon:
    govde = _IZLER[ad].replace("{r}", renk)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{renk}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{govde}</svg>').encode()
    return QIcon(_SvgMotoru(svg))


IKON_BOYUT = QSize(22, 22)
