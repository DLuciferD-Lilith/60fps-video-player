"""RIFE ara kare üretimi: TensorRT, tamamen ekran kartı belleğinde (torch'suz).

İki model, aynı arayüz (ara_kare(k0, k1, t) -> Kare):
  RIFE 4.6  (Verimli): vs-mlrt ONNX'i; 11 kanal girdi (iki kare, zaman, koordinat ızgarası, ölçek sabitleri).
  RIFE 4.25 (Yüksek) : büyük ve hızlı harekette belirgin şekilde daha temiz, ~2 kat güç. Her kaynak karenin
                       "Head" özellikleri ayrı küçük bir motorla bir kez hesaplanır, iki ara karede kullanılır.
Hareket hesabı ölçeği (olcek=0.5: akış yarım çözünürlükte, çıkış yine tam boyut) ONNX'e gömülüdür.
ONNX dosyaları modeller/ klasöründe (araclar/modelleri_hazirla.py ile bir kez üretildi).
"""
import os
from pathlib import Path

import numpy as np

from dil import t
from gpu4k import cuda_isler as ci
from gpu4k.trt_ortak import LOGGER, SURUM, Baglam, derleme_ayari, trt

MODELLER = Path(__file__).resolve().parent.parent / "modeller"
# TensorRT Türkçe karakterli yolları açamıyor: motorlar ASCII bir klasörde tutulur
MOTOR_KLASORU = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AkiciOynatici" / "engines"


def hizalama(model: str, olcek: float) -> int:
    """Boyutlar bunun katına dolgulanır (RIFE 4.6: 32, 4.25: 64; ölçek 0.5'te iki katı)."""
    return int((64 if model == "v4.25" else 32) / olcek)


def dolgulu_boyut(model, w, h, olcek):
    a = hizalama(model, olcek)
    return -(-w // a) * a, -(-h // a) * a


def _motor(onnx_adi: str, ad: str, pw: int, ph: int, en_az: int):
    """Motoru yükler; yoksa ONNX'ten derler. Esnek boyutlu profil: sabit boyutta TensorRT çözünürlüğe bağlı
    ara hesapları motora gömüyor (4K'da 1,4 GB); esnek profilde motor ~15 MB."""
    yol = MOTOR_KLASORU / f"{ad}_{pw}x{ph}_d_{SURUM}_{ci.kart_adi().replace(' ', '')}.engine"
    if not yol.exists():
        builder = trt.Builder(LOGGER)
        ag = builder.create_network(1 << int(trt.NetworkDefinitionCreationFlag.STRONGLY_TYPED))
        parser = trt.OnnxParser(ag, LOGGER)
        # Dosya Python ile okunur: TensorRT'nin parse_from_file'ı Türkçe karakterli yolları açamıyor
        if not parser.parse((MODELLER / onnx_adi).read_bytes()):
            hatalar = "; ".join(str(parser.get_error(i)) for i in range(parser.num_errors))
            raise RuntimeError(t("ONNX okunamadı: ", "Could not read ONNX: ") + hatalar)
        cfg = derleme_ayari(builder)
        profil = builder.create_optimization_profile()
        for i in range(ag.num_inputs):
            g = ag.get_input(i)
            if len(g.shape) != 4:   # flow_div gibi sabit boyutlu girdiler
                continue
            on = tuple(g.shape[:2])
            profil.set_shape(g.name, on + (en_az, en_az), on + (ph, pw), on + (ph, pw))
        cfg.add_optimization_profile(profil)
        blob = builder.build_serialized_network(ag, cfg)
        if blob is None:
            raise RuntimeError(t("TensorRT motoru derlenemedi", "Could not build the TensorRT engine"))
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(bytes(blob))
    motor = trt.Runtime(LOGGER).deserialize_cuda_engine(yol.read_bytes())
    return motor, Baglam(motor, yol)


class _Rife:
    def __init__(self, model, w, h, akis: ci.Akis, olcek):
        self.w, self.h, self.akis = w, h, akis
        self.pw, self.ph = dolgulu_boyut(model, w, h, olcek)
        self.duzlem = self.pw * self.ph
        self.cikti = ci.Kare(ci.Bellek(3 * self.duzlem * 2, sifirla=True), w, h, self.pw, self.ph)


class Rife46(_Rife):
    def __init__(self, w, h, akis, olcek=0.5):
        super().__init__("v4.6", w, h, akis, olcek)
        pw, ph = self.pw, self.ph
        self.motor, self.baglam = _motor(f"rife46_s{olcek:g}.onnx", f"rife_v4.6_s{olcek:g}", pw, ph,
                                         hizalama("v4.6", olcek) * 4)
        # Girdi [1, 11, ph, pw]: 0-2 kare0, 3-5 kare1, 6 zaman, 7-8 koordinat ızgarası, 9-10 ölçek sabitleri
        self.girdi = ci.Bellek(11 * self.duzlem * 2, sifirla=True)
        sabit = np.empty((4, ph, pw), np.float16)
        sabit[0] = (np.arange(pw, dtype=np.float32) * 2 / (pw - 1) - 1)[None, :]
        sabit[1] = (np.arange(ph, dtype=np.float32) * 2 / (ph - 1) - 1)[:, None]
        sabit[2] = 2 / (pw - 1)
        sabit[3] = 2 / (ph - 1)
        self.girdi.yukle(sabit, kayma=7 * self.duzlem * 2)
        ctx = self.baglam.ctx
        gir, cik = self.motor.get_tensor_name(0), self.motor.get_tensor_name(1)
        ctx.set_input_shape(gir, (1, 11, ph, pw))
        ctx.set_tensor_address(gir, self.girdi.ptr)
        ctx.set_tensor_address(cik, self.cikti.ptr)
        self.baglam.isit(akis.ptr)

    def ara_kare(self, k0: ci.Kare, k1: ci.Kare, t: float) -> ci.Kare:
        n = 3 * self.duzlem * 2
        ci.kopyala(self.girdi.ptr, k0.ptr, n, self.akis)
        ci.kopyala(self.girdi.ptr + n, k1.ptr, n, self.akis)
        ci.doldur16(self.girdi.ptr + 2 * n, ci.f16(t), self.duzlem, self.akis)
        self.baglam.calistir(self.akis.ptr)
        return self.cikti


class Rife425(_Rife):
    OZELLIK = 4  # Head çıkış kanalı

    def __init__(self, w, h, akis, olcek=0.5):
        super().__init__("v4.25", w, h, akis, olcek)
        pw, ph = self.pw, self.ph
        self.motor, self.baglam = _motor(f"rife425_s{olcek:g}.onnx", f"rife425_s{olcek:g}", pw, ph,
                                         hizalama("v4.25", olcek) * 2)
        self.head, self.head_baglam = _motor("head425.onnx", "head425", pw, ph, 64)
        self.ozellik_havuzu = ci.Havuz(self.OZELLIK * self.duzlem * 2)
        self.zaman = ci.Bellek(self.duzlem * 2)
        self.flow_div = ci.Bellek(8)
        self.flow_div.yukle(np.array([(pw - 1) / 2, (ph - 1) / 2], np.float32))
        izgara = np.empty((2, ph, pw), np.float32)
        izgara[0] = np.linspace(-1, 1, pw, dtype=np.float32)[None, :]
        izgara[1] = np.linspace(-1, 1, ph, dtype=np.float32)[:, None]
        self.izgara = ci.Bellek(izgara.nbytes)
        self.izgara.yukle(izgara)

        ctx = self.baglam.ctx
        for ad, on in {"img0": 3, "img1": 3, "f0": self.OZELLIK, "f1": self.OZELLIK, "timestep": 1,
                       "grid": 2}.items():
            ctx.set_input_shape(ad, (1, on, ph, pw))
        ctx.set_tensor_address("flow_div", self.flow_div.ptr)
        ctx.set_tensor_address("grid", self.izgara.ptr)
        ctx.set_tensor_address("timestep", self.zaman.ptr)
        ctx.set_tensor_address("out", self.cikti.ptr)
        self.head_baglam.ctx.set_input_shape("img", (1, 3, ph, pw))

        # Isınma: oynatma başlamadan kernelleri hazırla (sıfır girdilerle birer çalıştırma)
        sifir_kare = ci.Bellek(3 * self.duzlem * 2, sifirla=True)
        sifir_oz = ci.Bellek(self.OZELLIK * self.duzlem * 2, sifirla=True)
        for ad, b in (("img0", sifir_kare), ("img1", sifir_kare), ("f0", sifir_oz), ("f1", sifir_oz)):
            ctx.set_tensor_address(ad, b.ptr)
        ci.doldur16(self.zaman.ptr, 0, self.duzlem, akis)
        self.head_baglam.ctx.set_tensor_address("img", sifir_kare.ptr)
        self.head_baglam.ctx.set_tensor_address("feat", sifir_oz.ptr)
        self.head_baglam.isit(akis.ptr)
        self.baglam.isit(akis.ptr)

    def _ozellik(self, k: ci.Kare):
        if getattr(k, "ozellik", None) is None:
            k.ozellik = self.ozellik_havuzu.al(self.akis)
            k.ozellik_havuzu = self.ozellik_havuzu
            ctx = self.head_baglam.ctx
            ctx.set_tensor_address("img", k.ptr)
            ctx.set_tensor_address("feat", k.ozellik.ptr)
            self.head_baglam.calistir(self.akis.ptr)
        return k.ozellik

    def ara_kare(self, k0: ci.Kare, k1: ci.Kare, t: float) -> ci.Kare:
        # Kareler zaten dolgulu: motor doğrudan onları okur, kopya yok
        ctx = self.baglam.ctx
        ctx.set_tensor_address("img0", k0.ptr)
        ctx.set_tensor_address("img1", k1.ptr)
        ctx.set_tensor_address("f0", self._ozellik(k0).ptr)
        ctx.set_tensor_address("f1", self._ozellik(k1).ptr)
        ci.doldur16(self.zaman.ptr, ci.f16(t), self.duzlem, self.akis)
        self.baglam.calistir(self.akis.ptr)
        return self.cikti


def rife_olustur(model, w, h, akis, olcek=0.5):
    return (Rife425 if model == "v4.25" else Rife46)(w, h, akis, olcek)
