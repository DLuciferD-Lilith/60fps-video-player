"""4K modunda altyazı katmanı: ASS stilleri/konumları ve PGS (resim) altyazılar tam desteklenir.

4K modunda ana mpv görüntü çözmez (vid=no), bu yüzden altyazı da çizmez. Burada ikinci, sessiz ve
görüntüsüz bir mpv (vo=libmpv, render API) aynı dosyayı açar ve yalnızca altyazıyı şeffaf bir OpenGL
dokusuna çizer; GpuEkran bu dokuyu videonun üstüne bindirir. Görüntü yerine kaynakla aynı en-boy
oranında, küçük ve tamamen şeffaf sahte bir video kullanılır (mpv altyazıyı ona göre yerleştirir,
4K kare çözmeye gerek kalmaz). libass ve mpv'nin altyazı çözücüleri çalıştığı için gömülü yazı tipleri,
renkler, konumlar, efektler ve Blu-ray PGS altyazılar ana oynatıcıdakiyle aynı görünür.

Katman ana mpv'yi izler: seçili altyazı, gecikme, görünürlük, stil, duraklatma ve konum (saat).
Altyazı seçili değilse duraklatılır ve hiç çizilmez (boşuna güç harcamasın).
"""
from OpenGL import GL
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QOpenGLContext

import mpv
from gunluk import log

SAHTE_GENISLIK = 256   # sahte videonun genişliği (piksel); yüksekliği kaynağın en-boy oranından
ESITLE_MS = 200        # ana oynatıcıyla eşitleme sıklığı
ATLA_ESIK = 0.25       # bu kadar saniyeden fazla kayarsa konum doğrudan atlanır
HIZ_ESIK = 0.02        # bu kadardan fazla kayarsa hız hafifçe ayarlanarak yakalanır


class AltyaziKatmani(QObject):
    yenile = Signal()   # duraklatılmışken altyazı değişti: ekran yeniden çizilsin

    def __init__(self, motor):
        """motor: ana MpvMotor (ses + saat). GL bağlamı etkinken gl_hazirla() çağrılmalı."""
        super().__init__()
        self.motor = motor
        w, h = motor.boyut
        sh = max(2, round(SAHTE_GENISLIK * h / w))
        self.zaman = None             # katmanın konumu (mpv iş parçacığı yazar)
        self.izler = []               # katmanın altyazı izleri
        self._secili = None           # uygulanan seçim: ("dosya", yol) / ("iz", id) / None
        self._stil = None
        self.etkin = False            # çizilecek altyazı var mı
        self._duruk = True            # katmana son verilen duraklatma durumu (mpv'ye sorulmaz: arayüz donmasın)
        self.p = mpv.MPV(
            vo="libmpv", aid="no", osd_level=0, keep_open="yes", pause=True, hr_seek="yes",
            # MKV'ye gömülü PGS (resim) altyazı, ortasına sarınca da görünsün (geriden okur)
            demuxer_mkv_subtitle_preroll="yes",
            sub_auto="no", input_default_bindings=False, load_scripts=False, ytdl=False,
            lavfi_complex=f"color=c=black@0.0:s={SAHTE_GENISLIK}x{sh}:r=24,format=rgba[vo]",
            video_aspect_override=f"{w}:{h}",
            background="color", background_color="#00000000",
            sub_border_size=2.5, sub_shadow_offset=1,
            loglevel="warn", log_handler=lambda s, b, m: log.info("altyazı katmanı/%s %s: %s", b, s, m.strip()))
        self.p.observe_property("time-pos", lambda _a, d: setattr(self, "zaman", d))
        self.p.observe_property("track-list", lambda _a, d: setattr(self, "izler", d or []))
        self.rc = None
        self.fbo = None               # (fbo, doku, w, h)
        self.zamanlayici = QTimer(self, interval=ESITLE_MS, timeout=self.esitle)
        self.zamanlayici.start()

    # --- OpenGL (GUI iş parçacığında, GpuEkran'ın bağlamı etkinken) ---
    def gl_hazirla(self):
        baglam = QOpenGLContext.currentContext()
        self._gpa = mpv.MpvGlGetProcAddressFn(lambda _, ad: int(baglam.getProcAddress(ad) or 0))
        self.rc = mpv.MpvRenderContext(self.p, "opengl", opengl_init_params={"get_proc_address": self._gpa})
        # mpv iş parçacığından gelir; sinyal Qt tarafından GUI iş parçacığına taşınır
        self.rc.update_cb = self._mpv_guncelledi
        self.p.loadfile(self.motor.yol)  # görüntü çıkışı render bağlamı kurulduktan sonra açılabilir

    def _mpv_guncelledi(self):
        if self.motor.saat.duruk:     # oynarken ekran zaten her yeni karede çiziliyor
            self.yenile.emit()

    def _fbo_hazirla(self, w, h):
        if self.fbo and self.fbo[2:] == (w, h):
            return
        self._fbo_sil()
        doku = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, doku)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_NEAREST)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_NEAREST)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, w, h, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)
        fbo = GL.glGenFramebuffers(1)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, doku, 0)
        self.fbo = (fbo, doku, w, h)

    def _fbo_sil(self):
        if self.fbo:
            GL.glDeleteFramebuffers(1, [self.fbo[0]])
            GL.glDeleteTextures([self.fbo[1]])
            self.fbo = None

    def ciz(self, w, h, hedef_fbo, gl_sifirla):
        """Altyazıyı w x h (ekran pikseli) dokuya çizer ve hedef_fbo'ya (videonun üstüne) bindirir.
        Doku tüm pencereyi kaplar: mpv sahte videoyu da aynı en-boy oranıyla ortaladığı için altyazılar
        videonun dikdörtgenine denk gelir."""
        if not self.rc or not self.etkin:
            return
        self._fbo_hazirla(w, h)
        # Gösterim zamanını beklemesin: zamanlamayı ekran (GpuEkran) yapıyor; beklerse çizim ~12-40 ms bloklanıyordu
        self.rc.render(flip_y=False, opengl_fbo={"w": w, "h": h, "fbo": self.fbo[0]}, block_for_target_time=False)
        gl_sifirla()  # mpv kendi gölgelendiricisini ve durumunu bağlı bırakır
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, hedef_fbo)
        GL.glViewport(0, 0, w, h)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE_MINUS_SRC_ALPHA)  # mpv önceden çarpılmış alfa verir
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.fbo[1])
        GL.glBegin(GL.GL_QUADS)
        for tx, ty, x, y in ((0, 1, -1, -1), (1, 1, 1, -1), (1, 0, 1, 1), (0, 0, -1, 1)):
            GL.glTexCoord2f(tx, ty)
            GL.glVertex2f(x, y)
        GL.glEnd()
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_BLEND)

    def kapat(self):
        """GL bağlamı etkinken çağrılmalı (doku ve render bağlamı silinir)."""
        self.zamanlayici.stop()
        self._fbo_sil()
        if self.rc:
            self.rc.free()
            self.rc = None
        self.p.terminate()

    # --- ana oynatıcıyı izleme ---
    def atla(self, konum):
        """Ana oynatıcı sarıldı: hemen aynı konuma git."""
        self.p.command_async("seek", konum, "absolute+exact")
        self.zaman = konum

    def esitle(self):
        d = self.motor.d
        self._secim_uygula(d.get("track-list") or [])
        a = self.motor.ayarlar
        stil = (a["alt_olcek"], a["alt_font"], a["alt_renk"], a["alt_kalin"], a["alt_kutu"],
                d.get("sub-delay") or 0, d.get("sub-visibility", True))
        if stil != self._stil:
            self._stil = stil
            for ad, deger in (("sub-scale", stil[0]), ("sub-font", stil[1]), ("sub-color", stil[2]),
                              ("sub-bold", "yes" if stil[3] else "no"),
                              ("sub-border-style", "background-box" if stil[4] else "outline-and-shadow"),
                              ("sub-back-color", "#A0000000"), ("sub-delay", stil[5]),
                              ("sub-visibility", "yes" if stil[6] else "no")):
                self.p.command_async("set", ad, str(deger))
            self.yenile.emit()

        duruk = self.motor.saat.duruk or not self.etkin
        if duruk != self._duruk:
            self._duruk = duruk
            self.p.command_async("set", "pause", "yes" if duruk else "no")
        if not self.etkin or self.zaman is None:
            return
        hedef = self.motor.saat()
        fark = hedef - self.zaman
        if abs(fark) > ATLA_ESIK or (duruk and abs(fark) > 0.01):
            self.atla(hedef)
        elif abs(fark) > HIZ_ESIK:   # küçük kaymayı atlamadan, hızla yakala (altyazı yanıp sönmesin)
            self.p.command_async("set", "speed", str(round(1 + max(-0.05, min(0.05, fark)), 4)))
        else:
            self.p.command_async("set", "speed", "1")

    def _secim_uygula(self, ana_izler):
        """Ana oynatıcıda seçili altyazıyı katmanda da seç (dış dosyalar yolla, gömülüler numarayla)."""
        sec = next((t for t in ana_izler if t.get("type") == "sub" and t.get("selected")), None)
        if sec is None:
            istenen = None
        elif sec.get("external"):
            istenen = ("dosya", sec.get("external-filename"))
        else:
            istenen = ("iz", sec["id"])
        self.etkin = istenen is not None
        if istenen == self._secili:
            return
        if istenen is None:
            self.p.command_async("set", "sid", "no")
        elif istenen[0] == "iz":
            self.p.command_async("set", "sid", str(istenen[1]))
        else:
            mevcut = next((t["id"] for t in self.izler if t.get("type") == "sub"
                           and t.get("external-filename") == istenen[1]), None)
            if mevcut is None:
                if not self.izler:     # dosya henüz açılmadı: sonraki eşitlemede tekrar dene
                    return
                self.p.command_async("sub-add", istenen[1], "select")
            else:
                self.p.command_async("set", "sid", str(mevcut))
        log.info("Altyazı katmanı: %s", istenen)
        self._secili = istenen
        self.yenile.emit()
