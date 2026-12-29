"""gpu4k/cekirdekler.cu -> gpu4k/cekirdekler.ptx (yalnızca geliştirmede; dağıtımda PTX hazır gelir).

NVRTC, geliştirme ortamındaki torch'un DLL'inden ctypes ile kullanılır. Hedef compute_75 (RTX 20 ve
sonrası); sürücü PTX'i açılışta karta göre derler.
"""
import ctypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "runtime" / "vs" / "Lib" / "site-packages" / "torch" / "lib"


def main():
    # nvrtc-builtins önceden yüklenir: NVRTC onu Türkçe karakterli yolda kendisi bulamıyor
    ctypes.WinDLL(str(next(LIB.glob("nvrtc-builtins64_*.dll"))))
    nv =ctypes.WinDLL(str(next(LIB.glob("nvrtc64_*_0.dll"))))
    kaynak = (ROOT / "gpu4k" / "cekirdekler.cu").read_bytes()
    prog = ctypes.c_void_p()
    assert nv.nvrtcCreateProgram(ctypes.byref(prog), kaynak, b"cekirdekler.cu", 0, None, None) == 0
    secenekler = [b"--gpu-architecture=compute_75", b"--use_fast_math", b"-std=c++17"]
    dizi = (ctypes.c_char_p * len(secenekler))(*secenekler)
    sonuc = nv.nvrtcCompileProgram(prog, len(secenekler), dizi)
    boy = ctypes.c_size_t()
    nv.nvrtcGetProgramLogSize(prog, ctypes.byref(boy))
    gunluk = ctypes.create_string_buffer(boy.value)
    nv.nvrtcGetProgramLog(prog, gunluk)
    if gunluk.value.strip():
        print(gunluk.value.decode(errors="replace"))
    if sonuc != 0:
        sys.exit("derleme başarısız")
    nv.nvrtcGetPTXSize(prog, ctypes.byref(boy))
    ptx = ctypes.create_string_buffer(boy.value)
    nv.nvrtcGetPTX(prog, ptx)
    hedef = ROOT / "gpu4k" / "cekirdekler.ptx"
    hedef.write_bytes(ptx.value)
    print(f"{hedef.name}: {len(ptx.value) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
