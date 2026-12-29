"""Altyazı, ses ve akıcılık menüleri. Alt çubuktaki düğmeler ve sağ tık menüsü aynı içeriği kullanır;
menüler her açılışta mpv'nin o anki durumundan yeniden kurulur."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu

from dil import t
from mpv_engine import GPU, KANAL_ADLARI

# dil kodu → (Türkçe, İngilizce) ad
_TR_EN = {
    ("tur", "tr"): ("Türkçe", "Turkish"), ("eng", "en"): ("İngilizce", "English"),
    ("fre", "fra", "fr"): ("Fransızca", "French"), ("spa", "es"): ("İspanyolca", "Spanish"),
    ("ger", "deu", "de"): ("Almanca", "German"), ("ita", "it"): ("İtalyanca", "Italian"),
    ("jpn", "ja"): ("Japonca", "Japanese"), ("chi", "zho", "zh"): ("Çince", "Chinese"),
    ("kor", "ko"): ("Korece", "Korean"), ("tha",): ("Tayca", "Thai"), ("rus", "ru"): ("Rusça", "Russian"),
    ("ara", "ar"): ("Arapça", "Arabic"), ("por", "pt"): ("Portekizce", "Portuguese"), ("hin",): ("Hintçe", "Hindi"),
    ("pol",): ("Lehçe", "Polish"), ("dut", "nld"): ("Felemenkçe", "Dutch"), ("gre", "ell"): ("Yunanca", "Greek"),
    ("heb",): ("İbranice", "Hebrew"), ("swe",): ("İsveççe", "Swedish"), ("nor",): ("Norveççe", "Norwegian"),
    ("dan",): ("Danca", "Danish"), ("fin",): ("Fince", "Finnish"), ("hun",): ("Macarca", "Hungarian"),
    ("cze", "ces"): ("Çekçe", "Czech"), ("rum", "ron"): ("Rumence", "Romanian"), ("ukr",): ("Ukraynaca", "Ukrainian"),
    ("vie",): ("Vietnamca", "Vietnamese"), ("ind",): ("Endonezce", "Indonesian"), ("may", "msa"): ("Malayca", "Malay"),
}
DILLER = {kod: ad for kodlar, ad in _TR_EN.items() for kod in kodlar}
KANALLAR = {1: "Mono", 2: "2.0", 3: "2.1", 6: "5.1", 7: "6.1", 8: "7.1"}
GORUNTU_ALTYAZI = {"hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle"}


def _ad(deger):
    """("Türkçe", "English") çiftini seçili dile çevirir; düz metni olduğu gibi bırakır."""
    return t(*deger) if isinstance(deger, tuple) else deger


def _dil(iz, yalniz_bilinen=False):
    lang = (iz.get("lang") or "").lower()
    if lang in DILLER:
        return _ad(DILLER[lang])
    return "" if yalniz_bilinen or not lang else lang.upper()


def _kisalt(metin, en_cok=48):
    return metin if len(metin) <= en_cok else metin[:en_cok - 12] + "…" + metin[-11:]


def _izler(pencere, tur):
    return [iz for iz in (pencere.motor.d.get("track-list") or []) if iz.get("type") == tur]


def _secenek(menu, grup, metin, secili, islem, etkin=True):
    a = QAction(metin, menu, checkable=True, checked=bool(secili), enabled=etkin)
    a.triggered.connect(islem)
    grup.addAction(a)
    menu.addAction(a)
    return a


def altyazi_menusu(menu: QMenu, pencere):
    menu.clear()
    m = pencere.motor
    izler = _izler(pencere, "sub")
    grup = QActionGroup(menu)
    _secenek(menu, grup, t("Kapalı", "Off"), not any(iz.get("selected") for iz in izler), lambda: m.ayarla("sid", "no"))
    gpu_modu = m.mod == GPU
    for iz in izler:
        if iz.get("external"):
            # mpv dosya adını başlık yapar, adın içindeki [TGx] gibi parçaları dil sanabilir: yalnızca ad
            parcalar = [_dil(iz, yalniz_bilinen=True),
                        t("dosya: ", "file: ") + _kisalt(os.path.basename(iz.get("external-filename") or ""))]
            parcalar = [p for p in parcalar if p]
        else:
            parcalar = [_dil(iz) or t("Bilinmeyen dil", "Unknown language")]
            if iz.get("title"):
                parcalar.append(_kisalt(iz["title"]))
        if iz.get("forced"):
            parcalar.append(t("zorunlu", "forced"))
        goruntu = iz.get("codec") in GORUNTU_ALTYAZI
        if goruntu and gpu_modu:
            parcalar.append(t("4K modunda gösterilemez", "not shown in 4K mode"))
        _secenek(menu, grup, "  ·  ".join(parcalar), iz.get("selected"),
                 lambda _=False, i=iz["id"]: m.ayarla("sid", i), etkin=not (goruntu and gpu_modu))
    if not izler:
        menu.addAction(QAction(t("Bu videoda altyazı yok", "This video has no subtitles"), menu, enabled=False))
    menu.addSeparator()
    menu.addAction(t("Altyazı dosyası yükle…", "Load subtitle file…"), pencere.altyazi_dosyasi_sec)

    _gorunum_menusu(menu.addMenu(t("Görünüm (yazı tipi, renk, boyut)", "Appearance (font, color, size)")), pencere)

    gecikme = m.d.get("sub-delay") or 0.0
    zm = menu.addMenu(t("Zamanlama", "Timing") + f" ({gecikme:+.1f} {t('sn', 's')})")
    zm.addAction(t("Altyazı erken geliyor → 0.5 sn geciktir", "Subtitles too early → delay 0.5 s"),
                 lambda: m.kaydir("sub-delay", 0.5))
    zm.addAction(t("Altyazı geç geliyor → 0.5 sn öne al", "Subtitles too late → advance 0.5 s"),
                 lambda: m.kaydir("sub-delay", -0.5))
    zm.addAction(t("Sıfırla", "Reset"), lambda: m.kaydir("sub-delay", None))


YAZI_TIPLERI = ("Segoe UI Semibold", "Segoe UI", "Arial", "Calibri", "Tahoma", "Verdana", "Trebuchet MS")
RENKLER = ((("Beyaz", "White"), "#FFFFFF"), (("Sarı", "Yellow"), "#FFE14D"), (("Açık gri", "Light gray"), "#D9D9D9"),
           (("Turuncu", "Orange"), "#FF9A4D"), (("Camgöbeği", "Cyan"), "#7FE6FF"), (("Yeşil", "Green"), "#9DFF8A"))


def _gorunum_menusu(menu: QMenu, pencere):
    a = pencere.ayarlar
    st = pencere.altyazi_stili

    boyut = menu.addMenu(t("Boyut", "Size") + t(f" (%{a['alt_olcek'] * 100:.0f})", f" ({a['alt_olcek'] * 100:.0f}%)"))
    boyut.addAction(t("Büyüt  (Ctrl +)", "Larger  (Ctrl +)"), lambda: st(alt_olcek=a["alt_olcek"] + 0.1))
    boyut.addAction(t("Küçült  (Ctrl −)", "Smaller  (Ctrl −)"), lambda: st(alt_olcek=a["alt_olcek"] - 0.1))
    boyut.addSeparator()
    bgrup = QActionGroup(boyut)
    for ad, olcek in ((("Küçük", "Small"), 0.8), (("Normal", "Normal"), 1.0), (("Büyük", "Large"), 1.25),
                      (("Çok büyük", "Very large"), 1.5), (("Dev", "Huge"), 1.8)):
        _secenek(boyut, bgrup, _ad(ad), abs(a["alt_olcek"] - olcek) < 0.01, lambda _=False, o=olcek: st(alt_olcek=o))

    yazi = menu.addMenu(t("Yazı tipi: ", "Font: ") + a["alt_font"])
    ygrup = QActionGroup(yazi)
    for ad in YAZI_TIPLERI:
        eylem = _secenek(yazi, ygrup, ad, a["alt_font"] == ad, lambda _=False, f=ad: st(alt_font=f))
        eylem.setFont(QFont(ad))

    renk = menu.addMenu(t("Renk", "Color"))
    rgrup = QActionGroup(renk)
    for ad, kod in RENKLER:
        eylem = _secenek(renk, rgrup, _ad(ad), a["alt_renk"].upper() == kod, lambda _=False, k=kod: st(alt_renk=k))
        eylem.setIcon(_renk_ikonu(kod))

    kalin = QAction(t("Kalın yazı", "Bold text"), menu, checkable=True, checked=a["alt_kalin"])
    kalin.triggered.connect(lambda v: st(alt_kalin=v))
    menu.addAction(kalin)
    kutu = QAction(t("Arka plan kutusu (parlak sahnelerde okunaklı)", "Background box (readable on bright scenes)"),
                   menu, checkable=True, checked=a["alt_kutu"])
    kutu.triggered.connect(lambda v: st(alt_kutu=v))
    menu.addAction(kutu)
    menu.addSeparator()
    menu.addAction(t("Varsayılana dön", "Restore defaults"),
                   lambda: st(alt_olcek=1.0, alt_font="Segoe UI Semibold", alt_renk="#FFFFFF",
                              alt_kalin=False, alt_kutu=False))


def _renk_ikonu(kod):
    pm = QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(kod))
    p.setPen(QColor("#555"))
    p.drawEllipse(4, 4, 24, 24)
    p.end()
    return QIcon(pm)


def ses_menusu(menu: QMenu, pencere):
    menu.clear()
    m = pencere.motor
    izler = _izler(pencere, "audio")
    grup = QActionGroup(menu)
    for iz in izler:
        parcalar = [_dil(iz) or f"{t('Ses', 'Audio')} {iz['id']}"]
        if iz.get("title"):
            parcalar.append(iz["title"])
        if iz.get("codec"):
            parcalar.append(iz["codec"].upper().replace("EAC3", "E-AC3"))
        kanal = iz.get("demux-channel-count")
        if kanal:
            parcalar.append(KANALLAR.get(kanal, f"{kanal} {t('kanal', 'channels')}"))
        _secenek(menu, grup, "  ·  ".join(parcalar), iz.get("selected"), lambda _=False, i=iz["id"]: m.ayarla("aid", i))
    if not izler:
        menu.addAction(QAction(t("Ses izi yok", "No audio tracks"), menu, enabled=False))
    menu.addSeparator()

    secili = pencere.ayarlar["ses_kanal"]
    duzen = menu.addMenu(t("Hoparlör düzeni: ", "Speaker layout: ") + _ad(KANAL_ADLARI.get(secili, secili)))
    dgrup = QActionGroup(duzen)
    for kanal, ad in (("auto-safe", ("Otomatik (Windows ayarına göre)", "Auto (follow Windows setting)")),
                      ("stereo", ("Stereo 2.0 (kulaklık, TV)", "Stereo 2.0 (headphones, TV)")),
                      ("2.1", ("2.1 (iki hoparlör + subwoofer)", "2.1 (two speakers + subwoofer)")),
                      ("5.1", ("5.1 ev sineması", "5.1 home theater")), ("7.1", ("7.1 ev sineması", "7.1 home theater"))):
        _secenek(duzen, dgrup, _ad(ad), secili == kanal, lambda _=False, k=kanal: m.ses_kanal_ayarla(k))

    gece = QAction(t("Gece modu (patlamaları kıs, diyalogları yükselt)", "Night mode (soften explosions, boost dialogue)"),
                   menu, checkable=True, checked=pencere.ayarlar["gece_modu"])
    gece.triggered.connect(m.gece_modu_ayarla)
    menu.addAction(gece)

    gecikme = m.d.get("audio-delay") or 0.0
    zm = menu.addMenu(t("Ses zamanlaması", "Audio timing") + f" ({gecikme * 1000:+.0f} ms)")
    zm.addAction(t("Ses erken geliyor → 50 ms geciktir", "Audio too early → delay 50 ms"),
                 lambda: m.kaydir("audio-delay", 0.05))
    zm.addAction(t("Ses geç geliyor → 50 ms öne al", "Audio too late → advance 50 ms"),
                 lambda: m.kaydir("audio-delay", -0.05))
    zm.addAction(t("Sıfırla", "Reset"), lambda: m.kaydir("audio-delay", None))


def akicilik_menusu(menu: QMenu, pencere):
    menu.clear()
    a = pencere.ayarlar
    ac = QAction(t("Akıcılık açık (A)", "Smoothing on (A)"), menu, checkable=True,
                 checked=a["akicilik"] and pencere.akici.isEnabled(), enabled=pencere.akici.isEnabled())
    ac.triggered.connect(pencere.akici.setChecked)
    menu.addAction(ac)
    menu.addSeparator()

    hedef = menu.addMenu(t("Hedef kare hızı: ", "Target frame rate: ") + f"{a['hedef_fps']} fps")
    hgrup = QActionGroup(hedef)
    for fps, ad in ((48, t("48 fps (önerilen, daha az güç)", "48 fps (recommended, less power)")), (60, "60 fps")):
        _secenek(hedef, hgrup, ad, a["hedef_fps"] == fps, lambda _=False, f=fps: pencere.hedef_sec(f))

    kalite = menu.addMenu(t("Kalite: ", "Quality: ") +
                          (t("Yüksek", "High") if a["model_4k"] == "v4.25" else t("Verimli", "Efficient")))
    kgrup = QActionGroup(kalite)
    for model, ad in (("v4.6", t("Verimli (RIFE 4.6, daha az güç)", "Efficient (RIFE 4.6, less power)")),
                      ("v4.25", t("Yüksek (RIFE 4.25, hızlı harekette daha temiz, ~2 kat güç)",
                                  "High (RIFE 4.25, cleaner in fast motion, ~2× power)"))):
        _secenek(kalite, kgrup, ad, a["model_4k"] == model, lambda _=False, md=model: pencere.kalite_sec(md))

    menu.addSeparator()
    oto = QAction(t("Video bitince sıradakini oynat", "Play next video when finished"), menu,
                  checkable=True, checked=a["oto_sonraki"])
    oto.triggered.connect(pencere.oto_sonraki_sec)
    menu.addAction(oto)
    dil_menu = menu.addMenu("Dil / Language")
    dgrup = QActionGroup(dil_menu)
    for kod, ad in (("oto", t("Otomatik (Windows dili)", "Automatic (Windows language)")),
                    ("tr", "Türkçe"), ("en", "English")):
        _secenek(dil_menu, dgrup, ad, a["dil"] == kod, lambda _=False, k=kod: pencere.dil_sec(k))


def sag_tik_menusu(pencere) -> QMenu:
    menu = QMenu(pencere)
    menu.addAction(t("Video aç…", "Open video…"), pencere.dosya_sec)
    for ad, yon, dugme in ((t("Sonraki video", "Next video"), 1, pencere.sonraki),
                           (t("Önceki video", "Previous video"), -1, pencere.onceki)):
        menu.addAction(ad, lambda y=yon: pencere.komsu_video(y)).setEnabled(dugme.isEnabled())
    menu.addSeparator()
    for baslik, kur in ((t("Altyazı", "Subtitles"), altyazi_menusu), (t("Ses", "Audio"), ses_menusu),
                        (t("Akıcılık", "Smoothing"), akicilik_menusu)):
        alt = menu.addMenu(baslik)
        kur(alt, pencere)
    menu.addSeparator()
    menu.addAction(t("Tam ekrandan çık", "Exit full screen") if pencere.isFullScreen() else t("Tam ekran", "Full screen"),
                   pencere.tam_ekran)
    return menu
