"""Oynatıcı penceresi: video alanı, modern alt kontrol çubuğu, altyazı/ses/akıcılık menüleri, sağ tık."""
import ctypes
import functools
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCursor, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton,
                             QSlider, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

import dil
from dil import t
from gunluk import log
from gpu4k.donanim import akicilik_destegi
from mpv_engine import ALTYAZI_UZANTI, GPU, MpvMotor, gpu_parametreleri
from ui import menuler
from ui.ikonlar import IKON_BOYUT, ikon
from ui.kontroller import ZamanCubugu, zaman_yazi
from ui.tema import (STIL, TURUNCU, YAZI_SOLUK, kenar_boya, koyu_baslik, tam_ekran_kenarligi,
                     tam_ekran_kenarligi_kur)

VIDEO_UZANTILARI = "*.mkv *.mp4 *.avi *.mov *.webm *.m2ts *.ts *.wmv *.flv *.m4v"
ALTYAZI_DESEN = " ".join(f"*{u}" for u in sorted(ALTYAZI_UZANTI))
VIDEO_UZANTI_KUME = {d[1:] for d in VIDEO_UZANTILARI.split()}

try:  # Gezgin'in sıralaması: "Bölüm 2" "Bölüm 10"dan önce gelir
    _dogal = ctypes.windll.shlwapi.StrCmpLogicalW
    _dogal.argtypes, _dogal.restype = (ctypes.c_wchar_p, ctypes.c_wchar_p), ctypes.c_int
    _SIRA = functools.cmp_to_key(lambda a, b: _dogal(a.name, b.name))
except (AttributeError, OSError):
    _SIRA = lambda y: y.name.lower()  # noqa: E731


def klasordeki_videolar(yol):
    """Videonun klasöründeki tüm videolar, Gezgin'deki ad sırasıyla."""
    try:
        return sorted((y for y in Path(yol).parent.iterdir() if y.suffix.lower() in VIDEO_UZANTI_KUME and y.is_file()),
                      key=_SIRA)
    except OSError:
        return []


class Karsilama(QWidget):
    """Video açılmamışken gösterilen ekran."""

    def __init__(self, ac):
        super().__init__()
        self.setStyleSheet("background: #0d0d10;")
        v = QVBoxLayout(self)
        v.addStretch(1)
        simge = QLabel()
        simge.setPixmap(ikon("oynat", TURUNCU).pixmap(64, 64))
        simge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.baslik = baslik = QLabel(dil.program_adi())
        baslik.setStyleSheet("font-size: 20pt; font-weight: 600;")
        aciklama = QLabel(t("Videoyu buraya sürükleyip bırakın ya da bir dosya seçin", "Drag and drop a video here or choose a file"))
        aciklama.setStyleSheet(f"color: {YAZI_SOLUK}; font-size: 10.5pt;")
        dugme = QPushButton(t("  Video aç", "  Open video"))
        dugme.setIcon(ikon("klasor"))
        dugme.setIconSize(IKON_BOYUT)
        dugme.setCursor(Qt.CursorShape.PointingHandCursor)
        dugme.setStyleSheet(f"QPushButton {{ background: {TURUNCU}; color: #111; border: none; border-radius: 18px;"
                            " padding: 9px 22px; font-size: 10.5pt; font-weight: 600; }"
                            " QPushButton:hover { background: #ff9a4d; }")
        dugme.clicked.connect(ac)
        for w in (simge, baslik, aciklama):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            v.addWidget(w)
        v.addSpacing(14)
        v.addWidget(dugme, 0, Qt.AlignmentFlag.AlignCenter)
        v.addStretch(1)


class VideoAlani(QWidget):
    """mpv'nin gömüldüğü alan. mpv gömülünce kendi penceresini devre dışı bırakıyor (EnableWindow 0, seçenekten
    bağımsız): gerçek fare olayları mpv'ye hiç ulaşmıyor, bu yerel pencereye geliyor. Tık, tekerlek, imleç burada."""
    tik = Signal()
    sag_tik = Signal()
    tekerlek = Signal(int)
    fare_hareket = Signal()

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setStyleSheet("background: black;")
        self.setMouseTracking(True)
        self._son_konum = None
        # İmleç 2 sn hareketsiz kalınca gizlenir
        self.imlec_gizle = QTimer(self, singleShot=True, interval=2000,
                                  timeout=lambda: self.setCursor(Qt.CursorShape.BlankCursor))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.tik.emit()
        elif e.button() == Qt.MouseButton.RightButton:
            self.sag_tik.emit()

    # Windows ikinci tıkı çift tık olarak verir; çift tıkı Pencere zamanlar, burada tık sayılır
    mouseDoubleClickEvent = mousePressEvent

    def wheelEvent(self, e):
        self.tekerlek.emit(1 if e.angleDelta().y() > 0 else -1)

    def mouseMoveEvent(self, e):
        konum = e.globalPosition().toPoint()
        if konum == self._son_konum:   # imleç değişince Windows aynı yerde sahte hareket gönderebiliyor
            return
        self._son_konum = konum
        self.unsetCursor()
        self.imlec_gizle.start()
        self.fare_hareket.emit()

    def leaveEvent(self, e):
        self.imlec_gizle.stop()
        self.unsetCursor()
        self._son_konum = None
        super().leaveEvent(e)


class Pencere(QMainWindow):
    mpv_mesaji = Signal(str)
    gpu_baslat_sinyal = Signal(str)
    gpu_bitir_sinyal = Signal()
    gpu_hazir_sinyal = Signal(object, str, int)   # (Uretici ya da None, hata metni, istek no)
    altyazi_sinyal = Signal(str)
    bildirim_sinyal = Signal(str)
    bitti_sinyal = Signal()

    def __init__(self, ayarlar, ilk_dosya=None):
        super().__init__()
        tam_ekran_kenarligi_kur(self)  # tam ekrana geçişte monitör kararmasın (mpv penceresinden önce)
        self.ayarlar = ayarlar
        dil.kur(ayarlar["dil"])
        self._baslik_yaz()
        self.resize(1280, 780)
        self.setMinimumSize(720, 420)
        self.setStyleSheet(STIL)
        self.setAcceptDrops(True)

        # Video alanı: mpv buraya kendi penceresini açar
        self.video = VideoAlani()
        self.video.tik.connect(self._video_tik)
        self.video.sag_tik.connect(self.sag_tik)
        self.video.fare_hareket.connect(self._fare_oynadi)
        self.video.tekerlek.connect(lambda adim: self.motor.p.command_async("add", "volume", 5 * adim))

        # Yığın: karşılama / mpv görüntüsü / 4K modunda ekran kartı alanı (GpuEkran)
        self.yigin = QStackedWidget()
        self.karsilama = Karsilama(self.dosya_sec)
        self.yigin.addWidget(self.karsilama)
        self.yigin.addWidget(self.video)
        self.gpu = None
        self.gpu_hata = ""
        # Akıcılık hazırlanırken mpv normal görüntüyü gösterir; ilk akıcı kareler hazır olunca ekran değişir
        self._gpu_istek = 0          # her başlat/bitir'de artar: eski hazırlık sonuçları yok sayılır
        self._gpu_t0 = 0.0
        self._gpu_bekle = QTimer(self, interval=15, timeout=self._gpu_hazir_mi)

        self.alt = self._alt_cubuk()
        # Düğmeler/ses çubuğu klavye odağı almasın: tıklandıktan sonra ok tuşlarını onlar yiyordu
        # (sarma yerine ses değişiyor ya da odak başka düğmeye geçiyordu). Tuşları pencere işler.
        for w in self.alt.findChildren(QWidget):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        merkez = QWidget(objectName="merkez")
        lay = QVBoxLayout(merkez)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.yigin, 1)
        lay.addWidget(self.alt)
        self.setCentralWidget(merkez)

        self.motor = MpvMotor(int(self.video.winId()), ayarlar)
        p = self.motor.p
        # mpv penceresine gelebilecek klavye olaylarını arayüze ilet. Fare mpv'ye hiç gelmez (gömülü mpv
        # penceresi devre dışı): tık/çift tık/tekerlek/imleç VideoAlani'nda. mpv'nin fare bağlamaları kapatılır.
        for tus, mesaj in (("f", "tamekran"), ("ESC", "tamekran-cik"), ("a", "akicilik")):
            p.command("keybind", tus, f"script-message akici {mesaj}")
        for tus in ("MBTN_LEFT", "MBTN_LEFT_DBL", "MBTN_RIGHT"):
            p.command("keybind", tus, "ignore")
        self._son_tik = 0.0
        self._cift_tik_sure = QApplication.doubleClickInterval() / 1000
        # Video alanı odaktayken tuşlar mpv'ye gider: pencereyle aynı davransın (mpv'de ↑/↓ 1 dk sarıyordu)
        for tus, mesaj in (("PGDWN", "sonraki"), ("PGUP", "onceki")):
            p.command("keybind", tus, f"script-message akici {mesaj}")
        for tus, komut in (("RIGHT", "seek 5"), ("LEFT", "seek -5"), ("Shift+RIGHT", "seek 30"),
                           ("Shift+LEFT", "seek -30"), ("UP", "add volume 5"), ("DOWN", "add volume -5")):
            p.command("keybind", tus, komut)
        # python-mpv mesajı bytes olarak verir: str'ye çevrilmezse sinyal hata verip mesaj kaybolur
        p.register_message_handler("akici", self._mpv_ham)
        self.mpv_mesaji.connect(self._mpv_mesaj)
        self.motor.gpu_baslat = self.gpu_baslat_sinyal.emit
        self.motor.gpu_bitir = self.gpu_bitir_sinyal.emit
        self.motor.yeniden_basladi = self._gpu_atla
        self.motor.altyazi_degisti = self.altyazi_sinyal.emit
        self.gpu_baslat_sinyal.connect(self._gpu_baslat)
        self.gpu_bitir_sinyal.connect(self._gpu_bitir)
        self.gpu_hazir_sinyal.connect(self._gpu_hazir)
        self.altyazi_sinyal.connect(lambda m: self.gpu and self.gpu.altyazi_ayarla(m, self.ayarlar))
        self.motor.bildirim = self.bildirim_sinyal.emit
        self.bildirim_sinyal.connect(self.bildir)
        self.motor.bitti = self.bitti_sinyal.emit
        self.bitti_sinyal.connect(self._video_bitti)
        self.gizle = QTimer(self, singleShot=True, interval=2500, timeout=self._cubugu_gizle)

        self.zamanlayici = QTimer(self, interval=200, timeout=self._guncelle)
        self.zamanlayici.start()
        self._son_yol = None

        threading.Thread(target=self._onyukle, daemon=True).start()
        if ilk_dosya:
            self.ac(ilk_dosya)

    # --- arayüz parçaları ---
    def _ikon_dugme(self, ad, ipucu, islem=None, menu_kur=None):
        d = QToolButton()
        d.setIcon(ikon(ad))
        d.setIconSize(IKON_BOYUT)
        d.setToolTip(ipucu)
        d.setCursor(Qt.CursorShape.PointingHandCursor)
        if islem:
            d.clicked.connect(islem)
        if menu_kur:
            menu = QMenu(d)
            menu.aboutToShow.connect(lambda: menu_kur(menu, self))
            self._menu_izle(menu)
            d.setMenu(menu)
            d.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        return d

    def _alt_cubuk(self):
        alt = QWidget(objectName="alt")
        v = QVBoxLayout(alt)
        v.setContentsMargins(14, 2, 14, 10)
        v.setSpacing(2)

        self.cubuk = ZamanCubugu()
        self.cubuk.atla.connect(lambda s: self.motor.atla(s, goreli=False))
        v.addWidget(self.cubuk)

        satir = QHBoxLayout()
        satir.setSpacing(4)
        self.oynat = self._ikon_dugme("oynat", t("Oynat / duraklat (Boşluk)", "Play / pause (Space)"), lambda: self.motor.oynat_duraklat())
        self.oynat.setObjectName("oynat")
        geri = self._ikon_dugme("geri10", t("10 sn geri (←: 5 sn)", "Back 10 s (←: 5 s)"), lambda: self.motor.atla(-10))
        ileri = self._ikon_dugme("ileri10", t("10 sn ileri (→: 5 sn)", "Forward 10 s (→: 5 s)"), lambda: self.motor.atla(10))
        self.onceki = self._ikon_dugme("onceki", t("Klasördeki önceki video (Page Up)", "Previous video in folder (Page Up)"),
                                       lambda: self.komsu_video(-1))
        self.sonraki = self._ikon_dugme("sonraki", t("Klasördeki sonraki video (Page Down)", "Next video in folder (Page Down)"),
                                        lambda: self.komsu_video(1))
        self.onceki.setEnabled(False)
        self.sonraki.setEnabled(False)

        self.ses_ikon = self._ikon_dugme("ses", t("Sesi kapat / aç (M)", "Mute / unmute (M)"), lambda: self.motor.p.command_async("cycle", "mute"))
        self.ses = QSlider(Qt.Orientation.Horizontal, objectName="ses")
        self.ses.setRange(0, 150)
        self.ses.setValue(self.ayarlar["ses"])
        self.ses.setFixedWidth(110)
        self.ses.setToolTip(t("Ses (100'ün üstü yükseltme)", "Volume (above 100 = boost)"))
        self.ses.valueChanged.connect(self._ses)

        self.zaman = QLabel("--:--", objectName="zaman")
        self.zaman_toplam = QLabel("/ --:--", objectName="zamanToplam")

        self.durum = QLabel("", objectName="durum")
        self.durum.setMinimumWidth(1)  # metin kısaltılarak sığdırılır, düzeni genişletmesin

        self.akici = QPushButton(objectName="akici", checkable=True)
        self.akici.setCursor(Qt.CursorShape.PointingHandCursor)
        self.akici.setToolTip(t("Yapay zekâ ile ara kare üretimi (A). Ayrıntılar için ⚙ menüsü", "AI frame interpolation (A). See the ⚙ menu for details"))
        self.akici.setChecked(self.ayarlar["akicilik"])
        self.akici.toggled.connect(self._akicilik)
        destek, neden = akicilik_destegi()
        if not destek:  # RTX yoksa düğme gri, oynatıcı normal çalışır
            self.akici.blockSignals(True)
            self.akici.setChecked(False)
            self.akici.blockSignals(False)
            self.akici.setEnabled(False)
            self.akici.setToolTip(t("Bu bilgisayarda desteklenmiyor: ", "Not supported on this computer: ") + neden)
        self._akici_yazi()

        altyazi = self._ikon_dugme("altyazi", t("Altyazı", "Subtitles"), menu_kur=menuler.altyazi_menusu)
        ses_izi = self._ikon_dugme("ses_izi", t("Ses dili ve hoparlör ayarları", "Audio language and speaker settings"), menu_kur=menuler.ses_menusu)
        ayar = self._ikon_dugme("ayar", t("Akıcılık ve dil ayarları", "Smoothing and language settings"), menu_kur=menuler.akicilik_menusu)
        ac = self._ikon_dugme("klasor", t("Video aç (Ctrl+O)", "Open video (Ctrl+O)"), self.dosya_sec)
        self.tam = self._ikon_dugme("tamekran", t("Tam ekran (F / çift tık)", "Full screen (F / double-click)"), self.tam_ekran)
        efekt = self._ikon_dugme("efekt", t("Görüntü ve ses ayarları (renk, keskinlik, bas/tiz, ekolayzer)",
                                            "Picture and sound settings (color, sharpness, bass/treble, equalizer)"),
                                 self.ayar_penceresi_ac)

        for w in (self.onceki, self.oynat, self.sonraki, geri, ileri, self.ses_ikon, self.ses):
            satir.addWidget(w)
        satir.addSpacing(10)
        satir.addWidget(self.zaman)
        satir.addWidget(self.zaman_toplam)
        satir.addSpacing(14)
        satir.addWidget(self.durum, 1)
        for w in (self.akici, altyazi, ses_izi, ayar, ac, self.tam, efekt):
            satir.addWidget(w)
        v.addLayout(satir)

        self.addAction(QAction(self, shortcut=QKeySequence("Ctrl+O"), triggered=self.dosya_sec))
        for kisayol, adim in (("Ctrl++", 0.1), ("Ctrl+=", 0.1), ("Ctrl+-", -0.1)):
            self.addAction(QAction(self, shortcut=QKeySequence(kisayol),
                                   triggered=lambda _=False, a=adim: self.altyazi_stili(
                                       alt_olcek=self.ayarlar["alt_olcek"] + a)))
        return alt

    # --- eylemler ---
    def dosya_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, t("Video aç", "Open video"), self.ayarlar["son_klasor"],
                                             f"{t('Videolar', 'Videos')} ({VIDEO_UZANTILARI});;{t('Tüm dosyalar', 'All files')} (*)")
        if yol:
            self.ac(yol)

    def altyazi_dosyasi_sec(self):
        klasor = str(Path(self.motor.yol).parent) if self.motor.yol else self.ayarlar["son_klasor"]
        yol, _ = QFileDialog.getOpenFileName(self, t("Altyazı dosyası seç", "Choose subtitle file"), klasor,
                                             f"{t('Altyazılar', 'Subtitles')} ({ALTYAZI_DESEN});;{t('Tüm dosyalar', 'All files')} (*)")
        if yol:
            self.motor.altyazi_ekle(yol)
        else:
            log.info("Altyazı seçimi iptal edildi")

    def ac(self, yol):
        self.ayarlar["son_klasor"] = str(Path(yol).parent)
        self.ayarlar.kaydet()
        self.yigin.setCurrentWidget(self.video)
        self.motor.ac(yol)

    def komsu_video(self, yon):
        """Aynı klasörde sıradaki (yon=1) ya da önceki (yon=-1) videoyu aç."""
        if not self.motor.yol:
            return
        videolar = klasordeki_videolar(self.motor.yol)
        simdiki = Path(self.motor.yol)
        try:
            i = videolar.index(simdiki)
        except ValueError:  # dosya silinmiş/taşınmış olabilir: sıradaki adı bul
            i = sum(1 for v in videolar if _SIRA(v) < _SIRA(simdiki)) - (1 if yon > 0 else 0)
        j = i + yon
        if 0 <= j < len(videolar):
            self.ac(str(videolar[j]))
            self.bildir(videolar[j].name, 2)
        else:
            self.bildir(t("Klasördeki son video", "Last video in folder") if yon > 0
                        else t("Klasördeki ilk video", "First video in folder"), 1.5)

    def _video_bitti(self):
        if self.ayarlar["oto_sonraki"] and self.sonraki.isEnabled():
            self.komsu_video(1)

    def oto_sonraki_sec(self, acik):
        self.ayarlar["oto_sonraki"] = acik
        self.ayarlar.kaydet()

    def _komsu_dugmeleri(self):
        videolar = klasordeki_videolar(self.motor.yol) if self.motor.yol else []
        try:
            i = videolar.index(Path(self.motor.yol))
        except ValueError:
            i = -1
        self.onceki.setEnabled(i > 0)
        self.sonraki.setEnabled(0 <= i < len(videolar) - 1)

    def tam_ekran(self):
        if self.isFullScreen():
            self.showNormal()
            tam_ekran_kenarligi(self, False)
            self.alt.show()
            self.tam.setIcon(ikon("tamekran"))
        else:
            self.alt.hide()  # fare oynayınca kısa süreliğine görünür
            self.showFullScreen()
            tam_ekran_kenarligi(self, True)
            self.tam.setIcon(ikon("kucult"))

    def ayar_penceresi_ac(self):
        if getattr(self, "_ayar_penceresi", None) is None:
            from ui.ayar_penceresi import AyarPenceresi
            self._ayar_penceresi = AyarPenceresi(self)
        self._ayar_penceresi.goster()

    def goruntu_uygula(self, orijinal=False):
        """Görüntü ayarını iki yola da uygula (mpv ve 4K/akıcı ekran). orijinal: karşılaştırma için geçici kapalı."""
        from ui import efektler
        g = {} if orijinal else self.ayarlar["goruntu"]
        if orijinal:
            kayitli, self.ayarlar["goruntu"] = self.ayarlar["goruntu"], {}
            self.motor.goruntu_uygula()
            self.ayarlar["goruntu"] = kayitli
        else:
            self.motor.goruntu_uygula()
        if self.gpu:
            self.gpu.goruntu_ayarla(None if efektler.goruntu_notr(g) else efektler.goruntu_parametreleri(g))

    def ses_uygula(self):
        self.motor.ses_uygula()

    def bildir(self, metin, sure=2.5):
        """Ekranda kısa bildirim: 4K modunda kendi çizimimiz, diğerinde mpv'nin ekran yazısı."""
        if self.motor.mod == GPU and self.gpu:
            self.gpu.bildir(metin, sure)
        else:
            self.motor.p.command_async("show-text", metin, int(sure * 1000))

    def sag_tik(self):
        menu = menuler.sag_tik_menusu(self)
        self._menu_izle(menu)
        menu.exec(QCursor.pos())

    def hedef_sec(self, fps):
        self.ayarlar["hedef_fps"] = fps
        self.ayarlar.kaydet()
        self._akici_yazi()
        if self.motor.mod:
            self.motor.yeniden_kur()  # filtreyi yeni ayarla yeniden kur

    def kalite_sec(self, model):
        self.ayarlar["model_4k"] = model
        self.ayarlar.kaydet()
        if self.motor.mod == GPU:
            self.motor.yeniden_kur()

    def _baslik_yaz(self):
        """Pencere başlığı; programın adı da dile göre değişir."""
        yol = self.motor.yol if hasattr(self, "motor") else None
        self.setWindowTitle(f"{Path(yol).name} — {dil.program_adi()}" if yol else dil.program_adi())

    def dil_sec(self, secim):
        self.ayarlar["dil"] = secim
        self.ayarlar.kaydet()
        dil.kur(secim)
        QApplication.instance().setApplicationName(dil.program_adi())
        self._baslik_yaz()
        self.karsilama.baslik.setText(dil.program_adi())
        self._akici_yazi()  # menüler zaten her açılışta yeniden kuruluyor
        self.bildir(t("Dil değişti; tamamı yeniden başlatınca uygulanır",
                      "Language changed; restart to apply everywhere"), 3)

    def altyazi_stili(self, **degisiklik):
        self.motor.altyazi_stili(**degisiklik)
        if self.gpu:
            self.gpu.altyazi_ayarla(self.gpu.altyazi, self.ayarlar)
        self.bildir(t("Altyazı boyutu", "Subtitle size") + ": " + t(f"%{self.ayarlar['alt_olcek'] * 100:.0f}", f"{self.ayarlar['alt_olcek'] * 100:.0f}%"), 1.2)

    def _mpv_ham(self, *a):
        """mpv iş parçacığında çağrılır."""
        self.mpv_mesaji.emit((a[0].decode() if isinstance(a[0], bytes) else str(a[0])) if a else "")

    def _video_tik(self):
        """Video alanına sol tık (iki modda da): her tık duraklat/oynat, süre içindeki ikincisi tam ekran.
        Çift tıkı Windows'a bırakmıyoruz: tıklar arasında fare birkaç px kayınca çift tık sayılmıyordu."""
        self.motor.oynat_duraklat()
        simdi = time.perf_counter()
        cift = simdi - self._son_tik <= self._cift_tik_sure
        self._son_tik = 0.0 if cift else simdi   # üçüncü tık yeni bir çiftin ilki sayılır
        if cift:
            self.tam_ekran()

    def _mpv_mesaj(self, m):
        if m == "tamekran":
            self.tam_ekran()
        elif m == "tamekran-cik" and self.isFullScreen():
            self.tam_ekran()
        elif m == "akicilik" and self.akici.isEnabled():
            self.akici.toggle()
        elif m == "menu":
            self.sag_tik()
        elif m == "fare":
            self._fare_oynadi()
        elif m == "sonraki":
            self.komsu_video(1)
        elif m == "onceki":
            self.komsu_video(-1)

    def _akici_yazi(self):
        if not self.akici.isEnabled():
            self.akici.setText(t("Akıcılık yok", "No smoothing"))
            return
        acik = self.akici.isChecked()
        self.akici.setText(f"{t('AKICI', 'SMOOTH')}  {self.ayarlar['hedef_fps']} fps" if acik else t("Akıcılık kapalı", "Smoothing off"))

    def _akicilik(self, acik):
        self._akici_yazi()
        self.motor.akicilik_ayarla(acik)
        self.bildir(t("Akıcılık açık", "Smoothing on") if acik else t("Akıcılık kapalı", "Smoothing off"), 1.5)

    def _ses(self, v):
        self.motor.ayarla("volume", v)
        self.ayarlar["ses"] = v

    def _guncelle(self):
        d = self.motor.d
        konum, sure, durdu = d.get("time-pos"), d.get("duration"), d.get("pause")
        self.zaman.setText(zaman_yazi(konum) if sure else "--:--")
        self.zaman_toplam.setText(f"/ {zaman_yazi(sure)}")
        self.cubuk.guncelle(konum, sure)
        ikonlar = ("oynat" if durdu or not sure else "duraklat", "sessiz" if d.get("mute") else "ses")
        if ikonlar != getattr(self, "_ikon_durumu", None):  # yalnızca değişince yeniden çiz
            self._ikon_durumu = ikonlar
            self.oynat.setIcon(ikon(ikonlar[0], "#111111"))
            self.ses_ikon.setIcon(ikon(ikonlar[1]))
        hacim = d.get("volume")
        if hacim is not None and not self.ses.isSliderDown() and int(hacim) != self.ses.value():
            self.ses.blockSignals(True)
            self.ses.setValue(int(hacim))
            self.ses.blockSignals(False)
            self.ayarlar["ses"] = int(hacim)
        if self.motor.yol != self._son_yol:   # yeni dosya (pencereye bırakılarak açılmış olabilir)
            self._son_yol = self.motor.yol
            if self.motor.yol:
                self._baslik_yaz()
                if self.yigin.currentWidget() is self.karsilama:
                    self.yigin.setCurrentWidget(self.video)
            self._komsu_dugmeleri()

        metin, uyari = self.motor.durum, False
        if self.motor.mod:
            gpu_modu = self.motor.mod == GPU
            fps = self.gpu.cikis_fps() if gpu_modu and self.gpu else self.motor.cikis_fps()
            kaynak = d.get("container-fps") or 0
            if gpu_modu and self.gpu and self.gpu.uretici and self.gpu.uretici.hata:
                self.gpu_hata = self.gpu.uretici.hata.strip().splitlines()[-1]
            if gpu_modu and self.gpu_hata:
                metin, uyari = t("4K motoru hatası: ", "4K engine error: ") + self.gpu_hata, True
            elif durdu and gpu_modu:
                pass
            elif not fps or fps < kaynak * 1.2:
                metin, uyari = t("Akıcılık hazırlanıyor…", "Preparing smoothing…"), True
            else:
                metin = f"{metin} · {fps:.0f} fps"
        # dar pencerede yazı kesik görünmesin: sığmazsa "…" ile kısalt (tamamı ipucunda)
        self.durum.setText(self.durum.fontMetrics().elidedText(metin, Qt.TextElideMode.ElideRight, self.durum.width()))
        self.durum.setToolTip(metin)
        self.durum.setProperty("uyari", uyari)
        self.durum.style().polish(self.durum)

    # --- 4K motoru (ekran kartı) ---
    @staticmethod
    def _onyukle():
        try:
            import gpu4k.uretici  # noqa: F401 (TensorRT, CUDA ve çözücüyü önceden yükler)
        except Exception:  # noqa: BLE001 (4K modu kullanılınca hata orada gösterilir)
            pass

    def _gpu_baslat(self, yol):
        if self.gpu is None:
            from gpu4k.oynatici import GpuEkran  # CUDA/OpenGL yalnızca 4K'da yüklensin
            self.gpu = GpuEkran(self.motor.saat)
            from gpu4k.altyazi import AltyaziKatmani
            self.gpu.katman_fabrika = lambda: AltyaziKatmani(self.motor)
            self.gpu.tik.connect(self._video_tik)
            self.gpu.sag_tik.connect(self.sag_tik)
            self.gpu.fare_hareket.connect(self._fare_oynadi)
            self.gpu.tekerlek.connect(lambda adim: self.motor.p.command_async("add", "volume", 5 * adim))
            self.gpu.ilk_kare.connect(self._gpu_ilk_kare)
            self.yigin.addWidget(self.gpu)
            self.goruntu_uygula()   # renk ayarı 4K/akıcı ekranda da aynı
        self.gpu_hata = ""
        self._gpu_istek += 1
        istek = self._gpu_istek
        self._gpu_t0 = time.perf_counter()
        a = self.ayarlar
        hedef, olcek = gpu_parametreleri(a, *self.motor.boyut)

        def hazirla():
            try:
                from gpu4k.uretici import Uretici
                u = Uretici(yol, a["model_4k"], hedef, a["sahne_esik"], self.motor.saat,
                            olcek, self.motor.hdr_tepe)
                self.gpu_hazir_sinyal.emit(u, "", istek)
            except Exception as e:  # noqa: BLE001 (hata arayüzde gösterilir)
                self.gpu_hazir_sinyal.emit(None, str(e), istek)
        threading.Thread(target=hazirla, daemon=True).start()

    def _gpu_hazir(self, uretici, hata, istek):
        if istek != self._gpu_istek or self.motor.mod != GPU:
            if uretici:
                uretici.durdur()  # bu arada kullanıcı dosyayı değiştirdi ya da akıcılığı kapattı
            return
        if uretici is None:
            self.gpu_hata = hata  # mpv normal görüntüyle oynatmaya devam eder
            return
        log.info("Akıcılık motoru hazır: %.1f sn", time.perf_counter() - self._gpu_t0)
        self.gpu.baslat(uretici)
        self._gpu_bekle.start()

    def _gpu_hazir_mi(self):
        """Üretici ilk karelerini koyunca 4K ekranına geç (o ana kadar mpv görüntüsü oynar)."""
        u = self.gpu.uretici if self.gpu else None
        if u is None:
            self._gpu_bekle.stop()
        elif u.hata:
            self._gpu_bekle.stop()  # hata durum yazısında gösterilir, mpv görüntüsü kalır
        elif u.hazir:
            self._gpu_bekle.stop()
            self.yigin.setCurrentWidget(self.gpu)

    def _gpu_ilk_kare(self):
        log.info("Akıcı oynatma başladı: %.1f sn", time.perf_counter() - self._gpu_t0)
        self.motor.gpu_goruntuye_gec()

    def _gpu_bitir(self):
        self._gpu_istek += 1
        self._gpu_bekle.stop()
        if self.gpu:
            self.gpu.durdur()
        self.yigin.setCurrentWidget(self.video)

    def _gpu_atla(self, konum):
        # mpv iş parçacığından çağrılır; Uretici.atla iş parçacığı güvenlidir
        if self.gpu and self.gpu.uretici:
            self.gpu.uretici.atla(konum)
            self.gpu.katman_atla(konum)

    def _fare_oynadi(self):
        if self.isFullScreen():
            self.alt.show()
            self.gizle.start()

    def _menu_izle(self, menu):
        # Tam ekranda menü açıkken çubuk gizlenirse menü de kapanıyor: açıkken zamanlayıcı durur
        menu.aboutToShow.connect(self._menu_acildi)
        menu.aboutToHide.connect(self._menu_kapandi)

    def _menu_acildi(self):
        self._acik_menu = getattr(self, "_acik_menu", 0) + 1
        self.gizle.stop()

    def _menu_kapandi(self):
        self._acik_menu = max(0, getattr(self, "_acik_menu", 0) - 1)
        if self.isFullScreen():
            self.gizle.start()

    def _cubugu_gizle(self):
        if not self.isFullScreen():
            return
        # underMouse() mpv'nin yerel penceresinden gelince güvenilmez: imleç konumuna bak
        imlec_cubukta = self.alt.rect().contains(self.alt.mapFromGlobal(QCursor.pos()))
        if (getattr(self, "_acik_menu", 0) or QApplication.activePopupWidget()
                or QApplication.activeModalWidget() or imlec_cubukta):
            self.gizle.start()
        else:
            self.alt.hide()

    # --- sürükle bırak: video açar, altyazı dosyası ise videoya ekler ---
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        yollar = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        altyazilar = [y for y in yollar if Path(y).suffix.lower() in ALTYAZI_UZANTI]
        log.info("Bırakılan dosyalar: %s", yollar)
        if altyazilar and self.motor.yol:
            for y in altyazilar:
                self.motor.altyazi_ekle(y)  # sonuç ekranda bildirilir
        elif altyazilar:
            self.bildir(t("Önce bir video açın, sonra altyazıyı bırakın", "Open a video first, then drop the subtitle"))
        else:
            videolar = [y for y in yollar if y not in altyazilar]
            if videolar:
                self.ac(videolar[0])

    def keyPressEvent(self, e):
        tus = e.key()
        if tus == Qt.Key.Key_Space:
            self.motor.oynat_duraklat()
        elif tus in (Qt.Key.Key_Right, Qt.Key.Key_Left):
            adim = 30 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 5   # Shift: 30 sn
            self.motor.atla(adim if tus == Qt.Key.Key_Right else -adim)
            self.bildir(f"{'+' if tus == Qt.Key.Key_Right else '−'}{adim} {t('sn', 's')}", 0.8)
        elif tus == Qt.Key.Key_Up:
            self.motor.p.command_async("add", "volume", 5)
        elif tus == Qt.Key.Key_Down:
            self.motor.p.command_async("add", "volume", -5)
        elif tus == Qt.Key.Key_M:
            self.motor.p.command_async("cycle", "mute")
        elif tus in (Qt.Key.Key_F, Qt.Key.Key_F11):
            self.tam_ekran()
        elif tus == Qt.Key.Key_Escape and self.isFullScreen():
            self.tam_ekran()
        elif tus == Qt.Key.Key_A and self.akici.isEnabled():   # RTX yoksa düğme kapalı: tuş da çalışmasın
            self.akici.toggle()
        elif tus == Qt.Key.Key_PageDown:
            self.komsu_video(1)
        elif tus == Qt.Key.Key_PageUp:
            self.komsu_video(-1)
        else:
            super().keyPressEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        koyu_baslik(self)

    def nativeEvent(self, tur, mesaj):
        # super().nativeEvent çağrılmaz (PyQt6 6.11'de süreci çökertiyordu); karşılanmayan mesaj Qt'ye (False, 0) ile bırakılır
        return kenar_boya(self, mesaj) or (False, 0)

    def closeEvent(self, e):
        self.ayarlar.kaydet()
        self.motor.kapat()
        super().closeEvent(e)
