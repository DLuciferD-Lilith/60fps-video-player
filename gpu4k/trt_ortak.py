"""TensorRT seçimi: TensorRT for RTX varsa o, yoksa tam TensorRT.

TensorRT for RTX ~215 MB (tam sürüm 3,3 GB), motoru saniyeler içinde derler ve 4K RIFE'de daha hızlı.
Motoru kullanıcının kartına ilk açılışta uyarlar (~10 sn); sonuç çalışma önbelleğine yazılır, sonraki
açılışlar ~1 sn sürer.

Dikkat: TensorRT for RTX, süreç Türkçe karakterli bir yolda çalışıyorsa (programın kendisi ya da yüklü
DLL'ler) bağlam kuramıyor. Bu yüzden süreç UTF-8 kod sayfasıyla başlatılmalı: pythonw_utf8.exe
(manifestinde activeCodePage=UTF-8 olan kopya, bkz. araclar/manifest_utf8.py). Değilse tam TensorRT'ye düşülür.
"""
import ctypes
from pathlib import Path

from dil import t

try:
    if ctypes.windll.kernel32.GetACP() != 65001:
        raise ImportError("TensorRT for RTX için süreç UTF-8 kod sayfasıyla başlatılmalı")
    import tensorrt_rtx_bindings as trt
    RTX = True
except ImportError:
    import tensorrt as trt
    RTX = False

LOGGER = trt.Logger(trt.Logger.WARNING)
SURUM = ("rtx" if RTX else "trt") + trt.__version__


def derleme_ayari(builder):
    cfg = builder.create_builder_config()
    if not RTX:  # RTX sürümü en iyi hâli çalışma anında kartın kendisine göre seçiyor
        cfg.builder_optimization_level = 3
    return cfg


class Baglam:
    """Çalıştırma bağlamı; RTX'te çalışma anı derlemesi motorun yanındaki önbellek dosyasına yazılır."""

    def __init__(self, motor, motor_yolu: Path):
        self._onbellek = None
        if not RTX:
            self.ctx = motor.create_execution_context()
            return
        self._yol = motor_yolu.with_suffix(".runtime_cache")
        self._ayar = motor.create_runtime_config()  # bağlam yaşadıkça tutulmalı
        # Kerneller gerçek video boyutuna göre özelleşsin (esnek profil hızı düşürmesin)
        self._ayar.dynamic_shapes_kernel_specialization_strategy = \
            trt.DynamicShapesKernelSpecializationStrategy.EAGER
        self._onbellek = self._ayar.create_runtime_cache()
        if self._yol.exists():
            self._onbellek.deserialize(self._yol.read_bytes())
        self._ayar.set_runtime_cache(self._onbellek)
        self.ctx = motor.create_execution_context(self._ayar)
        if self.ctx is None:
            raise RuntimeError(t("TensorRT for RTX bağlamı kurulamadı", "Could not create the TensorRT for RTX context"))

    def calistir(self, akis: int):
        self.ctx.execute_async_v3(akis)

    def isit(self, akis: int):
        """Oynatma başlamadan bir kez çalıştırır: RTX ilk çalıştırmada kernelleri hazırlıyor (önbellekten
        bile ~0,4 sn; oynatma sırasında olursa ilk ara kareler geç kalıyor). Önbellek değiştiyse yazılır."""
        from cuda.bindings import runtime as rt
        self.ctx.execute_async_v3(akis)
        rt.cudaDeviceSynchronize()
        if self._onbellek is None:
            return
        veri = bytes(self._onbellek.serialize())
        try:
            if not self._yol.exists() or self._yol.read_bytes() != veri:
                self._yol.write_bytes(veri)
        except OSError:
            pass
