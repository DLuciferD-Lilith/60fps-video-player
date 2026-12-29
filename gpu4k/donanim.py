"""Akıcılık (RIFE) bu bilgisayarda çalışabilir mi? NVIDIA RTX kartı ve yeterince yeni sürücü gerekir.

Sürücüyle gelen NVML (nvml.dll) ile bakılır: hafiftir, CUDA'yı başlatmaz (açılışı yavaşlatmaz).
Test için: AKICI_RTX_YOK=1 ya da CUDA_VISIBLE_DEVICES="" ile kart yokmuş gibi davranılır.
"""
import ctypes
import os
from functools import lru_cache
from pathlib import Path

from dil import t

EN_DUSUK_CC = (7, 5)       # RTX 20 (Turing) ve sonrası: tensör çekirdekleri, TensorRT-RTX desteği
EN_DUSUK_SURUCU = 550      # TensorRT-RTX (CUDA 12) için gereken en eski sürücü ana sürümü


def _nvml():
    adaylar = [Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvml.dll",
               Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA Corporation" / "NVSMI" / "nvml.dll"]
    for yol in adaylar:
        if yol.exists():
            return ctypes.WinDLL(str(yol))
    return None


@lru_cache(maxsize=1)
def akicilik_destegi():
    """(destekleniyor mu, kart adı ya da neden desteklenmediği)."""
    if os.environ.get("AKICI_RTX_YOK") == "1" or os.environ.get("CUDA_VISIBLE_DEVICES") == "":
        return False, t("Ekran kartı devre dışı (test)", "Graphics card disabled (test)")
    try:
        nv = _nvml()
        if nv is None or nv.nvmlInit_v2() != 0:
            return False, t("NVIDIA ekran kartı bulunamadı", "No NVIDIA graphics card found")
        try:
            surum = ctypes.create_string_buffer(80)
            nv.nvmlSystemGetDriverVersion(surum, 80)
            ana = int(surum.value.decode().split(".")[0] or 0)
            sayi = ctypes.c_uint()
            nv.nvmlDeviceGetCount_v2(ctypes.byref(sayi))
            en_iyi = None
            for i in range(sayi.value):
                h = ctypes.c_void_p()
                if nv.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(h)) != 0:
                    continue
                ad = ctypes.create_string_buffer(96)
                nv.nvmlDeviceGetName(h, ad, 96)
                b, k = ctypes.c_int(), ctypes.c_int()
                nv.nvmlDeviceGetCudaComputeCapability(h, ctypes.byref(b), ctypes.byref(k))
                kart = ad.value.decode(errors="replace")
                if (b.value, k.value) >= EN_DUSUK_CC and "RTX" in kart.upper():
                    en_iyi = kart
                    break
        finally:
            nv.nvmlShutdown()
    except (OSError, ValueError, AttributeError):
        return False, t("NVIDIA ekran kartı bulunamadı", "No NVIDIA graphics card found")
    if en_iyi is None:
        return False, t("NVIDIA RTX ekran kartı gerekli (RTX 20 serisi ve sonrası)", "An NVIDIA RTX card is required (RTX 20 series or newer)")
    if ana < EN_DUSUK_SURUCU:
        return False, t(f"NVIDIA sürücüsü çok eski ({surum.value.decode()}); {EN_DUSUK_SURUCU} ve sonrası gerekli",
                         f"NVIDIA driver too old ({surum.value.decode()}); {EN_DUSUK_SURUCU} or newer required")
    return True, en_iyi
