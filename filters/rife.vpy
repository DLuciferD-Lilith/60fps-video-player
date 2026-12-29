# SPDX-License-Identifier: GPL-3.0-only  (vs-mlrt yöntemine dayanır; dağıtılan programa girmez)
# mpv'nin VapourSynth filtresi bu betiği çalıştırır.
# mpv'nin verdiği değişkenler: video_in (klip), container_fps, display_fps
# Ayarlar AKICI_AYAR ortam değişkeninin gösterdiği JSON dosyasından okunur (oynatıcı yazar);
# komut satırı testleri için AKICI_HEDEF_FPS / AKICI_KAT / AKICI_MODEL / AKICI_SAHNE_ESIK de geçerlidir.
import json
import os
from fractions import Fraction

import vapoursynth as vs
import vsmlrt

core = vs.core

ayar = {}
try:
    with open(os.environ["AKICI_AYAR"], encoding="utf-8") as f:
        ayar = json.load(f)
except (KeyError, OSError, ValueError):
    pass

hedef_fps = float(os.environ.get("AKICI_HEDEF_FPS", ayar.get("hedef_fps", 60)))
sabit_kat = os.environ.get("AKICI_KAT")
model = getattr(vsmlrt.RIFEModel, os.environ.get("AKICI_MODEL", ayar.get("model", "v4_25")))
sahne_esik = float(os.environ.get("AKICI_SAHNE_ESIK", ayar.get("sahne_esik", 0.12)))

clip = video_in  # noqa: F821 (mpv tanımlar)
kaynak_fps = Fraction(container_fps).limit_denominator(1001)  # noqa: F821  23.976 -> 24000/1001
clip = core.std.AssumeFPS(clip, fpsnum=kaynak_fps.numerator, fpsden=kaynak_fps.denominator)

if sabit_kat:
    kat = Fraction(sabit_kat)
else:
    # Yarım adımlara yuvarla: 23.976 -> 2.5 kat (59.94), 30 -> 2 kat (60)
    kat = Fraction(round(hedef_fps / float(kaynak_fps) * 2), 2)

if kat <= 1:
    clip.set_output()
else:
    # Sahne geçişlerini işaretle: RIFE kesmelerde iki sahneyi karıştırmasın
    kucuk = core.resize.Bilinear(clip, 480, 270, format=vs.GRAY8)
    sc = core.misc.SCDetect(kucuk, threshold=sahne_esik)
    clip = core.std.CopyFrameProps(clip, sc, props=["_SceneChangeNext", "_SceneChangePrev"])

    matris = "709" if clip.height > 576 else "170m"
    rgb = core.resize.Bicubic(clip, format=vs.RGBH, matrix_in_s=matris)

    # RIFE boyutların 64'ün katı olmasını ister (1608, 1080, 2160 değil): kenar ekle, sonra kırp
    sag, alt = -clip.width % 64, -clip.height % 64
    rgb = core.std.AddBorders(rgb, right=sag, bottom=alt)

    backend = vsmlrt.Backend.TRT(fp16=True, num_streams=4, use_cuda_graph=True, output_format=1)
    out = vsmlrt.RIFE(
        rgb,
        multi=int(kat) if kat.denominator == 1 else kat,
        model=model,
        backend=backend,
        video_player=kat.denominator != 1,
        _implementation=1,
    )

    out = core.std.Crop(out, right=sag, bottom=alt)
    out = core.resize.Bicubic(out, format=clip.format.id, matrix_s=matris)
    out.set_output()
