"""Akıcı Oynatıcı: 24 fps videoları yapay zekâ ile 48/60 fps oynatır.

Çalıştırma: runtime\\vs\\pythonw.exe main.py [video]
"""
import sys
from pathlib import Path

# Taşınabilir Python (._pth dosyası) betik klasörünü yola eklemez
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ctypes  # noqa: E402
import getpass  # noqa: E402

from PySide6.QtCore import QByteArray, Qt  # noqa: E402
from PySide6.QtGui import QFont, QGuiApplication, QIcon  # noqa: E402
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import dil  # noqa: E402
import gunluk  # noqa: E402
from player_ui import Pencere  # noqa: E402
from settings import Ayarlar  # noqa: E402


# Tek oynatıcı: ikinci açılış videoyu çalışan pencereye gönderip kapanır
SUNUCU_ADI = "AkiciOynatici-" + "".join(c if c.isalnum() else "_" for c in getpass.getuser())


def calisana_gonder(yol):
    """Çalışan bir oynatıcı varsa dosyayı ona gönder (True). Yoksa False."""
    soket = QLocalSocket()
    soket.connectToServer(SUNUCU_ADI)
    if not soket.waitForConnected(500):
        return False
    try:  # çalışan pencere öne gelebilsin (Windows ön plan kısıtı)
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
    except Exception:  # noqa: BLE001
        pass
    soket.write(QByteArray((yol or "").encode("utf-8")))
    soket.flush()
    soket.waitForBytesWritten(1000)
    soket.disconnectFromServer()
    if soket.state() != QLocalSocket.LocalSocketState.UnconnectedState:
        soket.waitForDisconnected(1000)
    return True


def sunucu_kur(pencere):
    """Sonraki açılışlardan gelen dosyaları bu pencerede aç."""
    sunucu = QLocalServer(pencere)
    if not sunucu.listen(SUNUCU_ADI):
        QLocalServer.removeServer(SUNUCU_ADI)  # çökmüş eski süreçten kalan ad
        if not sunucu.listen(SUNUCU_ADI):
            gunluk.log.warning("Tek oynatıcı sunucusu kurulamadı: %s", sunucu.errorString())
            return None

    def baglanti():
        while sunucu.hasPendingConnections():
            soket = sunucu.nextPendingConnection()
            veri = bytearray()
            soket.readyRead.connect(lambda s=soket: veri.extend(bytes(s.readAll())))

            def bitti(s=soket):
                veri.extend(bytes(s.readAll()))
                s.deleteLater()
                gelen(veri.decode("utf-8", "replace").strip())
            soket.disconnected.connect(bitti)

    def gelen(yol):
        gunluk.log.info("Başka açılıştan gelen dosya: %s", yol or "(yok)")
        durum = pencere.windowState()
        if durum & Qt.WindowState.WindowMinimized:
            pencere.setWindowState(durum & ~Qt.WindowState.WindowMinimized)
        pencere.show()
        pencere.raise_()
        pencere.activateWindow()
        try:
            ctypes.windll.user32.SetForegroundWindow(int(pencere.winId()))
        except Exception:  # noqa: BLE001
            pass
        if yol:
            pencere.ac(yol)

    sunucu.newConnection.connect(baglanti)
    return sunucu


def main():
    gunluk.kur()
    gunluk.log.info("Akıcı Oynatıcı başladı: %s", sys.argv[1:])
    # Windows ölçeği (%125, %150…) kesirli olsa da yuvarlamadan uygula: yazılar ve ikonlar keskin kalır.
    # Arayüz Qt'nin yazılım çizimiyle (işlemci) çizilir; yalnızca 4K video alanı ekran kartını kullanır.
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    ilk = sys.argv[1] if len(sys.argv) > 1 else None
    if calisana_gonder(ilk):
        gunluk.log.info("Çalışan oynatıcıya gönderildi, bu süreç kapanıyor")
        return
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "ui" / "uygulama_ikonu.ico")))
    try:  # görev çubuğunda Python simgesi değil kendi ikonumuz görünsün
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AkiciOynatici.Oynatici")
    except Exception:  # noqa: BLE001
        pass
    yazi = QFont("Segoe UI Variable Text")
    yazi.setPointSizeF(10)
    yazi.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    app.setFont(yazi)
    ayarlar = Ayarlar()
    dil.kur(ayarlar["dil"])
    app.setApplicationName(dil.program_adi())
    pencere = Pencere(ayarlar, ilk)
    sunucu = sunucu_kur(pencere)  # noqa: F841  (pencereye bağlı, açık kalmalı)
    pencere.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
