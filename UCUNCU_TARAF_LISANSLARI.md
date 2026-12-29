# Üçüncü taraf lisansları / Third-party licenses

Akıcı Oynatıcı'nın kendi kodu MIT + Commons Clause lisanslıdır: ücretsizdir, satılamaz (`LICENSE`). Aşağıdaki bileşenler kendi lisanslarıyla kullanılır;
metinleri `lisanslar/` klasöründedir. / The player's own code is MIT + Commons Clause (free, may not be sold). The components below keep their own licenses.

| Bileşen / Component | Lisans / License | Metin / Text | Kaynak / Source |
|---|---|---|---|
| Qt 6.12.1, PySide6-Essentials, shiboken6 | LGPL-3.0 | `LGPL-3.0.txt`, `GPL-3.0.txt` | https://code.qt.io , https://download.qt.io/official_releases/QtForPython/ |
| libmpv (`-Dgpl=false`, 79b6025643) + FFmpeg (LGPL, d54a7f722) | LGPL-2.1+ / LGPL-3.0 | `LGPL-2.1.txt`, `LGPL-3.0.txt`, `mpv-Copyright.txt` | https://github.com/mpv-player/mpv , https://github.com/FFmpeg/FFmpeg , build: https://github.com/zhongfly/mpv-winbuild/releases/tag/2026-12-29-79b6025643 |
| python-mpv 1.0.8 | LGPL-2.1+ | `LGPL-2.1.txt` | https://github.com/jaseg/python-mpv |
| libass, LuaJIT (libmpv içinde / inside libmpv) | ISC, MIT | `libass-ISC.txt`, `LuaJIT-MIT.txt` | https://github.com/libass/libass , https://luajit.org |
| RIFE 4.6 / 4.25 modelleri / models | MIT | `RIFE-MIT.txt`, `RIFE-ECCV2022-MIT.txt` | https://github.com/hzwer/Practical-RIFE |
| NVIDIA TensorRT for RTX 1.6.1 | NVIDIA (tescilli / proprietary) | `NVIDIA-TensorRT-RTX.txt` | https://developer.nvidia.com/tensorrt |
| cuda-python 12.9 | NVIDIA (tescilli / proprietary) | `NVIDIA-cuda-python.txt` | https://github.com/NVIDIA/cuda-python |
| cuda-bindings, cuda-pathfinder | Apache-2.0 | `cuda-bindings-Apache-2.0.txt` | https://github.com/NVIDIA/cuda-python |
| PyNvVideoCodec 2.2.3 | MIT | `PyNvVideoCodec-MIT.txt` | https://pypi.org/project/PyNvVideoCodec/ |
| NumPy 2.5.3 | BSD-3-Clause ve diğerleri / and others | `NumPy-BSD.txt` | https://numpy.org |
| PyOpenGL 3.1.10 | BSD | `PyOpenGL.txt` | https://github.com/mcfletch/pyopengl |
| Python 3.14 | PSF | `Python-PSF.txt` | https://python.org |

## Notlar / Notes
- **LGPL:** Qt ve libmpv ayrı DLL dosyalarıdır, uyumlu sürümlerle değiştirilebilir (`runtime/vs/Lib/site-packages/PySide6`,
  `runtime/mpv/libmpv-2.dll`). / Qt and libmpv ship as separate DLLs and may be replaced with compatible builds.
- **NVIDIA:** Bu kütüphaneler açık kaynak değildir, programın lisansı onları kapsamaz; yalnızca NVIDIA ekran kartlarında ve
  NVIDIA'nın koşullarıyla kullanılabilir. / These libraries are not open source and are not covered by the player's license.
- **GPL-3.0 geliştirme dosyaları / development files:** `araclar/modelleri_hazirla.py` ve `filters/rife.vpy`,
  GPL-3.0 lisanslı vs-mlrt'ye (https://github.com/AmusementClub/vs-mlrt) dayanır ve GPL-3.0 ile lisanslanır.
  Hazır programa dahil değildir. / These are GPL-3.0 and are not part of the packaged program.
- **Satış yasağı / No-sale condition:** Yalnızca Akıcı Oynatıcı'nın kendi kodunu ve programı kapsar; yukarıdaki bileşenlerin kendi
  lisanslarının verdiği hakları kısıtlamaz. / Applies to the player itself; it does not limit the rights granted by the
  components' own licenses.
