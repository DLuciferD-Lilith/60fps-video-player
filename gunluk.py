"""Günlük: %LOCALAPPDATA%\\AkiciOynatici\\gunluk.txt (program konsolsuz çalışır; hatalar burada görülür)."""
import logging
import sys
import threading
from logging.handlers import RotatingFileHandler

from settings import AYAR_KLASORU

GUNLUK_DOSYASI = AYAR_KLASORU / "gunluk.txt"
log = logging.getLogger("akici")


def kur():
    AYAR_KLASORU.mkdir(parents=True, exist_ok=True)
    el = RotatingFileHandler(GUNLUK_DOSYASI, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    el.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    log.addHandler(el)
    log.setLevel(logging.INFO)

    def yakalanmamis(tur, deger, iz):
        log.error("Yakalanmamış hata", exc_info=(tur, deger, iz))
    sys.excepthook = yakalanmamis
    threading.excepthook = lambda a: log.error("İş parçacığı hatası (%s)", a.thread.name if a.thread else "?",
                                                exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
