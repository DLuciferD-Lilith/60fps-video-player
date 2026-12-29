"""libmpv sarmalayıcı: oynatma, ses/altyazı, akıcılık (RIFE) filtresinin açılıp kapanması."""
import difflib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
FILTRE = ROOT / "filters" / "rife.vpy"

# libmpv-2.dll ile VapourSynth (vsscript.dll) aynı süreçte yüklenmeli
for d in (RUNTIME / "mpv", RUNTIME / "vs", RUNTIME / "vs" / "Lib" / "site-packages" / "vapoursynth"):
    if not d.is_dir():  # dağıtımda VapourSynth yok (tek motor); yalnızca geliştirme ortamında yedek
        continue
    os.add_dll_directory(str(d))
    os.environ["PATH"] = f"{d};{os.environ['PATH']}"

import mpv  # noqa: E402

from dil import t  # noqa: E402
from gpu4k.donanim import akicilik_destegi  # noqa: E402
from gpu4k.saat import MpvSaati  # noqa: E402
from gunluk import log  # noqa: E402
from settings import AYAR_DOSYASI, AYAR_KLASORU  # noqa: E402
from ui import efektler  # noqa: E402

GOLGELENDIRICI = AYAR_KLASORU / "goruntu_ayari.glsl"   # her açılışta yeniden yazılır (kod ile aynı kalsın)

# Bu kadar pikselin üstünde (4K) mpv + VapourSynth yolu işlemciye takılıyor (ölçüm: 27 fps);
# bu videolar ekran kartında kalan ayrı motorla (gpu4k) oynatılır.
RIFE_PIKSEL_SINIRI = 2560 * 1440
# Bu fps'in üstündeki videolar zaten akıcı: dokunma
AKICI_KAYNAK_FPS = 35
# Tek motor: her çözünürlük ekran kartında kalan motorla (gpu4k) işlenir; mpv + VapourSynth yolu yalnızca yedek
TEK_MOTOR = True


def gpu_parametreleri(ayarlar, w, h):
    """(hedef fps, hareket hesabı ölçeği) çözünürlüğe göre. En çok 60 fps (120 kaldırıldı: güç). 4K'da hareket
    yarım çözünürlükte hesaplanır (görüntü yine 4K); 1440p ve altında tam çözünürlük."""
    hedef = min(ayarlar["hedef_fps"], 60)  # eski ayar dosyasında 120 kalmış olabilir
    if w * h > RIFE_PIKSEL_SINIRI:
        return hedef, ayarlar["olcek_4k"]
    return hedef, 1.0


VS, GPU = "vs", "gpu"
VIDEO_UZANTI = {".mkv", ".mp4", ".avi", ".mov", ".webm", ".m2ts", ".ts", ".wmv", ".flv", ".m4v"}
ALTYAZI_UZANTI = {".srt", ".ass", ".ssa", ".vtt", ".sub", ".sup", ".idx"}
# Gece modu: dinamik ses normalleştirme (patlamalar kısılır, fısıltılar duyulur)
GECE_FILTRESI = "lavfi=[dynaudnorm=f=200:g=11:m=8]"
KANAL_ADLARI = {"auto-safe": ("Otomatik", "Auto"), "stereo": "Stereo 2.0", "2.1": "2.1", "5.1": "5.1", "7.1": "7.1"}


class MpvMotor:
    def __init__(self, wid: int, ayarlar):
        self.ayarlar = ayarlar
        os.environ["AKICI_AYAR"] = str(AYAR_DOSYASI)
        self.p = mpv.MPV(
            wid=str(wid),
            vo="gpu-next",
            hwdec="auto-safe",
            keep_open="yes",
            idle="yes",
            osc="no",                 # kontrol çubuğu arayüzde (tam ekranda da)
            input_default_bindings=True,
            input_vo_keyboard=True,
            # Basılıyken birkaç px kayınca mpv "pencere sürükleme" başlatıp tıkı yutuyordu: çift tıkla
            # tam ekrana girilip çıkılamıyordu. Pencere bizim (gömülü), sürüklemeye gerek yok.
            window_dragging="no",
            volume=ayarlar["ses"],
            volume_max=150,
            audio_channels=ayarlar["ses_kanal"],
            af=self._ses_zinciri(),
            cursor_autohide=2000,     # imleç 2 sn hareketsiz kalınca gizlenir (pencerede de)
            sub_border_size=2.5,
            sub_shadow_offset=1,
            sub_auto="fuzzy",
            demuxer_mkv_subtitle_preroll="yes",   # gömülü PGS, ortasına sarınca da görünsün
            slang="tur,tr,eng,en",
            alang="tur,tr,eng,en",
            # Görüntü ses saatine göre, yalnızca kare değişince çizilir. display-resample her monitör
            # yenilemesinde (240 Hz) yeniden çiziyordu: boşuna güç. 240 Hz'de 48/60 fps zaten tam oturuyor.
            video_sync="audio",
            log_handler=self._log,
            loglevel="warn",
        )
        self.durum = ""          # arayüzde gösterilecek kısa açıklama
        self.mod = None          # None: düz oynatma, VS: mpv içinde RIFE, GPU: 4K motoru
        self.yol = None
        self.boyut = (0, 0)      # son bilinen video boyutu (GPU modunda mpv görüntü çözmez)
        self.hdr_tepe = None     # HDR10 videoda tepe parlaklık (nit), SDR'de None
        self.saat = MpvSaati()
        # Arayüzün bağladığı geri çağrılar (mpv iş parçacığından çağrılır)
        self.gpu_baslat = lambda yol: None
        self.gpu_bitir = lambda: None
        self.yeniden_basladi = lambda konum: None
        self.altyazi_degisti = lambda metin: None   # 4K modunda altyazıyı arayüz çizer
        self.bildirim = lambda metin: None          # ekranda kısa bildirim (arayüz bağlar)
        self.bitti = lambda: None                   # video sona geldi (keep-open: mpv son karede bekler)
        # Arayüz mpv'ye doğrudan sormaz (mpv filtre kurarken meşgulse arayüz donar);
        # mpv değişiklikleri kendisi bildirir, son değerler burada tutulur.
        self.d = {}
        for ad in ("time-pos", "duration", "pause", "container-fps", "estimated-vf-fps", "track-list",
                   "volume", "mute", "sub-delay", "audio-delay", "sub-visibility"):
            self.p.observe_property(ad, self._kaydet)
        self.altyazi_stili_uygula()
        self._golgelendirici_takili = False
        try:
            AYAR_KLASORU.mkdir(parents=True, exist_ok=True)
            GOLGELENDIRICI.write_text(efektler.mpv_golgelendirici(), encoding="utf-8")
            self.goruntu_uygula()
        except OSError:
            log.exception("Görüntü ayarı gölgelendiricisi yazılamadı")
        self.p.observe_property("video-params", self._video_degisti)
        self.p.observe_property("sub-text", lambda _a, m: self.altyazi_degisti(m or ""))
        self.p.observe_property("path", self._yol_degisti)
        self.p.observe_property("eof-reached", lambda _a, son: son and self.bitti())
        self.p.event_callback("playback-restart")(self._yeniden_basladi)
        self.p.event_callback("file-loaded")(lambda _o: self._altyazilari_bul())

    def _kaydet(self, ad, deger):
        self.d[ad] = deger
        if ad in ("time-pos", "pause"):
            self.saat.guncelle(self.d.get("time-pos"), bool(self.d.get("pause")))

    def _yeniden_basladi(self, _olay):
        # İleri/geri sarma bitti: 4K motoru yeni konumdan devam etsin
        konum = self.p.time_pos
        if konum is not None:
            self.saat.guncelle(konum, bool(self.d.get("pause")))
            if self.mod == GPU:
                self.yeniden_basladi(konum)

    # --- oynatma ---
    def ac(self, yol: str):
        self._moddan_cik()
        self.yol, self.boyut, self.hdr_tepe = os.path.normpath(yol) if "://" not in yol else yol, (0, 0), None
        self.p.command_async("loadfile", self.yol)

    def _yol_degisti(self, _ad, yol):
        # Dosya mpv'nin kendisi tarafından açıldıysa (pencereye bırakma) durumu sıfırla
        if yol and yol != self.yol:
            self._moddan_cik()
            self.yol, self.boyut, self.hdr_tepe = yol, (0, 0), None

    def _altyazilari_bul(self):
        """Videonun klasöründeki altyazı dosyalarını menüye ekler (seçmeden).
        mpv yalnızca adı videoya benzeyenleri bulur; tek videolu film klasörlerinde adlar çoğu
        zaman farklıdır (ör. 1080p altyazı, 2160p video), o yüzden orada hepsi eklenir."""
        if not self.yol or "://" in self.yol:
            return
        video = Path(self.yol)
        try:
            dosyalar = list(video.parent.iterdir())
        except OSError:
            return
        videolar = [f for f in dosyalar if f.suffix.lower() in VIDEO_UZANTI]
        yuklu = {os.path.normcase(t.get("external-filename") or "") for t in (self.p.track_list or [])}
        for f in sorted(dosyalar):
            if f.suffix.lower() not in ALTYAZI_UZANTI or os.path.normcase(str(f)) in yuklu:
                continue
            benzer = difflib.SequenceMatcher(None, f.stem.lower(), video.stem.lower()).ratio() > 0.6
            if len(videolar) == 1 or benzer:
                self.p.command_async("sub-add", str(f), "auto")

    # --- altyazı ve ses ---
    def altyazi_ekle(self, yol: str):
        """Altyazıyı ekleyip seç; sonuç bildirim() ile kullanıcıya gösterilir."""
        ad = Path(yol).name
        log.info("Altyazı ekleniyor: %s", yol)

        def bitti(hata, _sonuc):
            if hata:
                log.error("Altyazı eklenemedi: %s (%s)", yol, hata)
                self.bildirim(t("Altyazı açılamadı: ", "Could not open subtitle: ") + ad)
            else:
                self.bildirim(t("Altyazı açıldı: ", "Subtitle loaded: ") + ad)
        self.p.command_async("sub-add", yol, "select", callback=bitti)

    def ses_kanal_ayarla(self, kanal: str):
        self.ayarlar["ses_kanal"] = kanal
        self.ayarlar.kaydet()
        self.ayarla("audio-channels", kanal)

    def gece_modu_ayarla(self, acik: bool):
        self.ayarlar["gece_modu"] = acik
        self.ayarlar.kaydet()
        self.ayarla("af", self._ses_zinciri())

    def _ses_zinciri(self):
        """Ekolayzer (bas/tiz/10 bant) + gece modu; ikisi de kapalıysa boş. Ekolayzerin takılı olup
        olmadığı burada tutulur (mpv'ye eşzamanlı sorulmaz: meşgulse arayüz donar)."""
        eq = efektler.ses_filtresi(self.ayarlar["ses_ayar"])
        self._eq_takili = bool(eq)
        return ",".join(p for p in (eq, GECE_FILTRESI if self.ayarlar["gece_modu"] else "") if p)

    def ses_uygula(self):
        """ayarlar["ses_ayar"] değişti. Ekolayzer takılıysa değerler komutla anında değişir (ses kesilmez),
        takılı değilse ya da kaldırılacaksa zincir yeniden kurulur."""
        s = self.ayarlar["ses_ayar"]
        if self._eq_takili and not efektler.ses_notr(s):
            for hedef, komut, deger in efektler.ses_komutlari(s):
                self.p.command_async("af-command", "eq", komut, deger, hedef)
        else:
            self.ayarla("af", self._ses_zinciri())

    def goruntu_uygula(self):
        """ayarlar["goruntu"] değişti: gölgelendirici parametreleri (oynarken/duraklatılmışken anında).
        Hepsi varsayılandaysa gölgelendirici çıkarılır (boşuna çizim yükü olmasın)."""
        g = self.ayarlar["goruntu"]
        if efektler.goruntu_notr(g):
            if self._golgelendirici_takili:
                self.p.command_async("change-list", "glsl-shaders", "clr", "")
                self._golgelendirici_takili = False
            return
        secenek = ",".join(f"{k}={v:.5f}" for k, v in efektler.goruntu_parametreleri(g).items())
        self.ayarla("glsl-shader-opts", secenek)
        if not self._golgelendirici_takili:
            self.p.command_async("change-list", "glsl-shaders", "append", str(GOLGELENDIRICI))
            self._golgelendirici_takili = True

    def altyazi_stili(self, **degisiklik):
        """alt_olcek / alt_font / alt_renk / alt_kalin / alt_kutu ayarlarından birini değiştir ve uygula."""
        self.ayarlar.update(degisiklik)
        self.ayarlar["alt_olcek"] = round(min(max(self.ayarlar["alt_olcek"], 0.5), 2.5), 2)
        self.ayarlar.kaydet()
        self.altyazi_stili_uygula()

    def altyazi_stili_uygula(self):
        a = self.ayarlar
        self.ayarla("sub-scale", a["alt_olcek"])
        self.ayarla("sub-font", a["alt_font"])
        self.ayarla("sub-color", a["alt_renk"])
        self.ayarla("sub-bold", "yes" if a["alt_kalin"] else "no")
        self.ayarla("sub-border-style", "background-box" if a["alt_kutu"] else "outline-and-shadow")
        self.ayarla("sub-back-color", "#A0000000")

    def kaydir(self, ozellik: str, miktar: float):
        """sub-delay / audio-delay gibi değerleri artır-azalt (miktar None ise sıfırla)."""
        if miktar is None:
            self.ayarla(ozellik, 0)
        else:
            self.p.command_async("add", ozellik, miktar)

    def ayarla(self, ad, deger):
        """mpv özelliğini beklemeden değiştir (arayüz donmasın)."""
        self.p.command_async("set", ad, str(deger))

    def oynat_duraklat(self):
        self.p.command_async("cycle", "pause")

    def atla(self, saniye: float, goreli=True):
        self.p.command_async("seek", saniye, "relative" if goreli else "absolute+exact")

    def kapat(self):
        self._moddan_cik()
        self.p.terminate()

    # --- akıcılık ---
    def akicilik_ayarla(self, acik: bool):
        self.ayarlar["akicilik"] = acik
        self.ayarlar.kaydet()
        self._uygula()

    def yeniden_kur(self):
        """Ayar değişti (hedef fps vb.): modu kapatıp yeniden aç."""
        self._moddan_cik()
        self._uygula()

    def _video_degisti(self, _ad, deger):
        self.d["video-params"] = deger
        if deger:
            if deger.get("gamma") in (None, "auto"):
                return  # renk bilgisi henüz gelmedi (HDR/SDR kararı için beklenir)
            self.boyut = (deger.get("w", 0), deger.get("h", 0))
            # mpv sig-peak'i SDR beyazının (203 nit) katı olarak verir
            if deger.get("gamma") == "pq":
                self.hdr_tepe = float(deger.get("sig-peak") or 1000 / 203) * 203
            else:
                self.hdr_tepe = None
            # Yeni dosya ya da çözünürlük değişti: kararı yeniden ver
            if self.mod is None:
                self._uygula()

    def _uygula(self):
        istenen = self._karar(*self.boyut, self.d.get("container-fps") or 0)
        if istenen == self.mod:
            return
        self._moddan_cik()
        if istenen == VS:
            self.ayarlar.kaydet()  # betik ayarları bu dosyadan okur
            self.ayarla("hwdec", "nvdec-copy")  # VapourSynth kareyi ana bellekte ister
            self.ayarla("vf", f"vapoursynth=file={FILTRE.as_posix()}:buffered-frames=8:concurrent-frames=8")
        elif istenen == GPU:
            # mpv motor hazırlanırken normal görüntüyü göstermeye devam eder (siyah ekran yok);
            # ilk akıcı kare gösterilince görüntüyü bırakır (gpu_goruntuye_gec)
            self.gpu_baslat(self.yol)
        self.mod = istenen

    def gpu_goruntuye_gec(self):
        """4K motoru ilk karesini gösterdi: mpv yalnızca ses ve saat olarak kalır, görüntü çözmez."""
        if self.mod == GPU:
            self.ayarla("vid", "no")

    def _moddan_cik(self):
        if self.mod == VS:
            self.ayarla("vf", "")
            self.ayarla("hwdec", "auto-safe")
        elif self.mod == GPU:
            self.gpu_bitir()
            self.ayarla("vid", "auto")
        self.mod = None

    def _karar(self, w, h, fps):
        destek, neden = akicilik_destegi()
        if not destek:  # RTX yok: normal oynatıcı
            self.durum = t("Akıcılık kullanılamıyor: ", "Smoothing unavailable: ") + neden
            return None
        if not self.ayarlar["akicilik"]:
            self.durum = t("Akıcılık kapalı", "Smoothing off")
            return None
        if not w or not fps:
            self.durum = ""
            return None
        if fps > AKICI_KAYNAK_FPS:
            self.durum = t(f"Video zaten {fps:.0f} fps", f"Video is already {fps:.0f} fps")
            return None
        if TEK_MOTOR or w * h > RIFE_PIKSEL_SINIRI:
            hdr = " · HDR→SDR" if self.hdr_tepe else ""
            dort_k = "4K " if w * h > RIFE_PIKSEL_SINIRI else ""
            hedef, _ = gpu_parametreleri(self.ayarlar, w, h)
            self.durum = (f"{dort_k}{t('Akıcı', 'Smooth')} {hedef} fps · RIFE {self.ayarlar['model_4k'][1:]}{hdr}"
                          f" · {t('ekran kartı', 'GPU')}")
            return GPU
        self.durum = f"{t('Akıcı', 'Smooth')} {self.ayarlar['hedef_fps']} fps · RIFE {self.ayarlar['model'][1:].replace('_', '.')}"
        return VS

    def cikis_fps(self):
        """Filtreden çıkan gerçek kare hızı (None: henüz yok / hazırlanıyor)."""
        return self.d.get("estimated-vf-fps")

    def _log(self, seviye, bilesen, mesaj):
        if bilesen == "vapoursynth" or seviye in ("error", "fatal", "warn"):
            log.info("mpv/%s %s: %s", bilesen, seviye, mesaj.strip())
