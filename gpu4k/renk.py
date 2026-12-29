"""HDR10 (BT.2020 + PQ) kareyi ekran kartında SDR (BT.709) görüntüye çevirir.

Çözücünün ham çıktısı P016'dır: tam boyut Y düzlemi + yarım boyut iç içe UV düzlemi,
10 bit değerler 16 bitin üst bitlerinde. Dönüşüm zinciri:
  YUV (sınırlı aralık) -> R'G'B' (BT.2020 matrisi) -> PQ çözümü (nit) ->
  BT.2390 ton eşleme (kaynak tepe -> SDR beyazı 203 nit) -> BT.2020'den BT.709 renk alanına ->
  ekran gaması (2.4)
Bu zincir her pikselde yapılırsa pahalıdır (~30 W). Bu yüzden bir kez 3B tabloya (LUT) hesaplanır
(numpy, ana işlemcide); her kare tek bir üç doğrusal tablo okumasıyla çevrilir (cekirdekler.cu: p016_lut).
"""
import numpy as np

from gpu4k import cuda_isler as ci

SDR_BEYAZ = 203.0  # nit: SDR'de %100 beyaza denk gelen HDR parlaklığı (ITU-R BT.2408)
LUT_BOYUT = 97     # her eksende nokta sayısı (Y, Cb, Cr)

_M1, _M2 = 2610 / 16384, 2523 / 4096 * 128
_C1, _C2, _C3 = 3424 / 4096, 2413 / 4096 * 32, 2392 / 4096 * 32

_BT2020_709 = np.array([[1.6605, -0.5876, -0.0728],
                        [-0.1246, 1.1329, -0.0083],
                        [-0.0182, -0.1006, 1.1187]])


def pq_cozum(e):
    """PQ kodlu değer (0-1) -> parlaklık (nit)."""
    p = np.clip(e, 0, 1) ** (1 / _M2)
    return (np.maximum(p - _C1, 0) / (_C2 - _C3 * p)) ** (1 / _M1) * 10000


def pq_kodla(nit):
    y = np.clip(nit / 10000, 0, 1) ** _M1
    return ((_C1 + _C2 * y) / (1 + _C3 * y)) ** _M2


def _bt2390(nit, kaynak_tepe):
    """BT.2390 EETF: kaynak tepe parlaklığını SDR beyazına yumuşakça sıkıştırır (PQ alanında)."""
    lw = pq_kodla(kaynak_tepe)
    hedef = pq_kodla(SDR_BEYAZ) / lw
    ks = 1.5 * hedef - 0.5
    e1 = pq_kodla(nit) / lw
    t = np.clip((e1 - ks) / (1 - ks), 0, 1)
    t2, t3 = t * t, t * t * t
    egri = (2 * t3 - 3 * t2 + 1) * ks + (t3 - 2 * t2 + t) * (1 - ks) + (-2 * t3 + 3 * t2) * hedef
    e2 = np.where(e1 < ks, e1, egri)
    return pq_cozum(e2 * lw)


def _yuv_sdr(y, cb, cr, kaynak_tepe):
    """10 bit kodları 0-1'e ölçeklenmiş Y, Cb, Cr -> SDR RGB (0-1, gamalı). Tablo üretiminde kullanılır."""
    y, cb, cr = (y * 1023 - 64) / 876, (cb * 1023 - 512) / 896, (cr * 1023 - 512) / 896
    rgb = np.stack((y + 1.4746 * cr, y - 0.164553 * cb - 0.571353 * cr, y + 1.8814 * cb))
    nit = pq_cozum(rgb)                                       # doğrusal ışık, BT.2020
    lum = np.maximum(0.2627 * nit[0] + 0.6780 * nit[1] + 0.0593 * nit[2], 1e-6)
    oran = _bt2390(lum, max(kaynak_tepe, SDR_BEYAZ * 1.01)) / lum
    dogrusal = nit * oran / SDR_BEYAZ                         # 0-1: SDR beyazı = 1
    dogrusal = np.clip(np.einsum("ij,j...->i...", _BT2020_709, dogrusal), 0, 1)
    return dogrusal ** (1 / 2.4)


def lut_hesapla(kaynak_tepe: float) -> np.ndarray:
    """float16 [3, Cr, Cb, Y] tablo."""
    n = np.linspace(0, 1, LUT_BOYUT)
    cr, cb, y = np.meshgrid(n, n, n, indexing="ij")
    return _yuv_sdr(y, cb, cr, kaynak_tepe).astype(np.float16)


class HdrSdr:
    """P016 HDR10 kare -> float16 SDR kare. Tablo bir kez (kaynak tepe parlaklığına göre) kurulur."""

    def __init__(self, kaynak_tepe: float):
        tablo = lut_hesapla(kaynak_tepe)
        self.lut = ci.Bellek(tablo.nbytes)
        self.lut.yukle(tablo)

    def __call__(self, kaynak: int, w: int, h: int, hedef: "ci.Kare", akis: "ci.Akis"):
        """kaynak: çözücü karesinin işaretçisi (Y düzlemi, ardından bitişik UV düzlemi)."""
        ci.p016_lut(kaynak, w, h, self.lut, LUT_BOYUT, hedef, akis)
