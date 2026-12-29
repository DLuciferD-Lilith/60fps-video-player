"""4K modu: görüntü baştan sona ekran kartında kalır.

  NVDEC (PyNvVideoCodec) -> RIFE TensorRT (cuda-python) -> OpenGL dokusu (CUDA-GL paylaşımı) -> ekran

Ses ve saat mpv'dedir (vid=no). Görüntü mpv'nin ses saatine göre seçilir; ileri sarma ve
duraklatma da mpv'den gelir. Üretici iş parçacığı ekranın birkaç kare önünde çalışır.
"""
import sys
import time
from collections import deque

from cuda.bindings import runtime as cudart
from OpenGL import GL
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from dil import t
from gunluk import log

ALTYAZI_FONT = "Segoe UI Semibold"


class GpuEkran(QOpenGLWidget):
    """Üreticinin karelerini mpv saatine göre ekrana basar."""
    cift_tik = Signal()
    tik = Signal()
    sag_tik = Signal()
    tekerlek = Signal(int)
    fare_hareket = Signal()
    ilk_kare = Signal()       # baslat()'tan sonraki ilk kare ekranda (mpv görüntüyü bırakabilir)

    def __init__(self, saat):
        super().__init__()
        self.saat = saat
        self.uretici = None
        self.doku = None
        self.kaynak = None            # CUDA'ya kayıtlı doku
        self.gosterilen = None        # (zaman, slot)
        self._ilk = False             # baslat()'tan sonraki ilk kare henüz gösterilmedi
        self.olcum = deque(maxlen=120)
        self.atlanan = 0              # tanı: zamanı geçtiği için hiç gösterilmeden atlanan kareler
        self.altyazi, self.stil = "", {}
        self.bildirim_metni, self.bildirim_bitis = "", 0.0
        self._alt_onbellek = None     # (anahtar, QPainterPath)
        # Altyazı katmanı (ASS/PGS tam destek, bkz. altyazi.py). Kurulamazsa altyazı burada düz metin olarak çizilir.
        self.katman_fabrika = None    # arayüz bağlar: () -> AltyaziKatmani
        self.katman = None
        self._katman_kur = False      # sıradaki çizimde (GL bağlamı etkinken) kurulsun
        self.setMouseTracking(True)
        # Görüntü ayarı (ui/efektler): None = varsayılan, gölgelendirici kullanılmaz (eski düz çizim)
        self.renk = None
        self._program = None
        self._program_hata = False
        # İmleç 2 sn hareketsiz kalınca gizlenir (mpv yolunda mpv'nin cursor-autohide'ı)
        self.imlec_gizle = QTimer(self, singleShot=True, interval=2000,
                                  timeout=lambda: self.setCursor(Qt.CursorShape.BlankCursor))
        # Monitör yenilemesi (240 Hz) yerine yalnızca sıradaki karenin zamanı gelince çiz
        self.zamanlayici = QTimer(self, singleShot=True, timeout=self.update)
        self.zamanlayici.setTimerType(Qt.TimerType.PreciseTimer)
        # Üretici iş parçacığı GIL'i varsayılan 5 ms'ye kadar tutup çizimi geciktiriyordu: 60 fps'te (16,7 ms aralık)
        # dakikada 4-9 kare atlanıyordu, 1 ms ile 0-1. Güç/işlemci farkı ölçülemedi.
        sys.setswitchinterval(0.001)

    def baslat(self, uretici):
        self.durdur()
        self.uretici = uretici
        uretici.start()
        self._ilk = True
        self._katman_kur = self.katman_fabrika is not None
        self.zamanlayici.start(5)

    def durdur(self):
        if self.uretici:
            self.uretici.durdur()
            self.uretici = None
        self.gosterilen = None
        self._katman_kur = False
        if self.katman:
            self.makeCurrent()
            try:
                self.katman.kapat()
            finally:
                self.doneCurrent()
            self.katman = None

    def katman_atla(self, konum):
        """Ana oynatıcı sarıldı (mpv iş parçacığından da çağrılabilir)."""
        if self.katman:
            self.katman.atla(konum)

    def _katmani_kur(self):
        self._katman_kur = False
        try:
            self.katman = self.katman_fabrika()
            self.katman.gl_hazirla()
            self.katman.yenile.connect(self.update)
            log.info("Altyazı katmanı hazır (ASS/PGS)")
        except Exception:  # noqa: BLE001 (altyazı düz metin olarak çizilmeye devam eder)
            log.exception("Altyazı katmanı kurulamadı; düz metin altyazıya dönülüyor")
            if self.katman:
                try:
                    self.katman.kapat()
                except Exception:  # noqa: BLE001
                    pass
            self.katman = None

    def altyazi_ayarla(self, metin, stil):
        """4K modunda mpv görüntü çizmediği için altyazıyı burada çiziyoruz (metin altyazılar).
        stil: alt_olcek, alt_font, alt_renk, alt_kalin, alt_kutu (ayarlardaki adlarla)."""
        self.altyazi, self.stil = metin, dict(stil)
        self.update()

    def goruntu_ayarla(self, parametreler):
        """efektler.goruntu_parametreleri() sözlüğü ya da None (varsayılan). Duraklatılmışken de hemen görünür."""
        self.renk = parametreler
        self.update()

    def _program_hazirla(self):
        if self._program or self._program_hata:
            return self._program
        try:
            from OpenGL.GL import shaders
            from ui.efektler import GL_KOSE, GL_PARCA, PARAMETRELER
            self._program = shaders.compileProgram(shaders.compileShader(GL_KOSE, GL.GL_VERTEX_SHADER),
                                                   shaders.compileShader(GL_PARCA, GL.GL_FRAGMENT_SHADER))
            self._uniform = {ad: GL.glGetUniformLocation(self._program, ad)
                             for ad in ("doku", "texel", *PARAMETRELER)}
        except Exception:  # noqa: BLE001 (görüntü ayarsız çizilmeye devam eder)
            log.exception("Görüntü ayarı gölgelendiricisi derlenemedi")
            self._program_hata = True
            self._program = None
        return self._program

    def bildir(self, metin, sure=2.5):
        """mpv'nin ekran yazısı 4K modunda görünmez; kısa bildirimleri burada çiziyoruz."""
        self.bildirim_metni, self.bildirim_bitis = metin, time.perf_counter() + sure
        self.update()

    def cikis_fps(self):
        if len(self.olcum) < 2:
            return None
        return (len(self.olcum) - 1) / (self.olcum[-1] - self.olcum[0])

    # --- OpenGL ---
    def initializeGL(self):
        GL.glClearColor(0, 0, 0, 1)

    def _doku_hazirla(self, w, h):
        if self.doku and self.doku[1:] == (w, h):
            return
        if self.kaynak:
            cudart.cudaGraphicsUnregisterResource(self.kaynak)
        tex = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, w, h, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)
        err, self.kaynak = cudart.cudaGraphicsGLRegisterImage(
            int(tex), GL.GL_TEXTURE_2D, cudart.cudaGraphicsRegisterFlags.cudaGraphicsRegisterFlagsWriteDiscard)
        if err != cudart.cudaError_t.cudaSuccess:
            raise RuntimeError(t("CUDA-GL paylaşımı kurulamadı: ", "CUDA-GL sharing failed: ") + str(err))
        self.doku = (tex, w, h)

    def _dokuya_yaz(self, ptr, w, h):
        """RGBA8 [h, w, 4] ekran kartı belleğini (işaretçi) dokuya kopyalar."""
        cudart.cudaGraphicsMapResources(1, self.kaynak, 0)
        _, dizi = cudart.cudaGraphicsSubResourceGetMappedArray(self.kaynak, 0, 0)
        cudart.cudaMemcpy2DToArray(dizi, 0, 0, ptr, w * 4, w * 4, h,
                                   cudart.cudaMemcpyKind.cudaMemcpyDeviceToDevice)
        cudart.cudaGraphicsUnmapResources(1, self.kaynak, 0)

    def _sec(self):
        """Saate göre gösterilecek en yeni kareyi seç, eskileri üreticiye geri ver."""
        u = self.uretici
        simdi = self.saat()
        sec = None
        with u.kilit:
            while u.hazir and u.hazir[0][0] <= simdi + 0.002:
                if sec is not None:
                    u.bos.append(sec[1])
                    self.atlanan += 1
                sec = u.hazir.popleft()
            if sec is not None:
                u.kilit.notify_all()
        return sec

    def _planla(self):
        """Sıradaki karenin gösterim zamanına kurulan tek seferlik zamanlayıcı."""
        u = self.uretici
        if not u:
            return
        with u.kilit:
            sonraki = u.hazir[0][0] if u.hazir else None
        bekle = 0.004 if sonraki is None else sonraki - self.saat()
        self.zamanlayici.start(int(min(max(bekle, 0.0), 0.05) * 1000))

    def _gl_sifirla(self):
        # QPainter ve mpv (altyazı) kendi gölgelendiricisini bağlı bırakır; eski usul GL çizimi için temizle.
        # mpv'nin bıraktığı hata kodları da boşaltılır (PyOpenGL onları bizim bir sonraki çağrımızda fırlatır).
        while GL.glGetError() != GL.GL_NO_ERROR:
            pass
        GL.glUseProgram(0)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        GL.glBindVertexArray(0)
        GL.glBindBuffer(GL.GL_PIXEL_UNPACK_BUFFER, 0)
        GL.glDisable(GL.GL_FRAMEBUFFER_SRGB)
        for i in range(4):
            GL.glDisableVertexAttribArray(i)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_SCISSOR_TEST)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_STENCIL_TEST)
        # mpv temizleme rengini kendi şeffaf arka planına çeviriyor: siyah bantlar şeffaf kalıyordu
        GL.glClearColor(0, 0, 0, 1)
        GL.glColorMask(True, True, True, True)

    def paintGL(self):
        self._gl_sifirla()
        GL.glViewport(0, 0, int(self.width() * self.devicePixelRatio()), int(self.height() * self.devicePixelRatio()))
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        u = self.uretici
        if not u:
            return
        if self._katman_kur and self.gosterilen:  # önce ilk kare görünsün, katman (ikinci mpv) sonra kurulur
            self._katmani_kur()
            self._gl_sifirla()
        yeni = self._sec()
        self._planla()
        if yeni:
            self._doku_hazirla(u.w, u.h)
            self._dokuya_yaz(u.slotlar[yeni[1]].ptr, u.w, u.h)
            if self.gosterilen:
                u.birak(self.gosterilen[1])
            self.gosterilen = yeni
            self.olcum.append(time.perf_counter())
            if self._ilk:
                self._ilk = False
                self.ilk_kare.emit()
        if not self.doku:
            return
        # En-boy oranını koru (siyah bantlar)
        r = self.devicePixelRatio()
        gw, gh = int(self.width() * r), int(self.height() * r)
        olcek = min(gw / u.w, gh / u.h)
        vw, vh = int(u.w * olcek), int(u.h * olcek)
        GL.glViewport((gw - vw) // 2, (gh - vh) // 2, vw, vh)
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self.doku[0])
        program = self._program_hazirla() if self.renk else None
        if program:
            GL.glUseProgram(program)
            un = self._uniform
            GL.glUniform1i(un["doku"], 0)
            GL.glUniform2f(un["texel"], 1.0 / u.w, 1.0 / u.h)
            for ad, deger in self.renk.items():
                GL.glUniform1f(un[ad], deger)
        GL.glBegin(GL.GL_QUADS)
        for tx, ty, x, y in ((0, 1, -1, -1), (1, 1, 1, -1), (1, 0, 1, 1), (0, 0, -1, 1)):
            GL.glTexCoord2f(tx, ty)
            GL.glVertex2f(x, y)
        GL.glEnd()
        if program:
            GL.glUseProgram(0)
        GL.glDisable(GL.GL_TEXTURE_2D)
        if self.katman:
            self.katman.ciz(gw, gh, self.defaultFramebufferObject(), self._gl_sifirla)
        elif self.altyazi:
            self._altyazi_ciz(QRectF((gw - vw) / 2 / r, (gh - vh) / 2 / r, vw / r, vh / r))
        if self.bildirim_metni and time.perf_counter() < self.bildirim_bitis:
            self._bildirim_ciz()

    def _bildirim_ciz(self):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        yazi = QFont("Segoe UI Semibold")
        yazi.setPointSizeF(12)
        p.setFont(yazi)
        fm = QFontMetricsF(yazi)
        kutu = QRectF(20, 20, fm.horizontalAdvance(self.bildirim_metni) + 28, fm.height() + 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 20, 24, 215))
        p.drawRoundedRect(kutu, 8, 8)
        p.setBrush(QColor("#ff7a1a"))
        p.drawRoundedRect(QRectF(kutu.x(), kutu.y(), 4, kutu.height()), 2, 2)
        p.setPen(QColor("#f4f4f6"))
        p.drawText(kutu, Qt.AlignmentFlag.AlignCenter, self.bildirim_metni)
        p.end()

    def _altyazi_ciz(self, video):
        """Beyaz yazı, siyah kontur; videonun alt kısmına ortalanmış. Yol önbelleğe alınır."""
        st = self.stil
        boyut = max(14.0, video.height() * 0.052 * st.get("alt_olcek", 1.0))
        anahtar = (self.altyazi, round(boyut, 1), round(video.width()), st.get("alt_font"), st.get("alt_kalin"))
        if not self._alt_onbellek or self._alt_onbellek[0] != anahtar:
            yazi = QFont(st.get("alt_font", ALTYAZI_FONT))
            yazi.setPixelSize(int(boyut))
            if st.get("alt_kalin"):
                yazi.setBold(True)
            fm = QFontMetricsF(yazi)
            yol = QPainterPath()
            satirlar = [s.strip() for s in self.altyazi.splitlines() if s.strip()]
            for i, satir in enumerate(satirlar):
                x = (video.width() - fm.horizontalAdvance(satir)) / 2
                y = -(len(satirlar) - 1 - i) * fm.lineSpacing()
                yol.addText(QPointF(x, y), yazi, satir)
            self._alt_onbellek = (anahtar, yol, boyut)
        _, yol, boyut = self._alt_onbellek
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(video.x(), video.bottom() - video.height() * 0.07)
        if st.get("alt_kutu"):
            kutu = yol.boundingRect().adjusted(-boyut * 0.4, -boyut * 0.2, boyut * 0.4, boyut * 0.25)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 160))
            p.drawRoundedRect(kutu, boyut * 0.2, boyut * 0.2)
        else:
            p.setPen(QPen(QColor(0, 0, 0, 230), boyut * 0.14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                          Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(yol)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(st.get("alt_renk", "#FFFFFF"))))
        p.drawPath(yol)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.tik.emit()
        elif e.button() == Qt.MouseButton.RightButton:
            self.sag_tik.emit()

    # Windows ikinci tıkı çift tık olarak verir: o da tık sayılır, çift tıkı Pencere zamanlar
    # (fare tıklar arasında birkaç px kayınca Windows çift tık saymıyordu)
    mouseDoubleClickEvent = mousePressEvent

    def wheelEvent(self, e):
        self.tekerlek.emit(1 if e.angleDelta().y() > 0 else -1)

    def mouseMoveEvent(self, e):
        self.unsetCursor()
        self.imlec_gizle.start()
        self.fare_hareket.emit()

    def showEvent(self, e):
        super().showEvent(e)
        self.imlec_gizle.start()

    def leaveEvent(self, e):
        self.imlec_gizle.stop()
        self.unsetCursor()
        super().leaveEvent(e)
