"""Gerçek oynatıcıyı (pencere + mpv + 4K motoru + OpenGL) küçük ve odak almadan açıp ölçer.

Pencere ekranın sağ altında küçük açılır, klavye odağını almaz (kullanıcının yazdıkları oynatıcıya gitmez),
ses kapalıdır. Ayarlar dosyası değiştirilmez.
    runtime\\vs\\python_utf8.exe araclar\\pencere_testi.py [video] [--bas 1800] [--sure 25]
"""
import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import gunluk  # noqa: E402
from player_ui import Pencere  # noqa: E402
from settings import Ayarlar  # noqa: E402

VARSAYILAN = os.environ.get("AKICI_TEST_VIDEO")   # test videosunun yolu


class SaltOkunurAyarlar(Ayarlar):
    def kaydet(self, *a, **k):  # test ayar dosyasını değiştirmesin
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default=VARSAYILAN)
    ap.add_argument("--bas", type=float, default=1800)
    ap.add_argument("--sure", type=float, default=25)
    ap.add_argument("--fps", type=int, choices=[48, 60, 120], help="hedef kare hızı (ayar dosyası değişmez)")
    ap.add_argument("--altyazi", help="açılışta eklenecek altyazı dosyası")
    ap.add_argument("--resim", help="her 4 sn'de ekran görüntüsü: <önek>_<n>.png")
    ap.add_argument("--boyut", default="640x360", help="pencere boyutu")
    ap.add_argument("--model", choices=["v4.6", "v4.25"], help="4K kalitesi (ayar dosyası değişmez)")
    ap.add_argument("--dil", choices=["tr", "en"], help="arayüz dili (ayar dosyası değişmez)")
    ap.add_argument("--kapali", action="store_true", help="akıcılık kapalı (normal oynatma)")
    ap.add_argument("--senaryo", help="zamanlı işlemler, ör. '8:dur,10:atla:-20,12:oyna,14:resim:ad,16:sid:no,"
                    "18:akici:0,22:akici:1,26:kalite:v4.25,32:ac:<dosya>' (sn, pencere açılışından)")
    a = ap.parse_args()
    if not a.video:
        ap.error("video yolu verin (ya da AKICI_TEST_VIDEO ortam değişkenini ayarlayın)")

    gunluk.kur()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    ayarlar = SaltOkunurAyarlar()
    if a.fps:
        ayarlar["hedef_fps"] = a.fps
        # ≤1440p filtresi (filters/rife.vpy) ayarı dosyadan okur; dosyayı değiştirmeden ortam değişkeniyle ver
        os.environ["AKICI_HEDEF_FPS"] = str(a.fps)
    if a.model:
        ayarlar["model_4k"] = a.model
    if a.dil:
        ayarlar["dil"] = a.dil
    if a.kapali:
        ayarlar["akicilik"] = False
    p = Pencere(ayarlar, a.video)
    p.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    ekran = app.primaryScreen().availableGeometry()
    pw, ph = (int(x) for x in a.boyut.split("x"))
    p.setGeometry(ekran.right() - pw - 20, ekran.bottom() - ph - 40, pw, ph)
    p.show()
    p.motor.p.mute = True

    olcum, bas = [], time.perf_counter()
    surec = psutil.Process()
    surec.cpu_percent(None)
    psutil.cpu_percent(None)
    guc = []  # (W, %) arka planda: nvidia-smi GUI iş parçacığını ~50 ms bloklayıp kare atlatıyordu
    smi = subprocess.Popen(["nvidia-smi", "--query-gpu=power.draw,utilization.gpu", "--format=csv,noheader,nounits",
                            "-lms", "500"], stdout=subprocess.PIPE, text=True)

    def smi_oku():
        for satir in smi.stdout:
            try:
                guc.append(tuple(float(x) for x in satir.split(",")))
            except ValueError:
                pass
    threading.Thread(target=smi_oku, daemon=True).start()
    durum = {"sarildi": False, "basladi": None}
    islemler = []
    for parca in (a.senaryo.split(",") if a.senaryo else []):
        t, islem, *arg = parca.split(":", 2)
        islemler.append((float(t), islem, arg[0] if arg else ""))

    def islem_yap(islem, arg):
        if islem == "dur":
            p.motor.p.pause = True
        elif islem == "oyna":
            p.motor.p.pause = False
        elif islem == "atla":
            p.motor.atla(float(arg))
        elif islem == "sid":
            p.motor.ayarla("sid", arg)
        elif islem == "akici":
            p.akici.setChecked(arg == "1")
        elif islem == "kalite":
            p.kalite_sec(arg)
        elif islem == "ac":
            p.ac(arg)
        elif islem == "katman":  # altyazı katmanının durumu (tanı)
            k = getattr(p.gpu, "katman", None) if p.gpu else None
            if k:
                print(f"  katman: zaman {k.zaman}, etkin {k.etkin}, seçili {k._secili}, duruk {k._duruk}, "
                      f"sid {k.p.sid}, pause {k.p.pause}", flush=True)
        elif islem == "mpvresim":  # ana mpv'nin kendi görüntüsü (normal oynatma), altyazı dahil
            p.motor.p.command("screenshot-to-file", f"{arg}.png", "subtitles")
        elif islem == "menu":  # menüleri açmadan resim olarak kaydet: <önek>_<ad>.png
            from ui import menuler
            from PySide6.QtWidgets import QMenu
            for ad, kur in (("sagtik", None), ("altyazi", menuler.altyazi_menusu), ("ses", menuler.ses_menusu),
                            ("ayar", menuler.akicilik_menusu)):
                m = menuler.sag_tik_menusu(p) if kur is None else QMenu(p)
                if kur:
                    kur(m, p)
                m.adjustSize()
                m.grab().save(f"{arg}_{ad}.png")
        elif islem == "resim":
            (p.gpu.grabFramebuffer() if p.gpu else p.grab().toImage()).save(f"{arg}.png")
        print(f"  [{islem} {arg}] konum {p.motor.p.time_pos or 0:.1f} sn; durum: {p.motor.durum}", flush=True)

    def tik():
        gecen = time.perf_counter() - bas
        while islemler and islemler[0][0] <= gecen:
            islem_yap(*islemler.pop(0)[1:])
        if not durum["sarildi"] and p.motor.p.duration:
            p.motor.p.command_async("seek", a.bas, "absolute")
            durum["sarildi"] = True
            if a.altyazi:
                p.motor.altyazi_ekle(a.altyazi)
        if p.gpu_hata or (p.gpu and p.gpu.uretici and p.gpu.uretici.hata):
            print("HATA:", p.gpu_hata or p.gpu.uretici.hata, flush=True)
            app.quit()
            return
        gpu_modu = bool(p.gpu and p.gpu.uretici)
        fps = p.gpu.cikis_fps() if gpu_modu else p.motor.cikis_fps()  # ≤1440p: mpv + VapourSynth yolu
        if fps and durum["basladi"] is None:
            durum["basladi"] = gecen
            print(f"4K motoru {gecen:.1f} sn'de başladı; durum: {p.motor.durum}", flush=True)
        if durum["basladi"] is not None and gecen - durum["basladi"] > 3:
            if gpu_modu and "ilk" not in durum:  # ölçüm başı: açılış/sarma sayılmasın
                durum["ilk"] = (p.gpu.atlanan, dict(p.gpu.uretici.sayac), id(p.gpu.uretici))
            w = guc[-1] if guc else (0.0, 0.0)
            # işlemci: tüm sistem ve yalnızca oynatıcı süreci (tüm çekirdeklerin yüzdesi olarak)
            olcum.append((fps, w[0], w[1], psutil.cpu_percent(None), surec.cpu_percent(None) / psutil.cpu_count()))
        if a.resim and durum["basladi"] is not None and int(gecen) % 4 == 0 and p.gpu:
            n = durum.setdefault("resim", 0)
            p.gpu.grabFramebuffer().save(f"{a.resim}_{n}.png")
            print(f"resim {n}: konum {p.motor.saat():.1f} sn", flush=True)
            durum["resim"] = n + 1
        if gecen > a.sure:
            if gpu_modu and "ilk" in durum:
                durum["son"] = (p.gpu.atlanan, dict(p.gpu.uretici.sayac), id(p.gpu.uretici))
            if not gpu_modu:  # mpv kapanmadan istatistikleri al
                mp = p.motor.p
                durum["mpv"] = (mp.frame_drop_count, mp.vo_delayed_frame_count, mp.width, mp.height,
                                mp.container_fps, p.motor.durum)
            app.quit()

    t = QTimer(interval=1000, timeout=tik)
    t.start()
    app.exec()
    smi.terminate()
    if olcum:
        fps = [o[0] for o in olcum if o[0]]
        print(f"gösterilen fps: ort {sum(fps) / len(fps):.2f}, en düşük {min(fps):.2f}; "
              f"güç ort {sum(o[1] for o in olcum) / len(olcum):.0f} W; kart yükü ort %"
              f"{sum(o[2] for o in olcum) / len(olcum):.0f}")
        print(f"işlemci: tüm sistem ort %{sum(o[3] for o in olcum) / len(olcum):.0f} "
              f"(en çok %{max(o[3] for o in olcum):.0f}), oynatıcı süreci ort %{sum(o[4] for o in olcum) / len(olcum):.1f}")
        if "mpv" in durum:
            d, g, w, h, kf, dm = durum["mpv"]
            print(f"mpv: atlanan kare {d}, geciken {g}, video {w}x{h} @ {kf} fps; durum: {dm}")
        elif p.gpu:
            print(f"ekranda atlanan kare: {p.gpu.atlanan}; saat düzeltmeleri (ms): "
                  f"{[round(x * 1000) for x in p.motor.saat.duzeltmeler]}")
        if "son" in durum and durum["ilk"][2] == durum["son"][2]:  # arada motor yeniden kurulduysa karşılaştırılamaz
            (a0, s0, _), (a1, s1, _) = durum["ilk"], durum["son"]
            print(f"ölçüm süresince: ekranda atlanan {a1 - a0}, ara kare {s1['ara'] - s0['ara']}, "
                  f"geç kalıp atlanan {s1['gec'] - s0['gec']}, sahne kesmesi {s1['sahne'] - s0['sahne']}")
    else:
        print("ölçüm yok: 4K motoru başlamadı")
    p.close()


if __name__ == "__main__":
    main()
