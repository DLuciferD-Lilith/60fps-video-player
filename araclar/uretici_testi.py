"""4K motorunu pencere açmadan gerçek bir filmle uçtan uca ölçer: çözme → HDR → RIFE → halka.

Oynatıcıdaki gibi gerçek zamanlı bir saat çalışır, kareler zamanı gelince tüketilir. Ölçülenler:
gösterilen fps, geç kalıp atlanan ara kareler, ekran kartı gücü ve yükü. Pencere/OpenGL kopyası olmadığı
için gerçek oynatıcıda güç birkaç W daha yüksek olur.

    runtime\\vs\\python_utf8.exe araclar\\uretici_testi.py [--model v4.6|v4.25] [--fps 48] [--bas 1800] [--sure 30]
                                                          [--kaydet dosya.npy]   # 10. ara kareyi kaydeder
"""
import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
VARSAYILAN = os.environ.get("AKICI_TEST_VIDEO")   # test videosunun yolu


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=VARSAYILAN)
    ap.add_argument("--model", default="v4.6")
    ap.add_argument("--fps", type=float, default=48)
    ap.add_argument("--bas", type=float, default=1800)
    ap.add_argument("--sure", type=float, default=30)
    ap.add_argument("--hdr", type=float, default=1000, help="HDR tepe parlaklığı (nit), SDR için 0")
    ap.add_argument("--kaydet")
    ap.add_argument("--atla", action="store_true", help="her 5 sn'de bir ileri/geri sar (sarma testi)")
    a = ap.parse_args()
    if not a.video:
        ap.error("--video verin (ya da AKICI_TEST_VIDEO ortam değişkenini ayarlayın)")

    from gpu4k import trt_ortak
    from gpu4k.uretici import Uretici

    print(f"TensorRT: {trt_ortak.SURUM}, model {a.model}, hedef {a.fps:g} fps", flush=True)
    t0 = time.perf_counter()
    baslangic = [None]

    kayma = [0.0]  # sarma testinde saate eklenen

    def saat():  # oynatıcıdaki mpv saatinin yerine: başlayana kadar a.bas'ta durur
        return a.bas if baslangic[0] is None else a.bas + kayma[0] + time.perf_counter() - baslangic[0]

    u = Uretici(a.video, a.model, a.fps, 0.12, saat, 0.5, a.hdr or None)
    print(f"hazırlık: {time.perf_counter() - t0:.1f} sn ({u.w}x{u.h}, çıkış {u.cikis_fps:g} fps)", flush=True)
    u.start()
    while not u.hazir and u.hata is None:  # ilk kareler
        time.sleep(0.01)
    print(f"ilk kare: {time.perf_counter() - t0:.1f} sn", flush=True)

    guc = []
    p = subprocess.Popen(["nvidia-smi", "--query-gpu=power.draw,utilization.gpu", "--format=csv,noheader,nounits",
                          "-lms", "250"], stdout=subprocess.PIPE, text=True)

    def oku():
        for satir in p.stdout:
            if baslangic[0] and time.perf_counter() - baslangic[0] > 2:  # ilk 2 sn geçiş
                try:
                    guc.append(tuple(float(x) for x in satir.split(",")))
                except ValueError:
                    pass

    threading.Thread(target=oku, daemon=True).start()
    baslangic[0] = time.perf_counter()
    gosterilen, eksik_saniye, son_zaman = 0, [], None
    araliklar = []
    kaydedildi = False
    sarmalar, sonraki_sarma, sarma_ani = [], 5.0, None
    gec_anlari, son_gec = [], 0
    while time.perf_counter() - baslangic[0] < a.sure and u.hata is None:
        if a.atla and time.perf_counter() - baslangic[0] > sonraki_sarma:
            sonraki_sarma += 5
            kayma[0] += 600 if len(sarmalar) % 2 == 0 else -400
            u.atla(saat())
            sarma_ani = time.perf_counter()
        simdi = saat()
        with u.kilit:
            kareler = []
            while u.hazir and u.hazir[0][0] <= simdi:
                kareler.append(u.hazir.popleft())
        if kareler and sarma_ani and abs(kareler[-1][0] - simdi) < 0.1:
            sarmalar.append(round((time.perf_counter() - sarma_ani) * 1000))
            sarma_ani = None
        for i, (zaman, slot) in enumerate(kareler):
            if i == len(kareler) - 1:  # ekranda en yenisi gösterilir, gerisi atlanmış sayılır
                gosterilen += 1
                if son_zaman is not None:
                    araliklar.append(zaman - son_zaman)
                son_zaman = zaman
                if a.kaydet and not kaydedildi and u.sayac["ara"] >= 10 and round((zaman - u.t0) * u.cikis_fps) % 2:
                    rgba = np.empty((u.h, u.w, 4), np.uint8)
                    u.slotlar[slot].indir(rgba)
                    np.save(a.kaydet, rgba[..., :3])
                    kaydedildi = True
            u.birak(slot)
        if u.sayac["gec"] != son_gec:
            son_gec = u.sayac["gec"]
            gec_anlari.append(round(time.perf_counter() - baslangic[0], 2))
        time.sleep(0.001)
    p.terminate()
    u.durdur()
    if u.hata:
        print(u.hata)
        return
    sure = time.perf_counter() - baslangic[0]
    aralik = np.array(araliklar) * 1000
    beklenen = 1000 / u.cikis_fps
    print(f"gösterilen: {gosterilen / sure:.2f} fps (hedef {u.cikis_fps:g}); ara kare {u.sayac['ara']}, "
          f"geç kalıp atlanan {u.sayac['gec']}, sahne kesmesi {u.sayac['sahne']}")
    print(f"kare aralığı: ort {aralik.mean():.1f} ms, beklenen {beklenen:.1f}; "
          f"{(aralik > beklenen * 1.5).sum()} takılma (>1,5 kat)")
    if sarmalar:
        print("sarmadan sonra ilk kareye kadar (ms):", sarmalar)
    if gec_anlari:
        print("geç kalma anları (sn):", gec_anlari)
    if guc:
        g = np.array(guc)
        print(f"güç: ort {g[:, 0].mean():.0f} W (en çok {g[:, 0].max():.0f}), kart yükü ort %{g[:, 1].mean():.0f}")
    sys.stdout.flush()
    os._exit(0)  # çözücü iş parçacığını beklemeden çık


if __name__ == "__main__":
    main()
