# 60 FPS Video Player

**[Download for Windows](https://github.com/DLuciferD-Lilith/60fps-video-player/releases/latest)** · [Türkçe](#türkçe)

![60 FPS Video Player playing a 24 fps film at 60 fps](docs/screenshot.png)
<sub>Film in the screenshot: *Sintel*, © Blender Foundation, [durian.blender.org](https://durian.blender.org), CC BY 3.0.</sub>

A Windows video player that plays 24 fps movies and shows at **48/60 fps in real time** by generating in-between frames with AI (RIFE).
No conversion needed: open a file and watch.

**It is free and may not be sold.** If you paid for it, ask for your money back.

## How it turns 24 fps into 48 or 60 fps
Movies are shot at 24 frames per second, so fast motion and camera pans look choppy. The player does not just repeat frames;
it creates new ones while you watch:

1. **Decode:** the graphics card's video decoder (NVDEC) reads the original frames.
2. **Generate:** the RIFE neural network looks at two neighboring frames, works out how everything moved between them,
   and draws the missing moments in between.
3. **Show:** the frames appear on time, in sync with the sound. Everything stays in graphics memory, so the processor has little to do.

| Target | What happens (24 fps source) | AI frames per second |
|---|---|---|
| **48 fps** | One new frame between every two film frames | 24 |
| **60 fps** | Four out of every five frames shown are new | 48 |

Scene cuts are detected and not blended, so two different shots never melt into each other. Videos that are already above
35 fps play as they are.

## Features
- Real-time AI smoothing to 48 or 60 fps, up to 4K; no conversion or waiting for a file to be processed
- HDR10 movies are converted to natural-looking SDR while smoothing
- Two quality levels: *Efficient* (RIFE 4.6) and *High* (RIFE 4.25, cleaner in fast motion, about twice the power)
- Subtitles: SRT, ASS and Blu-ray PGS, with font, color, size and timing options
- Picture settings: brightness, contrast, saturation, gamma, color temperature, sharpness, with presets
- Sound: 10-band equalizer, bass/treble, night mode, speaker layout up to 7.1
- Plays the next video in the folder; opening another file uses the same window
- Turkish and English interface

## Power use
Creating frames is real work for the graphics card. Measured on an RTX 4070 Ti SUPER at 60 fps, *Efficient* quality
(whole card, about 45 W when idle): **1080p about 82 W, 4K HDR about 154 W**. Choose 48 fps to halve the number of AI frames and save power.

## Requirements
- Windows 10/11, 64-bit
- For smoothing: an **NVIDIA RTX** card (RTX 20 series or newer) with driver 550 or newer

Without an RTX card it works as a regular player.

## Install
1. Download **60FPS-Video-Player-Setup.exe** from the [Releases page](https://github.com/DLuciferD-Lilith/60fps-video-player/releases/latest) and run it.
2. It is not signed, so Windows SmartScreen may warn you: *More info → Run anyway*.
3. Choose English or Turkish. The program name follows the language: **60 FPS Video Player** or **Akıcı Oynatıcı**.

The first time smoothing starts for a video, the engine is prepared for your card, which takes a few seconds.
You can change the language later from the settings (sun-shaped) button → *Dil / Language*.

## Shortcuts
Space or click: play/pause · F, F11 or double-click: full screen · A: smoothing · ← →: 5 s (Shift: 30 s) · ↑ ↓ or wheel: volume ·
M: mute · Page Up/Down: previous/next video · Ctrl +/−: subtitle size · Ctrl+O: open

## Run from source
```powershell
powershell -ExecutionPolicy Bypass -File araclar\ortam_kur.ps1   # sets up runtime\
& ".\Akici Oynatici.bat"
```
To build the installer, run `runtime\vs\python.exe araclar\dagitim_hazirla.py`, then `ISCC.exe kurulum\AkiciOynatici.iss` (Inno Setup 6).

## License
**MIT + Commons Clause** ([LICENSE](LICENSE)): you may use, modify and share it for free, but you **may not sell it**.
Because of that condition it is "source-available" rather than OSI "open source".
Third-party components keep their own licenses: [UCUNCU_TARAF_LISANSLARI.md](UCUNCU_TARAF_LISANSLARI.md).

---

## Türkçe

**[Windows için indir](https://github.com/DLuciferD-Lilith/60fps-video-player/releases/latest)** · Programın Türkçe adı: **Akıcı Oynatıcı**

24 fps film ve dizileri, yapay zekâyla (RIFE) ara kareler üreterek **gerçek zamanlı 48/60 fps** oynatan Windows video oynatıcısı.
Videoyu önceden dönüştürmek gerekmez: dosyayı açın, izleyin.

**Ücretsizdir ve satılamaz.** Bu programı parayla aldıysanız paranızı geri isteyin.

### Özellikler
- 4K HDR dahil gerçek zamanlı ara kare üretimi; işlem baştan sona ekran kartında kalır
- Altyazı: SRT, ASS ve Blu-ray PGS; yazı tipi, renk, boyut ve zamanlama ayarı
- Görüntü ayarları (renk, keskinlik) ve 10 bant ekolayzer, gece modu
- Klasördeki sonraki/önceki video, tek pencere, Türkçe ve İngilizce arayüz

### Nasıl çalışır?
Ekran kartı filmin karelerini çözer; RIFE yapay zekâsı art arda iki kareye bakıp aradaki hareketi hesaplar ve eksik anları çizer.
48 fps'te her iki film karesinin arasına bir yeni kare girer (saniyede 24), 60 fps'te gösterilen her beş karenin dördü yenidir (saniyede 48).
Sahne geçişleri algılanır, iki farklı sahne birbirine karışmaz.

### Güç tüketimi
RTX 4070 Ti SUPER, 60 fps, "Verimli" kalite (kartın tamamı, boşta ~45 W): 1080p ~82 W, 4K HDR ~154 W. 48 fps seçmek yapay kare sayısını
yarıya indirir ve güç tasarrufu sağlar.

### Gereksinimler
- Windows 10/11, 64 bit
- Akıcılık için **NVIDIA RTX** ekran kartı (RTX 20 serisi ve sonrası) ve 550 ya da daha yeni sürücü

RTX kartı olmayan bilgisayarlarda normal bir oynatıcı olarak çalışır.

### Kurulum
1. [Releases sayfasından](https://github.com/DLuciferD-Lilith/60fps-video-player/releases/latest) **60FPS-Video-Player-Setup.exe** dosyasını indirip çalıştırın.
2. Dosya imzasız olduğu için Windows SmartScreen uyarı gösterebilir: *Ek bilgi → Yine de çalıştır*.
3. Türkçe ya da İngilizce seçin. Programın adı da dile göre değişir: **Akıcı Oynatıcı** ya da **60 FPS Video Player**.

Dili sonradan ayarlar (güneş simgeli) düğmesi → *Dil / Language* ile değiştirebilirsiniz. Bir videoda akıcılık ilk kez açılırken motor kartınıza göre hazırlanır, birkaç saniye sürer.

### Kısayollar
| Tuş | İşlev |
|---|---|
| Boşluk / tek tık | Oynat, duraklat |
| F, F11 / çift tık | Tam ekran |
| A | Akıcılığı aç, kapat |
| ← → (Shift ile) | 5 sn (30 sn) sar |
| ↑ ↓ / tekerlek, M | Ses, sessiz |
| Page Up / Page Down | Önceki / sonraki video |
| Ctrl + / Ctrl − | Altyazı boyutu |
| Ctrl+O | Video aç |

### Kaynaktan çalıştırma
```powershell
powershell -ExecutionPolicy Bypass -File araclar\ortam_kur.ps1   # ortamı kurar (runtime\)
& ".\Akici Oynatici.bat"
```
Kurulum dosyası üretmek için ([Inno Setup 6](https://jrsoftware.org/isinfo.php) gerekir):
```powershell
runtime\vs\python.exe araclar\dagitim_hazirla.py
ISCC.exe kurulum\AkiciOynatici.iss
```

### Lisans
**MIT + Commons Clause** ([LICENSE](LICENSE)): ücretsiz kullanabilir, değiştirebilir ve paylaşabilirsiniz; **satamazsınız**.
Kaynak kodu herkese açıktır, ancak satış yasağı nedeniyle OSI tanımına göre "açık kaynak" değil, "kaynağı açık" sayılır.
Kullanılan bileşenlerin kendi lisansları vardır: [UCUNCU_TARAF_LISANSLARI.md](UCUNCU_TARAF_LISANSLARI.md).

Teşekkürler: [RIFE](https://github.com/hzwer/Practical-RIFE), [mpv](https://mpv.io), [Qt](https://www.qt.io), NVIDIA TensorRT for RTX.
