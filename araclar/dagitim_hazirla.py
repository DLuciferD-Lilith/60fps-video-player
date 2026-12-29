"""Dağıtım klasörünü hazırlar: dist/AkiciOynatici (yalnızca uygulamanın gerçekten kullandıkları).

Geliştirme ortamına (runtime/) dokunmaz; oradan seçerek kopyalar. Dağıtıma girmeyenler: torch, tam TensorRT,
VapourSynth + vs-mlrt + TensorRT 10, onnx, pip, test araçları ve Qt'nin kullanılmayan modülleri.
Klasör düzeni geliştirme ortamıyla aynıdır (kod göreli yolları değiştirmeden çalışır):
    AkiciOynatici.exe, main.py, *.py, ui/, gpu4k/, modeller/, runtime/vs (Python), runtime/mpv/libmpv-2.dll

    runtime\\vs\\python.exe araclar\\dagitim_hazirla.py
"""
import compileall
import shutil
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
HEDEF = KOK / "dist" / "AkiciOynatici"
VS = KOK / "runtime" / "vs"
SITE = VS / "Lib" / "site-packages"

KOD = ["main.py", "player_ui.py", "mpv_engine.py", "gunluk.py", "settings.py", "dil.py"]
KOD_KLASOR = {"ui": ("*.py", "*.svg", "*.ico"), "gpu4k": ("*.py", "*.ptx")}
MODELLER = ["rife46_s0.5.onnx", "rife46_s1.onnx", "rife425_s0.5.onnx", "rife425_s1.onnx", "head425.onnx"]

# Python: yalnızca UTF-8 kod sayfalı başlatıcılar (TensorRT-RTX Türkçe yolda başka türlü açılmıyor)
PYTHON_ATLA = {"python.exe", "pythonw.exe", "pip.bat", "vspipe.bat", "python.cat"}
PAKETLER = ["OpenGL", "PyNvVideoCodec", "cuda", "cuda_bindings.libs", "numpy", "numpy.libs",
            "tensorrt_rtx_bindings", "tensorrt_rtx_libs", "mpv.py"]

QT_MODUL = ["QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtOpenGL", "QtOpenGLWidgets", "QtSvg"]
QT_DLL = [f"Qt6{m[2:]}.dll" for m in QT_MODUL] + [
    "pyside6.abi3.dll", "concrt140.dll", "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll",
    "msvcp140_codecvt_ids.dll", "vccorlib140.dll", "vcruntime140.dll", "vcruntime140_1.dll"]
QT_EKLENTI = {"platforms": ["qwindows.dll"], "imageformats": ["qsvg.dll", "qico.dll"],
              "iconengines": ["qsvgicon.dll"], "styles": ["*"]}

ATLA_DESEN = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyi", "*.pxd", "*.pyx", "tests")


def kopyala(kaynak: Path, hedef: Path):
    hedef.parent.mkdir(parents=True, exist_ok=True)
    if kaynak.is_dir():
        shutil.copytree(kaynak, hedef, ignore=ATLA_DESEN, dirs_exist_ok=True)
    else:
        shutil.copy2(kaynak, hedef)


def boyut(yol: Path) -> int:
    return sum(f.stat().st_size for f in yol.rglob("*") if f.is_file())


def main():
    # libmpv LGPL derlemesi olmalı (mpv-dev-lgpl-x86_64, bkz. UCUNCU_TARAF_LISANSLARI.md)
    if b"-Dgpl=false" not in (KOK / "runtime" / "mpv" / "libmpv-2.dll").read_bytes():
        sys.exit("HATA: runtime/mpv/libmpv-2.dll LGPL derlemesi değil (-Dgpl=false yok); paket hazırlanmadı")
    if HEDEF.exists():
        shutil.rmtree(HEDEF)
    HEDEF.mkdir(parents=True)

    for ad in KOD:
        kopyala(KOK / ad, HEDEF / ad)
    for klasor, desenler in KOD_KLASOR.items():
        for desen in desenler:
            for f in (KOK / klasor).glob(desen):
                kopyala(f, HEDEF / klasor / f.name)
    for ad in MODELLER:
        kopyala(KOK / "modeller" / ad, HEDEF / "modeller" / ad)

    vs = HEDEF / "runtime" / "vs"
    for f in VS.iterdir():
        if f.is_file() and f.name not in PYTHON_ATLA:
            kopyala(f, vs / f.name)
    site = vs / "Lib" / "site-packages"
    for ad in PAKETLER:
        kopyala(SITE / ad, site / ad)

    # Qt: PySide6 (LGPL). GPL lisanslı PyQt6 pakete girmemeli: NVIDIA lisanslarıyla birlikte dağıtılamaz.
    qt = SITE / "PySide6"
    hq = site / "PySide6"
    for f in [*(y.name for y in qt.glob("*.py")), *[f"{m}.pyd" for m in QT_MODUL], *QT_DLL]:
        kopyala(qt / f, hq / f)
    for klasor, dosyalar in QT_EKLENTI.items():
        for desen in dosyalar:
            for f in (qt / "plugins" / klasor).glob(desen):
                kopyala(f, hq / "plugins" / klasor / f.name)
    for f in (SITE / "shiboken6").iterdir():
        if f.suffix in (".py", ".pyd", ".dll"):
            kopyala(f, site / "shiboken6" / f.name)

    # Lisans metinleri (Qt, mpv, NVIDIA, RIFE... koşulu: programla birlikte verilmeli)
    for ad in ("LICENSE", "UCUNCU_TARAF_LISANSLARI.md", "lisanslar"):
        kopyala(KOK / ad, HEDEF / ad)

    kopyala(KOK / "runtime" / "mpv" / "libmpv-2.dll", HEDEF / "runtime" / "mpv" / "libmpv-2.dll")

    # EXE başlatıcı (ikonlu); Windows'ta hazır gelen C# derleyicisiyle
    csc = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
    kaynak = KOK / "kurulum" / "baslatici.cs"
    subprocess.run([str(csc), "/nologo", "/target:winexe", "/optimize+", f"/out:{HEDEF / 'AkiciOynatici.exe'}",
                    f"/win32icon:{KOK / 'ui' / 'uygulama_ikonu.ico'}", str(kaynak)], check=True)

    # Önceden derlenmiş .pyc: Program Files'a yazılamadığı için Python her açılışta yeniden derlemesin
    # stripdir: bu bilgisayardaki klasör yolu .pyc dosyalarına gömülmesin (kişisel bilgi)
    compileall.compile_dir(HEDEF, quiet=1, workers=0, stripdir=str(HEDEF))

    print(f"{HEDEF}")
    for alt in ["runtime/vs/Lib/site-packages/tensorrt_rtx_libs", "runtime/vs/Lib/site-packages/PySide6",
                "runtime/vs/Lib/site-packages/cuda", "runtime/vs/Lib/site-packages/numpy",
                "runtime/vs/Lib/site-packages/OpenGL", "runtime/vs/Lib/site-packages/PyNvVideoCodec",
                "runtime/mpv", "modeller"]:
        print(f"  {alt}: {boyut(HEDEF / alt) / 1e6:.0f} MB")
    print(f"TOPLAM: {boyut(HEDEF) / 1e6:.0f} MB")


if __name__ == "__main__":
    sys.exit(main())
