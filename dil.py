"""Arayüz dili: Türkçe / İngilizce. Metinler kodda yan yana durur: t("Kapalı", "Off").

Ayar "dil": "oto" (Windows'un arayüz diline göre: Türkçe ise Türkçe, değilse İngilizce), "tr" ya da "en".
Dil açılışta bir kez kurulur; değiştirilince menüler hemen, düğme ve ipuçları yeniden başlatınca değişir.
"""
import ctypes

DIL = "tr"


def windows_dili():
    try:
        kod = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF  # birincil dil kimliği
    except (AttributeError, OSError):
        return "tr"
    return "tr" if kod == 0x1F else "en"


def kur(secim):
    global DIL
    DIL = secim if secim in ("tr", "en") else windows_dili()


def t(tr, en):
    return en if DIL == "en" else tr
