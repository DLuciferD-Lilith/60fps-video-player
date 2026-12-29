"""Arayüz dili: Türkçe / İngilizce. Metinler kodda yan yana durur: t("Kapalı", "Off").

Ayar "dil": "oto" (kurulumda seçilen dil; yoksa Windows'un arayüz dili: Türkçe ise Türkçe, değilse İngilizce), "tr" ya da "en".
Dil açılışta bir kez kurulur; değiştirilince menüler hemen, düğme ve ipuçları yeniden başlatınca değişir.
"""
import ctypes
from pathlib import Path

DIL = "tr"
KURULUM_DILI = Path(__file__).resolve().parent / "kurulum_dili.txt"   # kurulum sihirbazı yazar: "tr" / "en"


def windows_dili():
    try:
        kod = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF  # birincil dil kimliği
    except (AttributeError, OSError):
        return "tr"
    return "tr" if kod == 0x1F else "en"


def otomatik_dil():
    try:
        kod = KURULUM_DILI.read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        kod = ""
    return kod if kod in ("tr", "en") else windows_dili()


def kur(secim):
    global DIL
    DIL = secim if secim in ("tr", "en") else otomatik_dil()


def program_adi():
    return t("Akıcı Oynatıcı", "60 FPS Video Player")


def t(tr, en):
    return en if DIL == "en" else tr
