"""Koyu tema, turuncu vurgu. Renkler tek yerde; arayüz Qt'nin yazılım (işlemci) çizimiyle
çizilir, ekran kartı sürücüsüne bağlı değildir. Yazılar nokta (pt) cinsinden: Windows ölçeği
(%100/%125/%150) ne olursa olsun keskin kalır."""
import ctypes
import sys

ZEMIN = "#0d0d10"
PANEL = "#141418"
PANEL_ACIK = "#1d1d23"
CIZGI = "#2a2a32"
YAZI = "#f4f4f6"
YAZI_SOLUK = "#9b9ba6"
TURUNCU = "#ff7a1a"
TURUNCU_ACIK = "#ff9a4d"
TURUNCU_KOYU = "#3a2210"
UYARI = "#ffc04d"

YAZI_TIPI = "Segoe UI Variable Text, Segoe UI"
# Her ad ayrı tırnakta olmalı: tek tırnakta tüm liste tek ad sayılıp Tahoma'ya düşüyordu
_YAZI_CSS = ", ".join(f'"{ad.strip()}"' for ad in YAZI_TIPI.split(","))

STIL = f"""
* {{ font-family: {_YAZI_CSS}; }}
QMainWindow, #merkez {{ background: {ZEMIN}; }}
#alt {{ background: {PANEL}; border-top: 1px solid {CIZGI}; }}

QLabel {{ color: {YAZI}; font-size: 10pt; }}
QLabel#zaman {{ color: {YAZI}; font-size: 10pt; font-weight: 600; }}
QLabel#zamanToplam {{ color: {YAZI_SOLUK}; font-size: 10pt; }}
QLabel#durum {{ color: {YAZI_SOLUK}; font-size: 9pt; }}
QLabel#durum[uyari="true"] {{ color: {UYARI}; }}

QToolButton {{ background: transparent; border: none; border-radius: 8px; padding: 6px; color: {YAZI}; }}
QToolButton:hover {{ background: {PANEL_ACIK}; }}
QToolButton:pressed {{ background: {CIZGI}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QToolButton#oynat {{ background: {TURUNCU}; border-radius: 20px; padding: 8px; }}
QToolButton#oynat:hover {{ background: {TURUNCU_ACIK}; }}

QPushButton#akici {{ background: {PANEL_ACIK}; color: {YAZI_SOLUK}; border: 1px solid {CIZGI};
    border-radius: 14px; padding: 5px 14px; font-size: 9pt; font-weight: 600; }}
QPushButton#akici:hover {{ border-color: {TURUNCU}; color: {YAZI}; }}
QPushButton#akici:checked {{ background: {TURUNCU_KOYU}; color: {TURUNCU_ACIK}; border-color: {TURUNCU}; }}

QSlider#ses::groove:horizontal {{ height: 4px; background: {CIZGI}; border-radius: 2px; }}
QSlider#ses::sub-page:horizontal {{ background: {YAZI}; border-radius: 2px; }}
QSlider#ses::handle:horizontal {{ width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; background: {YAZI}; }}
QSlider#ses::handle:horizontal:hover {{ background: {TURUNCU}; }}

QMenu {{ background: {PANEL}; color: {YAZI}; border: 1px solid {CIZGI}; border-radius: 10px; padding: 6px;
    font-size: 10pt; }}
QMenu::item {{ padding: 7px 28px 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {PANEL_ACIK}; color: {TURUNCU_ACIK}; }}
QMenu::item:disabled {{ color: {YAZI_SOLUK}; }}
QMenu::separator {{ height: 1px; background: {CIZGI}; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; margin-left: 4px; }}
QMenu::indicator:checked {{ image: none; background: {TURUNCU}; border-radius: 7px; border: 3px solid {PANEL}; }}
QMenu::right-arrow {{ width: 8px; }}

QToolTip {{ background: {PANEL_ACIK}; color: {YAZI}; border: 1px solid {CIZGI}; border-radius: 6px;
    padding: 4px 8px; font-size: 9pt; }}
QFileDialog {{ background: {PANEL}; }}
"""


def koyu_baslik(pencere):
    """Windows 10/11 başlık çubuğunu koyu yap (DWM); desteklenmezse sessizce geç."""
    if sys.platform != "win32":
        return
    try:
        deger = ctypes.c_int(1)
        for nitelik in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (yeni / eski Windows 10)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(int(pencere.winId()), nitelik,
                                                          ctypes.byref(deger), ctypes.sizeof(deger)) == 0:
                break
    except Exception:  # noqa: BLE001
        pass


def tam_ekran_kenarligi_kur(pencere):
    """Tam ekranda 1 piksel kenarlık (Qt'nin setHasBorderInFullScreen'i; Python'da yok, pencere özelliğiyle açılır).

    Kenarlıksız pencere monitörü birebir kaplayınca sürücü/DWM onu "özel tam ekran" sayıp ekran modunu
    değiştiriyor: tam ekrana geçişte monitör kapanmış gibi kısa bir siyah ekran. Kenarlık iç alanı 1 piksel
    küçültür, bu algılama tetiklenmez. Kenarlığı dışarıdan (WS_BORDER) eklemek olmaz: Qt boyut ekranla
    tutmayınca tam ekrandan çıkıldı sanıyor (çift tıkla küçülmüyor, çubuk gelmiyordu).
    Qt bu özelliği yalnızca yerel pencere oluşurken okur: alt pencereler (mpv) oluşmadan, __init__ başında çağrılmalı.
    """
    if sys.platform != "win32":
        return
    pencere.winId()
    w = pencere.windowHandle()
    w.setProperty("_q_has_border_in_fullscreen", True)
    w.destroy()  # gösterilince bu özellikle yeniden oluşur


def tam_ekran_kenarligi(pencere, acik):
    """Windows 11: tam ekrandayken kenarlık siyah ve köşeler düz olsun (görünmesin); çıkınca varsayılan."""
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.c_void_p(int(pencere.winId()))
        # DWMWA_BORDER_COLOR (siyah / varsayılan), DWMWA_WINDOW_CORNER_PREFERENCE (düz / varsayılan)
        for nitelik, deger in ((34, 0x00000000 if acik else 0xFFFFFFFF), (33, 1 if acik else 0)):
            d = ctypes.c_uint(deger)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, nitelik, ctypes.byref(d), ctypes.sizeof(d))
        # kenarı yeniden çizdir: açıkken kenar_boya siyaha boyar, kapalıyken Windows varsayılanı
        ctypes.windll.user32.RedrawWindow(hwnd, None, None, 0x0401)  # RDW_INVALIDATE | RDW_FRAME
    except Exception:  # noqa: BLE001
        pass


WM_NCPAINT, WM_NCACTIVATE = 0x0085, 0x0086


def kenar_boya(pencere, mesaj):
    """Tam ekrandaki 1 piksel kenarlığı (WS_BORDER) siyaha boya. Windows onu sistemin gri çerçeve rengiyle
    (COLOR_WINDOWFRAME, 100,100,100) çiziyor, DWM kenarlık rengi buna etki etmiyor. Stil değiştirilmez,
    yalnızca çizim yerine geçilir. nativeEvent'ten çağrılır; mesajı karşıladıysa (True, sonuç) döner."""
    if sys.platform != "win32" or not pencere.isFullScreen():
        return None
    from ctypes import wintypes
    msg = wintypes.MSG.from_address(int(mesaj))
    if msg.message not in (WM_NCPAINT, WM_NCACTIVATE):
        return None
    try:
        u32, gdi = ctypes.windll.user32, ctypes.windll.gdi32
        u32.GetWindowDC.restype = gdi.GetStockObject.restype = ctypes.c_void_p  # 64 bit tutamaçlar kırpılmasın
        u32.FrameRect.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.RECT), ctypes.c_void_p)
        u32.ReleaseDC.argtypes = (wintypes.HWND, ctypes.c_void_p)
        hwnd = wintypes.HWND(msg.hWnd)
        r = wintypes.RECT()
        u32.GetWindowRect(hwnd, ctypes.byref(r))
        r = wintypes.RECT(0, 0, r.right - r.left, r.bottom - r.top)
        dc = u32.GetWindowDC(hwnd)
        if dc:
            u32.FrameRect(dc, ctypes.byref(r), gdi.GetStockObject(4))  # BLACK_BRUSH
            u32.ReleaseDC(hwnd, dc)
    except Exception:  # noqa: BLE001
        return None
    return True, (1 if msg.message == WM_NCACTIVATE else 0)
