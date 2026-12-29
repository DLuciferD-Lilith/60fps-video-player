"""Görüntü ve ses ayarları penceresi (alt çubuğun sağındaki düğme).

Ayrı, kipsiz bir pencere: açıkken video kullanılmaya devam eder (tık, çift tık, tuşlar). Her değişiklik
anında uygulanır (canlı ön izleme). Kaydırıcıya çift tık o ayarı sıfırlar.
"""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider,
                             QTabWidget, QVBoxLayout, QWidget)

from dil import t
from ui import efektler
from ui.tema import CIZGI, PANEL, PANEL_ACIK, STIL, TURUNCU, TURUNCU_ACIK, YAZI, YAZI_SOLUK, ZEMIN, koyu_baslik

EK_STIL = f"""
QWidget#ayarKok {{ background: {ZEMIN}; }}
QTabWidget::pane {{ border: 1px solid {CIZGI}; border-radius: 10px; background: {PANEL}; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {YAZI_SOLUK}; padding: 8px 20px; font-size: 10pt;
    font-weight: 600; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {TURUNCU_ACIK}; border-bottom: 2px solid {TURUNCU}; }}
QTabBar::tab:hover {{ color: {YAZI}; }}
QLabel#bolum {{ color: {TURUNCU_ACIK}; font-size: 9pt; font-weight: 700; padding-top: 6px; }}
QLabel#deger {{ color: {YAZI_SOLUK}; font-size: 9pt; }}
QLabel#frekans {{ color: {YAZI_SOLUK}; font-size: 8pt; }}
QComboBox {{ background: {PANEL_ACIK}; color: {YAZI}; border: 1px solid {CIZGI}; border-radius: 8px;
    padding: 5px 10px; font-size: 10pt; min-width: 150px; }}
QComboBox:hover {{ border-color: {TURUNCU}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url("{(Path(__file__).parent / 'asagi_ok.svg').as_posix()}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {PANEL}; color: {YAZI}; border: 1px solid {CIZGI};
    selection-background-color: {PANEL_ACIK}; selection-color: {TURUNCU_ACIK}; outline: none; }}
QPushButton#ikincil {{ background: {PANEL_ACIK}; color: {YAZI}; border: 1px solid {CIZGI}; border-radius: 8px;
    padding: 5px 14px; font-size: 9.5pt; }}
QPushButton#ikincil:hover {{ border-color: {TURUNCU}; color: {TURUNCU_ACIK}; }}
QPushButton#ikincil:pressed {{ background: {CIZGI}; }}
QCheckBox {{ color: {YAZI}; font-size: 10pt; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {CIZGI};
    background: {PANEL_ACIK}; }}
QCheckBox::indicator:checked {{ background: {TURUNCU}; border-color: {TURUNCU}; }}
QSlider#ayar::groove:horizontal {{ height: 4px; background: {CIZGI}; border-radius: 2px; }}
QSlider#ayar::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
    background: {YAZI}; }}
QSlider#ayar::groove:vertical {{ width: 4px; background: {CIZGI}; border-radius: 2px; }}
QSlider#ayar::handle:vertical {{ width: 14px; height: 14px; margin: 0 -5px; border-radius: 7px;
    background: {YAZI}; }}
QSlider#ayar[degisti="true"]::handle {{ background: {TURUNCU}; }}
QSlider#ayar::handle:hover {{ background: {TURUNCU_ACIK}; }}
"""

OZEL = ("Özel", "Custom")


class Kaydirici(QSlider):
    """Çift tıkla sıfırlanan, tekerlekle de oynayan kaydırıcı. Değişmişse tutamaç turuncu."""
    sifirla = Signal()

    def __init__(self, yon, en_az, en_cok):
        super().__init__(yon, objectName="ayar")
        self.setRange(en_az, en_cok)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setPageStep(max(1, (en_cok - en_az) // 20))
        self.valueChanged.connect(self._renk)

    def _renk(self, v):
        degisti = v != 0
        if self.property("degisti") != degisti:
            self.setProperty("degisti", degisti)
            self.style().polish(self)

    def mouseDoubleClickEvent(self, e):
        self.sifirla.emit()


class AyarPenceresi(QWidget):
    def __init__(self, ana):
        # Tool: ana pencerenin (tam ekranda da) üstünde durur, görev çubuğunda ayrı görünmez; kipsiz
        super().__init__(ana, Qt.WindowType.Tool)
        self.ana = ana
        self.ayarlar = ana.ayarlar
        self.setObjectName("ayarKok")
        self.setWindowTitle(t("Görüntü ve ses ayarları", "Picture and sound settings"))
        self.setStyleSheet(STIL + EK_STIL)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._kaydet = QTimer(self, singleShot=True, interval=600, timeout=self.ayarlar.kaydet)
        self._yukleniyor = False
        self.g_kay, self.g_deger = {}, {}
        self.s_kay, self.s_deger = {}, {}

        sekmeler = QTabWidget()
        sekmeler.addTab(self._goruntu_sekmesi(), t("Görüntü", "Picture"))
        sekmeler.addTab(self._ses_sekmesi(), t("Ses", "Sound"))
        kok = QVBoxLayout(self)
        kok.setContentsMargins(12, 12, 12, 12)
        kok.addWidget(sekmeler)
        self.resize(460, 530)
        self.yenile()

    # --- yardımcılar ---
    @staticmethod
    def _bolum(metin):
        return QLabel(metin, objectName="bolum")

    @staticmethod
    def _ikincil(metin, islem=None):
        d = QPushButton(metin, objectName="ikincil")
        d.setCursor(Qt.CursorShape.PointingHandCursor)
        d.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if islem:
            d.clicked.connect(islem)
        return d

    def _ust_satir(self, profiller, sec, sifirla, ek=None):
        satir = QHBoxLayout()
        satir.addWidget(QLabel(t("Hazır ayar", "Preset")))
        combo = QComboBox()
        combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for ad in profiller:
            combo.addItem(efektler.profil_adi(ad), ad)
        combo.addItem(efektler.profil_adi(OZEL), OZEL)
        combo.activated.connect(lambda i: sec(combo.itemData(i)))
        satir.addWidget(combo, 1)
        if ek:
            satir.addWidget(ek)
        satir.addWidget(self._ikincil(t("Sıfırla", "Reset"), sifirla))
        return satir, combo

    # --- görüntü ---
    def _goruntu_sekmesi(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(4)
        karsilastir = self._ikincil(t("Karşılaştır", "Compare"))
        karsilastir.setToolTip(t("Basılı tutunca orijinal görüntü", "Hold to see the original picture"))
        karsilastir.pressed.connect(lambda: self.ana.goruntu_uygula(orijinal=True))
        karsilastir.released.connect(lambda: self.ana.goruntu_uygula())
        ust, self.g_combo = self._ust_satir(efektler.GORUNTU_PROFIL, self._goruntu_profil,
                                            lambda: self._goruntu_profil(("Varsayılan", "Default")), karsilastir)
        v.addLayout(ust)
        bolumler = ((t("RENK", "COLOR"), ("parlaklik", "kontrast", "doygunluk", "ton", "gama")),
                    (t("RENK DENGESİ", "COLOR BALANCE"), ("sicaklik", "kirmizi", "yesil", "mavi")),
                    (t("AYRINTI", "DETAIL"), ("keskinlik",)))
        tanim = {k: (tr, en, a, b) for k, tr, en, a, b in efektler.GORUNTU}
        for baslik, anahtarlar in bolumler:
            v.addWidget(self._bolum(baslik))
            izgara = QGridLayout()
            izgara.setHorizontalSpacing(12)
            izgara.setVerticalSpacing(6)
            izgara.setColumnStretch(1, 1)
            for i, k in enumerate(anahtarlar):
                tr, en, a, b = tanim[k]
                kay = Kaydirici(Qt.Orientation.Horizontal, a, b)
                deger = QLabel("0", objectName="deger")
                deger.setFixedWidth(40)
                deger.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                kay.valueChanged.connect(lambda d, k=k: self._goruntu_degisti(k, d))
                kay.sifirla.connect(lambda kay=kay: kay.setValue(0))
                ad = QLabel(t(tr, en))
                ad.setMinimumWidth(130)
                izgara.addWidget(ad, i, 0)
                izgara.addWidget(kay, i, 1)
                izgara.addWidget(deger, i, 2)
                self.g_kay[k], self.g_deger[k] = kay, deger
            v.addLayout(izgara)
        v.addStretch(1)
        ipucu = QLabel(t("Çift tık: o ayarı sıfırlar · Değişiklikler hemen uygulanır",
                         "Double-click: reset that setting · Changes apply instantly"), objectName="deger")
        v.addWidget(ipucu)
        return w

    @staticmethod
    def _deger_yazi(k, d):
        if k == "ton":
            return f"{d:+d}°" if d else "0°"
        return f"{d:+d}" if d else "0"

    def _goruntu_degisti(self, k, d):
        self.g_deger[k].setText(self._deger_yazi(k, d))
        if self._yukleniyor:
            return
        g = {kk: v for kk, v in self.ayarlar["goruntu"].items() if v}
        g.pop(k, None)
        if d:
            g[k] = d
        self.ayarlar["goruntu"] = g
        self.ayarlar["goruntu_profil"] = ""
        self._combo_esle(self.g_combo, efektler.GORUNTU_PROFIL, g)
        self.ana.goruntu_uygula()
        self._kaydet.start()

    def _goruntu_profil(self, ad):
        if ad == OZEL:
            self._combo_esle(self.g_combo, efektler.GORUNTU_PROFIL, self.ayarlar["goruntu"])
            return
        self.ayarlar["goruntu"] = dict(efektler.GORUNTU_PROFIL[ad])
        self.ayarlar["goruntu_profil"] = ad[0]
        self.yenile()
        self.ana.goruntu_uygula()
        self._kaydet.start()

    # --- ses ---
    def _ses_sekmesi(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(6)
        ust, self.s_combo = self._ust_satir(efektler.SES_PROFIL, self._ses_profil,
                                            lambda: self._ses_profil(("Düz", "Flat")))
        v.addLayout(ust)

        v.addWidget(self._bolum(t("TON", "TONE")))
        izgara = QGridLayout()
        izgara.setHorizontalSpacing(12)
        izgara.setColumnStretch(1, 1)
        for i, (k, ad) in enumerate((("bas", t("Bas", "Bass")), ("tiz", t("Tiz", "Treble")))):
            kay = Kaydirici(Qt.Orientation.Horizontal, -efektler.EQ_SINIR, efektler.EQ_SINIR)
            kay.setPageStep(1)
            deger = QLabel("0 dB", objectName="deger")
            deger.setFixedWidth(52)
            deger.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            kay.valueChanged.connect(lambda d, k=k: self._ses_degisti(k, d))
            kay.sifirla.connect(lambda kay=kay: kay.setValue(0))
            etiket = QLabel(ad)
            etiket.setMinimumWidth(60)
            izgara.addWidget(etiket, i, 0)
            izgara.addWidget(kay, i, 1)
            izgara.addWidget(deger, i, 2)
            self.s_kay[k], self.s_deger[k] = kay, deger
        v.addLayout(izgara)

        v.addWidget(self._bolum(t("EKOLAYZER (10 BANT)", "EQUALIZER (10 BAND)")))
        eq = QGridLayout()
        eq.setHorizontalSpacing(4)
        eq.setVerticalSpacing(2)
        for i, f in enumerate(efektler.EQ_FREKANS):
            k = f"eq{i}"
            deger = QLabel("0", objectName="deger")
            deger.setAlignment(Qt.AlignmentFlag.AlignCenter)
            kay = Kaydirici(Qt.Orientation.Vertical, -efektler.EQ_SINIR, efektler.EQ_SINIR)
            kay.setPageStep(1)
            kay.setMinimumHeight(170)
            kay.valueChanged.connect(lambda d, i=i: self._ses_degisti(i, d))
            kay.sifirla.connect(lambda kay=kay: kay.setValue(0))
            frekans = QLabel(efektler.frekans_yazi(f), objectName="frekans")
            frekans.setAlignment(Qt.AlignmentFlag.AlignCenter)
            eq.addWidget(deger, 0, i)
            eq.addWidget(kay, 1, i, Qt.AlignmentFlag.AlignHCenter)
            eq.addWidget(frekans, 2, i)
            self.s_kay[k], self.s_deger[k] = kay, deger
        v.addLayout(eq)
        v.addWidget(QLabel("dB: −12 … +12", objectName="frekans"))

        v.addWidget(self._bolum(t("DİNAMİK", "DYNAMICS")))
        self.gece = QCheckBox(t("Gece modu (ani yüksek sesleri yumuşat)", "Night mode (soften sudden loud sounds)"))
        self.gece.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.gece.toggled.connect(lambda a: None if self._yukleniyor else self.ana.motor.gece_modu_ayarla(a))
        v.addWidget(self.gece)
        v.addStretch(1)
        return w

    def _ses_degisti(self, k, d):
        """k: "bas" / "tiz" ya da ekolayzer bandının sırası (0-9)."""
        ton = isinstance(k, str)
        yazi = f"{d:+d}" if d else "0"
        self.s_deger[k if ton else f"eq{k}"].setText(f"{yazi} dB" if ton else yazi)
        if self._yukleniyor:
            return
        s = dict(self.ayarlar["ses_ayar"])
        if isinstance(k, str):
            s[k] = d
        else:
            eq = (list(s.get("eq") or []) + [0] * 10)[:10]
            eq[k] = d
            s["eq"] = eq
        s = self._ses_sade(s)
        self.ayarlar["ses_ayar"] = s
        self.ayarlar["ses_profil"] = ""
        self._combo_esle(self.s_combo, efektler.SES_PROFIL, s)
        self.ana.ses_uygula()
        self._kaydet.start()

    @staticmethod
    def _ses_sade(s):
        """Karşılaştırma ve kayıt için sıfırları at."""
        sade = {k: s[k] for k in ("bas", "tiz") if s.get(k)}
        if any(s.get("eq") or []):
            sade["eq"] = [int(x) for x in (list(s["eq"]) + [0] * 10)[:10]]
        return sade

    def _ses_profil(self, ad):
        if ad == OZEL:
            self._combo_esle(self.s_combo, efektler.SES_PROFIL, self.ayarlar["ses_ayar"])
            return
        self.ayarlar["ses_ayar"] = self._ses_sade(dict(efektler.SES_PROFIL[ad]))
        self.ayarlar["ses_profil"] = ad[0]
        self.yenile()
        self.ana.ses_uygula()
        self._kaydet.start()

    # --- ortak ---
    def _combo_esle(self, combo, profiller, deger):
        """Değerler bir hazır ayarla aynıysa onu, değilse "Özel"i göster."""
        sade = self._ses_sade(deger) if combo is self.s_combo else {k: v for k, v in deger.items() if v}
        hedef = OZEL
        for ad, p in profiller.items():
            p = self._ses_sade(p) if combo is self.s_combo else p
            if p == sade:
                hedef = ad
                break
        for i in range(combo.count()):
            if combo.itemData(i) == hedef:
                combo.setCurrentIndex(i)
                break

    def yenile(self):
        """Kaydırıcıları ayarlardan yeniden doldur (açılışta, hazır ayar seçince, menüden değişince)."""
        self._yukleniyor = True
        try:
            g = self.ayarlar["goruntu"]
            for k, kay in self.g_kay.items():
                kay.setValue(int(g.get(k, 0)))
            bas, tiz, eq = efektler.ses_degerleri(self.ayarlar["ses_ayar"])
            self.s_kay["bas"].setValue(int(bas))
            self.s_kay["tiz"].setValue(int(tiz))
            for i, d in enumerate(eq):
                self.s_kay[f"eq{i}"].setValue(int(d))
            self.gece.setChecked(bool(self.ayarlar["gece_modu"]))
        finally:
            self._yukleniyor = False
        self._combo_esle(self.g_combo, efektler.GORUNTU_PROFIL, self.ayarlar["goruntu"])
        self._combo_esle(self.s_combo, efektler.SES_PROFIL, self.ayarlar["ses_ayar"])

    def goster(self):
        self.yenile()
        if not self.isVisible() and not getattr(self, "_konumlandi", False):
            # ilk açılışta ana pencerenin sağ alt köşesine, çubuğun hemen üstüne
            self._konumlandi = True
            ana = self.ana.geometry()
            alt = self.ana.alt.height() if self.ana.alt.isVisible() else 0
            self.move(max(ana.left(), ana.right() - self.width() - 24),
                      max(ana.top(), ana.bottom() - alt - self.height() - 40))
        self.show()
        self.raise_()
        self.activateWindow()

    def showEvent(self, e):
        super().showEvent(e)
        koyu_baslik(self)

    def closeEvent(self, e):
        self.ayarlar.kaydet()
        super().closeEvent(e)
