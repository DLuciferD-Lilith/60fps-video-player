"""Ekran kartı belleği, akışlar ve küçük çekirdekler (torch yerine, cuda-python ile; ~33 MB).

Çekirdekler cekirdekler.cu'dan önceden derlenmiş PTX olarak yüklenir (araclar/ptx_derle.py).
Kare düzeni her yerde aynı: float16 [3, ph, pw], düzlemsel, dolgulu (dolgu sıfır).
"""
import ctypes
import threading
from pathlib import Path

import numpy as np
from cuda.bindings import driver as cu
from cuda.bindings import runtime as rt

from dil import t

PTX = Path(__file__).resolve().parent / "cekirdekler.ptx"
BLOK = (32, 8, 1)


def kontrol(sonuc):
    """cuda-python dönüşü (hata, *değerler) -> değerler; hata varsa istisna."""
    hata, *degerler = sonuc if isinstance(sonuc, tuple) else (sonuc,)
    if int(hata) != 0:
        raise RuntimeError(t("CUDA hatası: ", "CUDA error: ") + repr(hata))
    return degerler[0] if len(degerler) == 1 else (degerler or None)


def hazirla():
    """Bu iş parçacığında ana bağlamı (primary context) etkinleştirir; CUDA kullanan her iş parçacığı çağırır."""
    kontrol(rt.cudaSetDevice(0))
    kontrol(rt.cudaFree(0))


def kart_adi() -> str:
    return kontrol(rt.cudaGetDeviceProperties(0)).name.decode(errors="replace").strip("\x00")


class Bellek:
    """cudaMalloc ile ayrılmış ekran kartı belleği; nesne silinince serbest bırakılır."""

    def __init__(self, nbayt: int, sifirla=False):
        self.nbayt = nbayt
        self.ptr = int(kontrol(rt.cudaMalloc(nbayt)))
        if sifirla:
            kontrol(rt.cudaMemset(self.ptr, 0, nbayt))
            # Akışlarımız engellemeyen türde, varsayılan akıştaki bu işi beklemezler: burada bitirilir
            kontrol(rt.cudaDeviceSynchronize())

    def __del__(self):
        if getattr(self, "ptr", 0):
            rt.cudaFree(self.ptr)
            self.ptr = 0

    def yukle(self, dizi: np.ndarray, kayma=0):
        """Ana bellekten (numpy) bu belleğe, kayma bayt ötesine (eşzamanlı)."""
        dizi = np.ascontiguousarray(dizi)
        kontrol(rt.cudaMemcpy(self.ptr + kayma, dizi.ctypes.data, dizi.nbytes, rt.cudaMemcpyKind.cudaMemcpyHostToDevice))
        kontrol(rt.cudaDeviceSynchronize())  # pageable kopya dönüşte bitmemiş olabilir (bkz. sifirla)

    def indir(self, dizi: np.ndarray, akis=None, kayma=0):
        """Bu bellekten numpy dizisine (akış verilirse sıraya koyar; çağıran senkronlar)."""
        tur = rt.cudaMemcpyKind.cudaMemcpyDeviceToHost
        if akis is None:
            kontrol(rt.cudaMemcpy(dizi.ctypes.data, self.ptr + kayma, dizi.nbytes, tur))
        else:
            kontrol(rt.cudaMemcpyAsync(dizi.ctypes.data, self.ptr + kayma, dizi.nbytes, tur, akis.h))


class Akis:
    def __init__(self):
        self.h = kontrol(rt.cudaStreamCreateWithFlags(rt.cudaStreamNonBlocking))

    @property
    def ptr(self) -> int:
        return int(self.h)

    def bekle(self, olay):
        """Bu akış, olay gerçekleşene kadar bekler (ana iş parçacığı beklemez)."""
        kontrol(rt.cudaStreamWaitEvent(self.h, olay.h, 0))

    def senkronla(self):
        kontrol(rt.cudaStreamSynchronize(self.h))

    def __del__(self):
        if getattr(self, "h", None) is not None:
            rt.cudaStreamDestroy(self.h)
            self.h = None


class Olay:
    def __init__(self):
        self.h = kontrol(rt.cudaEventCreateWithFlags(rt.cudaEventDisableTiming))

    def kaydet(self, akis):
        kontrol(rt.cudaEventRecord(self.h, akis.h))

    def __del__(self):
        if getattr(self, "h", None) is not None:
            rt.cudaEventDestroy(self.h)
            self.h = None


def kopyala(hedef: int, kaynak: int, nbayt: int, akis: Akis):
    kontrol(rt.cudaMemcpyAsync(hedef, kaynak, nbayt, rt.cudaMemcpyKind.cudaMemcpyDeviceToDevice, akis.h))


def doldur16(hedef: int, deger16: int, adet: int, akis: Akis):
    """adet tane 16 bitlik değeri (ör. float16 bit deseni) yazar."""
    kontrol(cu.cuMemsetD16Async(hedef, deger16, adet, akis.ptr))


def f16(x: float) -> int:
    """float -> float16 bit deseni."""
    return int(np.array(x, dtype=np.float16).view(np.uint16))


# ------------------------------------------------------------------ çekirdekler
_modul, _fonk, _kilit = None, {}, threading.Lock()
_P, _I, _L = ctypes.c_void_p, ctypes.c_int, ctypes.c_longlong


def _cekirdek(ad):
    global _modul
    with _kilit:
        if _modul is None:
            _modul = kontrol(cu.cuModuleLoadData(PTX.read_bytes() + b"\0"))
        if ad not in _fonk:
            _fonk[ad] = kontrol(cu.cuModuleGetFunction(_modul, ad.encode()))
        return _fonk[ad]


def _calistir(ad, w, h, akis, degerler, turler):
    izgara = ((w + BLOK[0] - 1) // BLOK[0], (h + BLOK[1] - 1) // BLOK[1], 1)
    kontrol(cu.cuLaunchKernel(_cekirdek(ad), *izgara, *BLOK, 0, akis.ptr, (degerler, turler), 0))


class Kare:
    """Bir float16 [3, ph, pw] kare tamponu; w, h geçerli bölge.

    Havuzdan alındıysa, nesne silinince (son başvuru kalkınca) tampon havuza döner. okuyan_akis: kareyi
    okuyan işlerin sıralandığı akış; tampon o işler bitmeden yeniden yazılmaz. RIFE 4.25'in Head
    özellikleri (ozellik) de kareyle birlikte yaşar ve döner."""

    def __init__(self, bellek, w, h, pw, ph, havuz=None, okuyan_akis=None):
        self.bellek, self.w, self.h, self.pw, self.ph = bellek, w, h, pw, ph
        self.havuz, self.okuyan_akis = havuz, okuyan_akis
        self.ozellik, self.ozellik_havuzu = None, None

    def __del__(self):
        try:
            if self.havuz is not None:
                self.havuz.birak(self.bellek, self.okuyan_akis)
            if self.ozellik is not None:
                self.ozellik_havuzu.birak(self.ozellik, self.okuyan_akis)
        except Exception:  # noqa: BLE001 (kapanışta CUDA gitmiş olabilir)
            pass

    @property
    def ptr(self):
        return self.bellek.ptr

    @property
    def duzlem(self):  # bir renk düzleminin öğe sayısı
        return self.pw * self.ph


def p016_lut(kaynak: int, w, h, lut: Bellek, n, hedef: Kare, akis):
    _calistir("p016_lut", w, h, akis, (kaynak, w, h, lut.ptr, n, hedef.ptr, hedef.pw, hedef.duzlem),
              (_P, _I, _I, _P, _I, _P, _I, _L))


def rgbp_u8(kaynak: int, w, h, hedef: Kare, akis):
    _calistir("rgbp_u8", w, h, akis, (kaynak, w, h, hedef.ptr, hedef.pw, hedef.duzlem), (_P, _I, _I, _P, _I, _L))


def paketle(kaynak: Kare, hedef: int, akis):
    """Kare -> RGBA8 [h, w, 4] (hedef işaretçisi)."""
    _calistir("paketle", kaynak.w, kaynak.h, akis, (kaynak.ptr, kaynak.pw, kaynak.duzlem, kaynak.w, kaynak.h, hedef),
              (_P, _I, _L, _I, _I, _P))


def kucult(kaynak: Kare, hedef: Bellek, ow, oh, akis):
    """Kare -> float32 [3, oh, ow] (alan ortalaması)."""
    _calistir("kucult", ow, oh, akis, (kaynak.ptr, kaynak.pw, kaynak.duzlem, kaynak.w, kaynak.h, hedef.ptr, ow, oh),
              (_P, _I, _L, _I, _I, _P, _I, _I))


class Havuz:
    """Aynı boyutta tamponların yeniden kullanımı. Bırakılan tampon, bırakıldığı andaki iş (okuma)
    bitmeden yeniden yazılmasın diye bir olayla işaretlenir; alan akış o olayı bekler."""

    def __init__(self, nbayt):
        self.nbayt = nbayt
        self.bos = []          # (Bellek, Olay)
        self.kilit = threading.Lock()

    def al(self, yazan_akis: Akis) -> Bellek:
        with self.kilit:
            oge = self.bos.pop() if self.bos else None
        if oge is None:
            return Bellek(self.nbayt, sifirla=True)  # dolgu bölgesi sıfır kalmalı
        bellek, olay = oge
        yazan_akis.bekle(olay)
        return bellek

    def birak(self, bellek: Bellek, okuyan_akis: Akis):
        olay = Olay()
        olay.kaydet(okuyan_akis)
        with self.kilit:
            self.bos.append((bellek, olay))
